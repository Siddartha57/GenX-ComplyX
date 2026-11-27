"""Export the API contract (OpenAPI schema) to frontend/openapi.json.

Run from the repo root after any intentional API change:
    python scripts/export_openapi.py
then regenerate the frontend types:
    cd frontend && npm run gen:api

tests/test_api_contract.py fails if the committed snapshot no longer matches the backend,
so the API cannot change by accident (the "API freeze").
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app.main import app  # noqa: E402

OUT = ROOT / "frontend" / "openapi.json"


def current_schema() -> str:
    return json.dumps(app.openapi(), indent=2, ensure_ascii=False, sort_keys=True) + "\n"


if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(current_schema(), encoding="utf-8")
    paths = app.openapi()["paths"]
    print(f"Wrote {OUT.relative_to(ROOT)}: {sum(len(v) for v in paths.values())} operations, "
          f"{len(app.openapi()['components']['schemas'])} schemas")
