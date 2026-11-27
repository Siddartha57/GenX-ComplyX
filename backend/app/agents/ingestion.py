"""Ingestion agent (no LLM): PDF / web page  ->  clean text  ->  numbered clauses.

Clauses are the unit of citation: every obligation the AI extracts later must point
at one of these clause_refs and quote its text verbatim.
"""
import io
import ipaddress
import re
import socket
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup
from pypdf import PdfReader
from pypdf.errors import PdfReadError

MAX_BYTES = 20 * 1024 * 1024  # 20 MB
USER_AGENT = "ComplyX-Ingestion/1.0 (regulatory circular reader)"

SAMPLE_BANNER = re.compile(r"SAMPLE\s*-\s*NOT AN OFFICIAL", re.I)
PAGE_FOOTER = re.compile(r"(^\s*\d{1,4}\s*$)|(\bpage\s+\d+(\s+of\s+\d+)?\s*$)", re.I)

# A clause heading at the start of a line: "1. Intro", "2.1 Reporting", "Section 8(6) Breach",
# "(a) Banks shall...". The text after the ref must start with a capital letter / quote / bracket,
# which stops wrapped lines such as "6 hours of detection" being mistaken for headings.
_REF = (r"Section\s+\d{1,3}[A-Z]?(?:\(\d{1,3}\))*(?:\([a-z]\))?"
        r"|\d{1,2}(?:\.\d{1,2}){0,3}\.?"
        r"|\([a-z]{1,2}\)|\((?:i|ii|iii|iv|v|vi|vii|viii|ix|x)\)")
HEADING = re.compile(rf"^(?P<ref>{_REF})\s+(?P<rest>[A-Z(\"'].*)$")
BARE_REF = re.compile(rf"^(?P<ref>{_REF})$")

META_PATTERNS = {
    "regulator": re.compile(r"^Regulator\s*:\s*(.+)$", re.I),
    "ref_no": re.compile(r"^(?:Ref(?:erence)?\.?\s*No\.?|Circular\s+No\.?)\s*:?\s*(.+)$", re.I),
    "date": re.compile(r"^(?:Date|Dated)\s*:?\s*(.+)$", re.I),
}
# Real circular layout: "RBI/2025-26/54", "SEBI/HO/ITD/...", "IRDAI/..." on their own line
REGULATOR_REF = re.compile(r"^((?:RBI|SEBI|IRDAI|IRDA|PFRDA)/\S+)$")
SUBJECT = re.compile(r"^(?:Subject|Sub)\s*[:.-]\s*(.+)$", re.I)
SALUTATION = re.compile(r"^(?:Madam\s*/\s*Sir|Sir\s*/\s*Madam|Dear\s+(?:Sir|Madam)[\w /]*|Madam|Sir)\s*,?$", re.I)
# Everything after the letter's closing (signature, footnotes, site archive menus) is not regulation text
CLOSING = re.compile(r"^(?:Yours\s+(?:faithfully|sincerely|truly))\b", re.I)
KNOWN_REGULATORS = ["RBI", "SEBI", "IRDAI", "MeitY", "PFRDA"]
REGULATOR_HINTS = {
    "RBI": ["reserve bank of india", "reserve bank"],
    "SEBI": ["securities and exchange board", "sebi"],
    "IRDAI": ["insurance regulatory", "irdai"],
    "MeitY": ["meity", "digital personal data protection", "data protection board"],
}


class IngestionError(ValueError):
    """User-facing ingestion problem (bad file, scanned PDF, blocked URL ...)."""


@dataclass
class ParsedClause:
    clause_ref: str
    text: str


@dataclass
class ParsedDocument:
    text: str
    clauses: list[ParsedClause]
    page_count: int = 1
    title: str = ""
    regulator: str = ""
    ref_no: str = ""
    issue_date: date | None = None
    is_sample: bool = False
    meta: dict = field(default_factory=dict)


# ---------------------------------------------------------------- text extraction
def pdf_to_pages(data: bytes) -> list[str]:
    if not data.startswith(b"%PDF"):
        raise IngestionError("File is not a PDF")
    try:
        reader = PdfReader(io.BytesIO(data))
        pages = [(p.extract_text() or "") for p in reader.pages]
    except (PdfReadError, ValueError, KeyError) as e:
        raise IngestionError(f"Could not read PDF: {e}") from e
    if not "".join(pages).strip():
        raise IngestionError("Could not parse PDF - no text layer found (scanned image detected). OCR is not supported.")
    return pages


_BLOCK_TAGS = ["p", "div", "li", "tr", "td", "th", "table", "section", "article", "ul", "ol",
               "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "pre", "dd", "dt"]


def html_to_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    # Note: never strip <form> - ASP.NET regulator sites (e.g. rbi.org.in) wrap the whole page in one.
    for tag in soup(["script", "style", "noscript", "nav", "header", "footer", "aside", "select", "button"]):
        tag.decompose()
    root = soup.find("main") or soup.find("article") or soup.body or soup
    # Break lines only at block elements, so inline links/dates/footnote marks stay in their sentence.
    for br in root.find_all("br"):
        br.replace_with("\n")
    for tag in root.find_all(_BLOCK_TAGS):
        tag.insert_before("\n")
        tag.insert_after("\n")
    text = "\n".join(" ".join(line.split()) for line in root.get_text().splitlines())
    if not text.strip():
        raise IngestionError("Web page contains no readable text")
    return text


def _strip_repeated_lines(pages: list[str]) -> list[str]:
    """Remove running headers/footers: lines repeated on most pages, page numbers."""
    if len(pages) > 1:
        def norm(line: str) -> str:
            return re.sub(r"\d+", "#", line.strip().lower())
        counts = Counter(n for p in pages for n in {norm(l) for l in p.splitlines() if l.strip()})
        threshold = max(2, int(0.6 * len(pages)))
        repeated = {n for n, c in counts.items() if c >= threshold}
    else:
        repeated = set()
    cleaned = []
    for p in pages:
        keep = [l for l in p.splitlines()
                if re.sub(r"\d+", "#", l.strip().lower()) not in repeated
                and not (len(l) < 100 and PAGE_FOOTER.search(l))]
        cleaned.append("\n".join(keep))
    return cleaned


# ---------------------------------------------------------------- clause splitting
def _normalise_ref(ref: str) -> str:
    ref = re.sub(r"^Section\s+", "", ref.strip(), flags=re.I)
    return ref.rstrip(".")


def _join(lines: list[str]) -> str:
    return " ".join(" ".join(lines).split())


def split_clauses(text: str) -> tuple[list[str], list[ParsedClause]]:
    """Return (preamble_lines, clauses). Falls back to paragraph chunks when no headings exist."""
    raw = [l.strip() for l in text.splitlines() if l.strip()]
    lines: list[str] = []
    i = 0
    while i < len(raw):  # merge "2.1" + "Reporting of incidents" split across lines (common in HTML)
        if BARE_REF.match(raw[i]) and i + 1 < len(raw) and raw[i + 1][:1].isupper():
            lines.append(f"{raw[i]} {raw[i + 1]}")
            i += 2
        else:
            lines.append(raw[i])
            i += 1

    preamble: list[str] = []
    clauses: list[tuple[str, str, list[str]]] = []  # (ref, heading_rest, body_lines)
    last_numeric = ""
    for line in lines:
        if not line:
            continue
        m = HEADING.match(line)
        if m:
            ref = _normalise_ref(m["ref"])
            if ref.startswith("(") and last_numeric:
                ref = f"{last_numeric}{ref}"           # "(a)" under 3 -> "3(a)"
            elif not ref.startswith("("):
                last_numeric = ref
            clauses.append((ref, m["rest"], []))
        elif clauses:
            clauses[-1][2].append(line)
        else:
            preamble.append(line)

    if len(clauses) < 2:  # unstructured document -> paragraph chunks P1, P2, ...
        return [], _paragraph_chunks(text)

    result, seen = [], Counter()
    for ref, rest, body in clauses:
        seen[ref] += 1
        unique = ref if seen[ref] == 1 else f"{ref}-{seen[ref]}"
        first = " ".join(rest.split())
        sep = "\n" if _looks_like_title(first) else " "   # "2.1 Reporting\n<body>" vs one running sentence
        result.append(ParsedClause(unique, f"{first}{sep}{_join(body)}".strip()))
    return preamble, result


_TRAILING_STOPWORDS = {"a", "an", "the", "of", "to", "from", "in", "on", "by", "with", "for", "at",
                       "and", "or", "shall", "be", "is", "are", "that", "which", "as"}


def _looks_like_title(line: str) -> bool:
    words = line.split()
    return (0 < len(words) <= 8 and not re.search(r"[.,;:]$|,", line)
            and words[-1].lower() not in _TRAILING_STOPWORDS)


def _paragraph_chunks(text: str, target: int = 600) -> list[ParsedClause]:
    paras = [_join(p.splitlines()) for p in re.split(r"\n\s*\n", text) if p.strip()]
    if len(paras) <= 1:
        sentences = re.split(r"(?<=[.;])\s+", _join(text.splitlines()))
        paras, buf = [], ""
        for s in sentences:
            if buf and len(buf) + len(s) > target:
                paras.append(buf)
                buf = ""
            buf = f"{buf} {s}".strip()
        if buf:
            paras.append(buf)
    return [ParsedClause(f"P{i}", p) for i, p in enumerate(paras, 1)]


# ---------------------------------------------------------------- metadata
def parse_date(value: str) -> date | None:
    value = value.strip().rstrip(".")
    for fmt in ("%Y-%m-%d", "%d %B %Y", "%d %b %Y", "%B %d, %Y", "%d-%m-%Y", "%d/%m/%Y",
                "%d-%b-%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


def guess_regulator(text: str) -> str:
    low = text.lower()
    for reg, hints in REGULATOR_HINTS.items():
        if any(h in low for h in hints):
            return reg
    return ""


def _parse_preamble(preamble: list[str]) -> tuple[dict, list[str], list[str]]:
    """-> (meta, title_lines, remaining_lines)"""
    meta, rest = {}, []
    for line in preamble:
        if SAMPLE_BANNER.search(line):
            meta["is_sample"] = True
            continue
        for key, pat in META_PATTERNS.items():
            if (m := pat.match(line)) and key not in meta:
                meta[key] = m.group(1).strip()
                break
        else:
            if "ref_no" not in meta and (m := REGULATOR_REF.match(line)):
                meta["ref_no"] = m.group(1)
            elif "date" not in meta and len(line) < 30 and parse_date(line):
                meta["date"] = line                      # date on its own line, e.g. "June 12, 2025"
            elif "subject" not in meta and (m := SUBJECT.match(line)):
                meta["subject"] = m.group(1).strip()
            else:
                rest.append(line)

    # Letter layout: "...addressee / Madam/Sir, / <subject line> / <intro paragraph>".
    # Everything before the salutation is addressee or site navigation.
    sal = next((i for i, l in enumerate(rest) if SALUTATION.match(l)), None)
    if sal is not None:
        after = rest[sal + 1:]
        if meta.get("subject"):
            return meta, [meta["subject"]], after
        if after and len(after[0]) <= 200 and not after[0].endswith("."):
            return meta, [after[0]], after[1:]
        return meta, [], after
    if meta.get("subject"):
        return meta, [meta["subject"]], rest

    # title = the consecutive lines right after the metadata block (short, no full stop at end)
    title_lines = []
    for line in rest:
        if len(line) > 160 or (title_lines and line.endswith(".")):
            break
        title_lines.append(line)
        if len(" ".join(title_lines)) > 200:
            break
    return meta, title_lines, rest[len(title_lines):]


def parse_text(text: str, page_count: int = 1) -> ParsedDocument:
    is_sample = bool(SAMPLE_BANNER.search(text))
    kept = []
    for line in text.splitlines():
        if CLOSING.match(line.strip()):
            break  # signature, footnotes and page chrome follow
        if not SAMPLE_BANNER.search(line):
            kept.append(line)
    text = "\n".join(kept)
    preamble, clauses = split_clauses(text)
    meta, title_lines, remaining = _parse_preamble(preamble)
    if remaining:  # substantive intro text before clause 1 -> keep it citable
        clauses.insert(0, ParsedClause("preamble", _join(remaining)))
    if not clauses:
        raise IngestionError("No text could be split into clauses")

    regulator = meta.get("regulator", "")
    ref_prefix = meta.get("ref_no", "").split("/")[0].upper()
    regulator = (next((r for r in KNOWN_REGULATORS if r.lower() == regulator.lower()), regulator)
                 or ("IRDAI" if ref_prefix == "IRDA" else ref_prefix if ref_prefix in KNOWN_REGULATORS else "")
                 or guess_regulator(text))
    return ParsedDocument(
        text=text, clauses=clauses, page_count=page_count,
        title=" ".join(title_lines).strip(), regulator=regulator,
        ref_no=meta.get("ref_no", ""), issue_date=parse_date(meta.get("date", "")),
        is_sample=is_sample, meta=meta,
    )


def parse_pdf(data: bytes) -> ParsedDocument:
    pages = _strip_repeated_lines(pdf_to_pages(data))
    return parse_text("\n".join(pages), page_count=len(pages))


def parse_html(html: str) -> ParsedDocument:
    return parse_text(html_to_text(html))


# ---------------------------------------------------------------- URL fetching
def _resolve(host: str) -> list[str]:
    try:
        return [info[4][0] for info in socket.getaddrinfo(host, None)]
    except socket.gaierror as e:
        raise IngestionError(f"Could not resolve host '{host}'") from e


def check_public_url(url: str) -> None:
    """Block non-HTTP schemes and internal addresses (SSRF protection)."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise IngestionError("URL must start with http:// or https://")
    for addr in _resolve(parsed.hostname):
        ip = ipaddress.ip_address(addr.split("%")[0])
        if not ip.is_global or ip.is_multicast:  # private, loopback, link-local, reserved, CGNAT ...
            raise IngestionError("URL points to an internal network address, which is not allowed")


def fetch_url(url: str, client: httpx.Client | None = None) -> ParsedDocument:
    """Download a regulator page or PDF and parse it."""
    own_client = client is None
    client = client or httpx.Client(timeout=30, follow_redirects=False, headers={"User-Agent": USER_AGENT})
    try:
        current = url
        for _ in range(5):  # follow redirects manually so every hop passes the SSRF check
            check_public_url(current)
            resp = client.get(current)
            if resp.is_redirect and "location" in resp.headers:
                current = str(resp.url.join(resp.headers["location"]))
                continue
            break
        else:
            raise IngestionError("Too many redirects")
        if resp.status_code >= 400:
            raise IngestionError(f"Regulator site returned HTTP {resp.status_code}")
        data = resp.content
        if len(data) > MAX_BYTES:
            raise IngestionError("Downloaded file is larger than 20 MB")
    except httpx.HTTPError as e:
        raise IngestionError(f"Could not fetch URL: {e}") from e
    finally:
        if own_client:
            client.close()

    ctype = resp.headers.get("content-type", "").lower()
    if "pdf" in ctype or data.startswith(b"%PDF"):
        return parse_pdf(data)
    if "html" in ctype or "text" in ctype or data.lstrip()[:1] == b"<":
        return parse_html(resp.text)
    raise IngestionError(f"Unsupported content type: {ctype or 'unknown'}")
