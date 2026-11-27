"""Phase 8 backend addition: server-side pagination + search on list endpoints."""
from backend.app.config import get_settings

CIRCULARS = get_settings().data_dir / "circulars"


def _setup(client):
    client.post("/seed")
    for pdf in sorted(CIRCULARS.glob("*.pdf")):
        with open(pdf, "rb") as f:
            doc = client.post("/documents/upload", files={"file": (pdf.name, f, "application/pdf")}).json()
        client.post(f"/documents/{doc['id']}/analyze")


def test_findings_pagination_is_stable_and_complete(client):
    _setup(client)
    everything = client.get("/findings").json()
    total = len(everything)
    assert total > 10
    pages, offset = [], 0
    while offset < total:
        r = client.get("/findings", params={"limit": 7, "offset": offset})
        assert r.headers["X-Total-Count"] == str(total)
        pages += r.json()
        offset += 7
    assert [f["id"] for f in pages] == [f["id"] for f in everything]     # same order, nothing lost
    assert client.get("/findings", params={"limit": 7, "offset": total}).json() == []


def test_findings_search(client):
    _setup(client)
    r = client.get("/findings", params={"q": "vapt"})
    assert r.json() and all("VAPT" in f["requirement"] or "vapt" in f["requirement"].lower() for f in r.json())
    assert r.headers["X-Total-Count"] == str(len(r.json()))
    assert client.get("/findings", params={"q": "zzz-no-match"}).json() == []


def test_documents_and_actions_pagination(client):
    _setup(client)
    r = client.get("/documents", params={"limit": 2})
    assert len(r.json()) == 2 and r.headers["X-Total-Count"] == "4"
    assert [d["regulator"] for d in client.get("/documents", params={"regulator": "SEBI"}).json()] == ["SEBI"]
    assert len(client.get("/documents", params={"q": "kyc"}).json()) == 1
    a = client.get("/actions", params={"include_drafts": True, "limit": 5})
    assert len(a.json()) == 5 and int(a.headers["X-Total-Count"]) > 5


def test_audit_pagination_in_database(client):
    _setup(client)
    first = client.get("/audit", params={"limit": 10, "offset": 0})
    second = client.get("/audit", params={"limit": 10, "offset": 10})
    total = int(first.headers["X-Total-Count"])
    assert total > 20 and second.headers["X-Total-Count"] == str(total)
    ids = [e["id"] for e in first.json()] + [e["id"] for e in second.json()]
    assert ids == sorted(ids, reverse=True) and len(set(ids)) == 20
    s = client.get("/audit", params={"q": "Mapping Agent"})
    assert s.json() and all(e["actor_name"] == "Mapping Agent" for e in s.json())


def test_total_header_is_readable_by_the_browser(client):
    r = client.get("/findings", headers={"Origin": "http://localhost:5173"})
    assert "x-total-count" in r.headers.get("access-control-expose-headers", "").lower()


def test_page_size_is_bounded(client):
    assert client.get("/findings", params={"limit": 0}).status_code == 422
    assert client.get("/findings", params={"limit": 501}).status_code == 422
    assert client.get("/findings", params={"offset": -1}).status_code == 422
