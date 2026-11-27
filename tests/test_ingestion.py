"""Phase 3 gate: circulars are turned into clean, correctly numbered clauses."""
from datetime import date

import pytest
from fpdf import FPDF

from backend.app import models as m
from backend.app.agents.ingestion import IngestionError, parse_pdf, parse_text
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


# Layout of a real RBI letter-style circular (as extracted from its PDF/page text)
REAL_LAYOUT_TEXT = """Stripping/Reconstitution in State Government Securities
RBI/2025-26/54
IDMD.RD.S390/10.18.060/2025-26
June 12, 2025
All Market Participants
Madam/Sir,
Stripping/Reconstitution in State Government Securities
Please refer to the Statement announced on August 07, 2019 on State
Development Loans 1 (SDLs).
2. Based on consultation, it has been decided to permit stripping from
April 1, 2010 in eligible securities.
3. Eligible securities
All fixed coupon securities shall be eligible.
4. Placing of Request
(a) Market Participants can place requests directly.
(b) Gilt Account Holders shall place requests with their custodians.
5. This shall come into effect from the date of this circular.
Yours faithfully,
(Officer Name)
Chief General Manager
1 State Development Loans are now known as State Government Securities.
January
February"""


def test_real_regulator_letter_layout():
    doc = parse_text(REAL_LAYOUT_TEXT)
    assert doc.title == "Stripping/Reconstitution in State Government Securities"
    assert doc.ref_no == "RBI/2025-26/54" and doc.issue_date == date(2025, 6, 12)
    assert doc.regulator == "RBI"
    assert [c.clause_ref for c in doc.clauses] == ["preamble", "2", "3", "4", "4(a)", "4(b)", "5"]
    assert "Madam" not in doc.clauses[0].text
    c = {c.clause_ref: c.text for c in doc.clauses}
    assert "from April 1, 2010 in eligible securities" in c["2"]          # wrapped line joined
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


def test_unknown_document_404(client):
    assert client.get("/documents/99999").status_code == 404
