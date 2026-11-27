"""Phase 7 gate - the API freeze.

The frontend's TypeScript types are generated from frontend/openapi.json. If the backend's
API changes without that snapshot being regenerated, this test fails, so the frontend can
never silently drift out of sync with the backend.

To make an intentional API change:
    python scripts/export_openapi.py      # update the snapshot
    cd frontend && npm run gen:api         # regenerate TS types, fix any compile errors
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "frontend" / "openapi.json"


def test_api_matches_frozen_contract():
    sys.path.insert(0, str(ROOT / "scripts"))
    from export_openapi import current_schema

    assert SNAPSHOT.exists(), "Run: python scripts/export_openapi.py"
    frozen, live = json.loads(SNAPSHOT.read_text(encoding="utf-8")), json.loads(current_schema())
    if frozen != live:
        added = sorted(set(live["paths"]) - set(frozen["paths"]))
        removed = sorted(set(frozen["paths"]) - set(live["paths"]))
        changed_schemas = sorted(k for k in set(live["components"]["schemas"]) | set(frozen["components"]["schemas"])
                                 if live["components"]["schemas"].get(k) != frozen["components"]["schemas"].get(k))
        raise AssertionError(
            "The API changed but the frozen contract was not updated.\n"
            f"  paths added: {added}\n  paths removed: {removed}\n  schemas changed: {changed_schemas}\n"
            "If intentional: python scripts/export_openapi.py && (cd frontend && npm run gen:api)")
