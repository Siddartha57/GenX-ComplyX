"""Phase 2 gate: sample data exists and is valid; /seed loads it idempotently."""
import re
import shutil

import pytest
from pypdf import PdfReader

from backend.app import models as m
from backend.app.config import get_settings
from backend.app.services.seed import SeedError, parse_control_register, parse_handbook, seed_all

DATA = get_settings().data_dir
PDFS = sorted((DATA / "circulars").glob("*.pdf"))


def test_four_sample_circular_pdfs_exist():
    assert len(PDFS) == 4


@pytest.mark.parametrize("pdf", PDFS, ids=lambda p: p.name)
def test_circular_pdf_is_readable_and_marked_sample(pdf):
    text = "\n".join(page.extract_text() for page in PdfReader(pdf).pages)
    assert "SAMPLE - NOT AN OFFICIAL REGULATORY DOCUMENT" in text
    assert "SAMPLE/" in text  # reference number is clearly a sample
    headings = re.findall(r"^(?:Section \d+(?:\(\d+\))?|\d+(?:\.\d+)*\.?) [A-Z]", text, re.M)
    assert len(headings) >= 5
    assert re.search(r"\b(shall|must)\b", text)  # contains obligations to extract


def test_handbook_parses():
    policies = parse_handbook(DATA / "policy_handbook.md")
    assert len(policies) == 7
    assert sum(len(p.sections) for p in policies) == 21
    draft = [p.code for p in policies if not p.approved]
    assert draft == ["AI-POL-06"]


def test_control_register_parses():
    controls = parse_control_register(DATA / "control_register.xlsx")
    assert len(controls) == 12
    assert all(c["code"].startswith("CTRL-") and c["owner"] and c["policy_code"] for c in controls)


def test_seed_endpoint_and_idempotency(client, db):
    expected = {"users": 6, "policies": 7, "policy_sections": 21, "controls": 12}
    for _ in range(2):  # second run must not duplicate anything
        r = client.post("/seed")
        assert r.status_code == 200, r.text
        assert r.json() == expected
    db.expire_all()
    assert db.query(m.User).count() == 6
    assert db.query(m.Policy).count() == 21
    assert db.query(m.Control).count() == 12


def test_reference_endpoints(client):
    client.post("/seed")
    officers = client.get("/users", params={"role": "officer"}).json()
    assert [u["name"] for u in officers] == ["Priya Menon"]

    policies = {p["code"]: p for p in client.get("/policies").json()}
    assert policies["IS-POL-07"]["owner"]["name"] == "Rahul Verma"
    assert [s["section_ref"] for s in policies["IS-POL-07"]["sections"]] == ["5.1", "5.2", "5.3", "6.1"]
    assert policies["AI-POL-06"]["approved"] is False
    assert policies["DP-POL-03"]["approved"] is True

    controls = {c["code"]: c for c in client.get("/controls").json()}
    assert controls["CTRL-IT-014"]["owner"]["name"] == "Rahul Verma"
    assert controls["CTRL-IT-014"]["linked_findings"] == 0


def test_unknown_owner_is_rejected(tmp_path, db):
    shutil.copy(DATA / "control_register.xlsx", tmp_path)
    hb = (DATA / "policy_handbook.md").read_text(encoding="utf-8")
    (tmp_path / "policy_handbook.md").write_text(hb.replace("Owner: Anita Rao", "Owner: Nobody"), encoding="utf-8")
    with pytest.raises(SeedError, match="Nobody"):
        seed_all(db, tmp_path)


def test_malformed_handbook_is_rejected(tmp_path):
    bad = tmp_path / "policy_handbook.md"
    bad.write_text("# XX-POL-01 | Broken\n## 1.1 | No meta line\ntext\n", encoding="utf-8")
    with pytest.raises(SeedError, match="Owner"):
        parse_handbook(bad)
