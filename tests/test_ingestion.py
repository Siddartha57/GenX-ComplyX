"""Phase 3 gate: circulars are turned into clean, correctly numbered clauses."""
from datetime import date

import httpx
import pytest
from fpdf import FPDF

from backend.app import models as m
from backend.app.agents import ingestion
from backend.app.agents.ingestion import IngestionError, parse_html, parse_pdf, parse_text
from backend.app.config import get_settings

CIRCULARS = get_settings().data_dir / "circulars"

EXPECTED = {
    "01_rbi_kyc_amendment.pdf": ("RBI", date(2026, 11, 10), ["1", "2", "3.1", "3.2", "4.1", "4.2", "5"]),
    "02_rbi_cyber_incident_reporting.pdf": ("RBI", date(2026, 11, 20), ["1", "2.1", "2.2", "3.1", "4.1", "5"]),
    "03_sebi_cscrf.pdf": ("SEBI", date(2026, 10, 15), ["1", "2.1", "2.2", "3.1", "4.1", "5"]),
    "04_dpdp_breach_consent.pdf": ("MeitY", date(2026, 11, 5), ["5(1)", "6(4)", "8(6)", "8(7)", "8(9)", "10"]),
}


# ---------------------------------------------------------------- parsing (pure functions)
@pytest.mark.parametrize("name", EXPECTED)
def test_sample_pdfs_split_into_expected_clauses(name):
    reg, issued, refs = EXPECTED[name]
    doc = parse_pdf((CIRCULARS / name).read_bytes())
    assert [c.clause_ref for c in doc.clauses] == refs
    assert doc.regulator == reg and doc.issue_date == issued
    assert doc.is_sample and doc.ref_no.startswith("SAMPLE/") and doc.title
    full = " ".join(c.text for c in doc.clauses)
    assert "Sample prepared for the ComplyX demo" not in full      # footer stripped
    assert "NOT AN OFFICIAL" not in full                            # banner stripped


def test_clause_text_is_complete_and_unwrapped():
    doc = parse_pdf((CIRCULARS / "02_rbi_cyber_incident_reporting.pdf").read_bytes())
    c = {c.clause_ref: c.text for c in doc.clauses}
    assert c["2.1"].startswith("Reporting of incidents\n")
    assert "within 6 hours of detection, through the CSITE incident reporting portal." in c["2.1"]


def test_wrapped_line_starting_with_number_is_not_a_heading():
    doc = parse_text("1. Scope\nThis applies to banks.\n2.1 Reporting\nREs shall report within\n6 hours of detection.\n")
    assert [c.clause_ref for c in doc.clauses] == ["1", "2.1"]
    assert "6 hours of detection" in doc.clauses[1].text


def test_lettered_subclauses_get_parent_prefix():
    doc = parse_text("3. Duties\nREs shall:\n(a) Appoint a CISO.\n(b) Report incidents.\n4. Other\nText here.")
    assert [c.clause_ref for c in doc.clauses] == ["3", "3(a)", "3(b)", "4"]


def test_html_page_with_split_refs_and_navigation():
    html = """<html><body><nav>Home | About | Contact</nav><main>
      <h1>Circular on Fraud Reporting</h1>
      <p>1.</p><p>Banks shall report frauds within 7 days.</p>
      <p>2.</p><p>Banks shall maintain a fraud register.</p>
    </main><footer>Copyright RBI</footer></body></html>"""
    doc = parse_html(html)
    assert [c.clause_ref for c in doc.clauses] == ["1", "2"]
    assert "Home" not in doc.text and "Copyright" not in doc.text


def test_aspnet_page_wrapped_in_form_is_readable():
    html = "<html><body><form id='form1'><table><tr><td>" \
           "<p>1. Scope</p><p>Applies to all banks.</p><p>2. Reporting</p><p>Banks shall report within 7 days.</p>" \
           "</td></tr></table></form></body></html>"
    assert [c.clause_ref for c in parse_html(html).clauses] == ["1", "2"]


REAL_LAYOUT_HTML = """<html><body><form id="form1">
<a href="#main">Skip to main content</a><div>Change Language</div><div>Notifications</div>
<table><tr><td>
  <p><b>Stripping/Reconstitution in State Government Securities</b></p>
  <p>RBI/2025-26/54<br>IDMD.RD.S390/10.18.060/2025-26</p>
  <p>June 12, 2025</p>
  <p>All Market Participants</p>
  <p>Madam/Sir,</p>
  <p><b>Stripping/Reconstitution in State Government Securities</b></p>
  <p>Please refer to the Statement announced on <a href="#">August 07, 2019</a> on State
     Development Loans<sup>1</sup> (SDLs).</p>
  <p>2. Based on consultation, it has been decided to permit stripping from
     <a href="#">April 1, 2010</a> in eligible securities.</p>
  <p>3. Eligible securities</p><p>All fixed coupon securities shall be eligible.</p>
  <p>4. Placing of Request</p>
  <p>(a) Market Participants can place requests directly.</p>
  <p>(b) Gilt Account Holders shall place requests with their custodians.</p>
  <p>5. This shall come into effect from the date of this circular.</p>
  <p>Yours faithfully,</p><p>(Officer Name)</p><p>Chief General Manager</p>
  <p>1 State Development Loans are now known as State Government Securities.</p>
</td></tr></table>
<div>January</div><div>February</div><div>March</div>
</form></body></html>"""


def test_real_regulator_letter_layout():
    doc = parse_html(REAL_LAYOUT_HTML)
    assert doc.title == "Stripping/Reconstitution in State Government Securities"
    assert doc.ref_no == "RBI/2025-26/54" and doc.issue_date == date(2025, 6, 12)
    assert doc.regulator == "RBI"
    assert [c.clause_ref for c in doc.clauses] == ["preamble", "2", "3", "4", "4(a)", "4(b)", "5"]
    assert "Skip to main content" not in doc.clauses[0].text and "Madam" not in doc.clauses[0].text
    c = {c.clause_ref: c.text for c in doc.clauses}
    assert "from April 1, 2010 in eligible securities" in c["2"]          # inline link kept in sentence
    assert c["5"].endswith("date of this circular.")                     # signature/footnotes/menus cut
    assert "January" not in doc.text and "Yours faithfully" not in doc.text


def test_unstructured_text_falls_back_to_paragraphs():
    doc = parse_text("Banks shall do A.\n\nBanks must also do B.")
    assert [c.clause_ref for c in doc.clauses] == ["P1", "P2"]


def test_scanned_pdf_is_rejected_with_clear_message():
    pdf = FPDF()
    pdf.add_page()  # a page with no text layer, like a scanned image
    with pytest.raises(IngestionError, match="scanned"):
        parse_pdf(bytes(pdf.output()))


def test_non_pdf_is_rejected():
    with pytest.raises(IngestionError, match="not a PDF"):
        parse_pdf(b"hello world")


# ---------------------------------------------------------------- URL fetching
def test_internal_urls_are_blocked():
    for url in ("http://127.0.0.1/x", "http://localhost/admin", "file:///etc/passwd", "ftp://rbi.org.in/a"):
        with pytest.raises(IngestionError):
            ingestion.check_public_url(url)


def test_fetch_url_parses_pdf_and_blocks_redirect_to_internal(monkeypatch):
    pdf_bytes = (CIRCULARS / "03_sebi_cscrf.pdf").read_bytes()
    monkeypatch.setattr(ingestion, "_resolve",
                        lambda host: ["10.0.0.5"] if host == "intranet.local" else ["8.8.8.8"])

    def handler(request: httpx.Request):
        if request.url.path == "/circular.pdf":
            return httpx.Response(200, content=pdf_bytes, headers={"content-type": "application/pdf"})
        return httpx.Response(302, headers={"location": "http://intranet.local/secret"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    doc = ingestion.fetch_url("https://www.sebi.gov.in/circular.pdf", client=client)
    assert doc.regulator == "SEBI" and len(doc.clauses) == 6

    with pytest.raises(IngestionError, match="internal network"):
        ingestion.fetch_url("https://www.sebi.gov.in/redirect", client=client)


# ---------------------------------------------------------------- API
def _upload(client, name, **form):
    with open(CIRCULARS / name, "rb") as f:
        return client.post("/documents/upload", files={"file": (name, f, "application/pdf")}, data=form)


def test_upload_creates_document_clauses_pipeline_and_audit(client, db):
    r = _upload(client, "02_rbi_cyber_incident_reporting.pdf")
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["code"].startswith("DOC-") and d["regulator"] == "RBI" and d["is_sample"] is True
    assert d["clause_count"] == 6 and [c["clause_ref"] for c in d["clauses"]][:2] == ["1", "2.1"]
    steps = {p["step"]: p for p in d["pipeline"]}
    assert steps["ingestion"]["status"] == "done"
    assert steps["ingestion"]["message"] == "Parsed 1 page, found 6 clauses"
    assert all(steps[s]["status"] == "pending" for s in ("extraction", "citation_check", "mapping", "drafting"))

    assert (get_settings().upload_dir / f"{d['code']}.pdf").exists()
    assert client.get(f"/documents/{d['id']}/file").content.startswith(b"%PDF")

    entry = db.query(m.AuditLog).filter_by(entity_code=d["code"], action="ingested").one()
    assert entry.actor_type == m.ActorType.ai and entry.after["clauses"] == 6

    listed = client.get("/documents").json()
    assert any(x["code"] == d["code"] and x["clause_count"] == 6 for x in listed)


def test_duplicate_upload_returns_409(client):
    first = _upload(client, "01_rbi_kyc_amendment.pdf")
    assert first.status_code in (201, 409)
    again = _upload(client, "01_rbi_kyc_amendment.pdf")
    assert again.status_code == 409
    assert again.json()["code"].startswith("DOC-")


def test_form_fields_override_auto_detection(client):
    r = _upload(client, "04_dpdp_breach_consent.pdf", regulator="DPB", title="My title", issue_date="2026-11-06")
    assert r.status_code == 201, r.text
    assert (r.json()["regulator"], r.json()["title"], r.json()["issue_date"]) == ("DPB", "My title", "2026-11-06")


def test_bad_uploads_return_422(client):
    r = client.post("/documents/upload", files={"file": ("x.pdf", b"not a pdf", "application/pdf")})
    assert r.status_code == 422 and "not a PDF" in r.json()["detail"]


def test_from_url_rejects_internal_address(client):
    r = client.post("/documents/from-url", json={"url": "http://127.0.0.1:8000/health"})
    assert r.status_code == 422 and "internal" in r.json()["detail"]


def test_from_url_success(client, monkeypatch):
    html = "<html><body><main><p>Ref. No.: TEST/URL/1</p><p>Date: 01 December 2026</p>" \
           "<h1>Fraud Risk Circular</h1><p>1. Scope</p><p>Applies to banks.</p>" \
           "<p>2. Reporting</p><p>Banks shall report frauds within 7 days.</p></main></body></html>"
    monkeypatch.setattr(ingestion, "fetch_url", lambda url: parse_html(html))
    r = client.post("/documents/from-url", json={"url": "https://www.rbi.org.in/x", "regulator": "RBI"})
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["source_type"] == "url" and d["ref_no"] == "TEST/URL/1" and d["issue_date"] == "2026-12-01"
    assert d["title"] == "Fraud Risk Circular" and d["clause_count"] == 2


def test_unknown_document_404(client):
    assert client.get("/documents/99999").status_code == 404
