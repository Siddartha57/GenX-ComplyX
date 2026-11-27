# ComplyX — AI Regulatory Change & Compliance Copilot

ComplyX is an agentic AI system for regulated Indian companies. It reads new regulatory circulars (RBI, SEBI, IRDAI, DPDP Act 2023), pulls out the obligations in each one, maps them to the company's internal policies and controls, finds the gaps, and drafts an action plan for the owners of those policies and controls.

Every finding cites the exact clause it comes from and carries a confidence score. Nothing is acted on until a **compliance officer approves, edits, or rejects it**, and every one of those decisions goes into an audit trail.

> Built for a designathon. The design favours simple, reliable parts that are easy to demo and explain.

---

## 1. Features

| # | Capability | Where it lives |
|---|------------|----------------|
| 1 | Ingest circulars from **PDF upload** or **regulator URL** | `backend/app/agents/ingestion.py` |
| 2 | Split each circular into **numbered clauses** (each gets a citation ID) | `ingestion.py` |
| 3 | **Obligation extraction**: what must be done, by whom, and by when | `agents/extraction.py` |
| 4 | **Citation verification**: the quote must appear word for word in the cited clause | `services/citations.py` |
| 5 | **Mapping** of obligations to policy sections and controls | `agents/mapping.py` |
| 6 | **Gap analysis**: covered / partial / gap, with severity and due date | `agents/mapping.py` |
| 7 | **Auto-drafted** policy updates and action items for the owners | `agents/drafting.py` |
| 8 | Plain-language **change summary** for each circular | `agents/extraction.py` |
| 9 | **Compliance dashboard**: open obligations, severity, overdue items | `api/dashboard.py`, `frontend/src/pages/Dashboard.tsx` |
| 10 | **Officer review**: approve / edit / reject each finding | `api/findings.py`, `frontend/src/pages/ReviewQueue.tsx` |
| 11 | **Append-only audit trail** of every AI output and human decision | `services/audit.py` |
| 12 | *(Bonus)* **Employee Q&A** that answers only from approved policies | `agents/qa.py` |

---

## 2. Architecture

```
            ┌──────────── React + Vite + TypeScript UI (frontend/, port 5173) ────────────────┐
            │ Dashboard │ Ingest │ Circulars │ Review queue │ Actions │ Policies │ Audit │ Q&A │
            └──────────────────────────────────┬──────────────────────────────────────────────┘
                                               │ REST (JSON)
            ┌──────────────────────────────────▼──────────────────────────────────────────────┐
            │                         FastAPI backend (backend/app)                           │
            │                                                                                 │
            │   Pipeline orchestrator (agents/pipeline.py) — plain Python, runs in order:     │
            │                                                                                 │
            │   ① Ingestion ──► ② Obligation  ──► ③ Mapping & Gap ──► ④ Drafting ──► Review   │
            │     agent           extraction       agent               agent        queue     │
            │   (pypdf/bs4,       agent (LLM)      (LLM + policy &     (LLM)        (human)   │
            │    no LLM)            │              control register)                         │
            │                       ▼                                                         │
            │              Citation verifier (code: quote ⊂ clause text?)                     │
            │                                                                                 │
            │   LLM client (llm/client.py) ── mode=claude → Anthropic API (structured output)│
            │                              └─ mode=mock   → deterministic heuristics (offline)│
            │                                                                                 │
            │   Audit service — every AI output + every human action → audit_log              │
            └──────────────────────────────────┬──────────────────────────────────────────────┘
                                               │ SQLAlchemy
                                      ┌────────▼────────┐
                                      │  SQLite (file)  │
                                      └─────────────────┘
```

### Agent flow (what happens when a circular is analysed)

1. **Ingestion agent** (no LLM): pulls text from the PDF or web page and splits it into clauses on numbered headings (`1.`, `4.2`, `Section 8(6)`, `(a)` → `3(a)`). Each clause is stored with a stable `clause_ref`. It also:
   - strips running headers/footers and page numbers, plus everything after the letter's closing ("Yours faithfully": signature, footnotes, site menus);
   - detects the title, regulator, reference number (`RBI/2025-26/54`) and date, including the standard "Madam/Sir, <subject>" letter layout;
   - rejects scanned PDFs with no text layer, files over 20 MB and duplicates;
   - for URLs, refuses internal or private addresses and re-checks every redirect.
2. **Obligation extraction agent** (LLM): receives the clause list and returns a JSON list of obligations. Each one has `clause_ref`, `quote`, `requirement`, `actor`, `deadline`, `confidence`, and a plain-language summary. A JSON schema constrains the output.
3. **Citation verifier** (code): checks that `quote` appears word for word in the cited clause, ignoring case, whitespace and typographic quotes, and that it is at least 12 characters long. If the quote is real but the AI cited the wrong clause, it is re-pointed to the correct clause and the correction is logged. If the quote appears nowhere, the obligation is marked `citation_verified = false` and its confidence is capped at 0.5. Duplicate obligations are dropped. This is the main defence against hallucinated citations.

   **LLM calls** ([backend/app/llm/client.py](backend/app/llm/client.py)) use structured outputs, so Claude's answer is constrained to the Pydantic schema. Each call sets `effort` and server-side refusal `fallbacks`. Every API failure (bad key, rate limit, refusal, cut-off answer) becomes a clear message shown in the pipeline step. The prompts tell the model to treat circular text as data and ignore any instructions inside it.
4. **Mapping & gap agent** (LLM, one call per circular): sees all obligations, the **approved** policy sections and the control register. These are small enough to fit in the prompt, so no vector DB is needed. It returns, for each obligation, the matching policy sections and controls, a coverage status (`covered` / `partial` / `gap`), severity, rationale, and confidence. Code then validates the result:
   - unknown or draft policy references and unknown controls are dropped and noted;
   - "covered" with no valid reference becomes "gap";
   - an obligation the AI skipped still gets a finding (gap, confidence 0.3);
   - the severity rubric below is enforced;
   - the finding's confidence is never higher than its obligation's;
   - the AI's untouched answer is kept in `original_ai_output`.
5. **Drafting agent** (LLM, one call per circular): for each `partial` or `gap` finding, drafts an action item and a proposed policy update. Code checks the result:
   - the owner must be a real user, otherwise it falls back to the control owner, then the policy owner, then the compliance officer;
   - the redline's "current" text is always read from the database;
   - the due date is never later than the regulatory deadline.
   Covered findings get no action.
6. **Review queue**: every finding starts as `pending_review` and every action as `draft`. Action items only become `open` and visible to owners after an officer **approves** or **edits** the finding. A **rejected** finding closes its draft actions.

**Running the pipeline:** `POST /documents/{id}/analyze` returns at once (202), and the agents run in the background. Each step's status and message (for example "5/5 citations verified" or "4 gaps, 0 partial, 1 covered") is saved as it happens, so the UI can poll `GET /documents/{id}/pipeline`.
- **A failure** stops the run at that step with a readable message, and the analysis can be re-run.
- **Re-analysis** replaces earlier results, but is refused once any finding has been reviewed, so officer decisions are never overwritten.
- **A server restart mid-run** marks the run "interrupted" instead of leaving it stuck.
- **Several circulars at once** are fine: AI calls run in parallel, and only the short database writes are serialised. The API must run as a **single process**; don't use `--workers N`.

### Severity rubric (given to the LLM, then enforced in code)

| Severity | Rule |
|----------|------|
| Critical | Gap, **and** (deadline ≤ 30 days **or** it is a regulatory reporting/breach-notification obligation) |
| High | Gap with a later deadline or no deadline |
| Medium | Partial coverage |
| Low | Covered; only the documentation or reference needs an update |

---

## 3. Tech stack

| Layer | Choice | Why |
|-------|--------|-----|
| Language | Python 3.11+ | One language end to end |
| API | FastAPI + Uvicorn | Fast to build, auto docs at `/docs` |
| DB | SQLite via SQLAlchemy 2 | Zero setup, single file, easy to reset |
| PDF / web parsing | `pypdf`, `httpx`, `beautifulsoup4` | Light, pure Python |
| Spreadsheet | `openpyxl` | Reads the control register `.xlsx` |
| LLM | Anthropic Claude (`claude-opus-5-5`) via the official `anthropic` SDK, structured outputs | Reliable JSON extraction |
| UI | React + Vite + TypeScript, Tailwind + shadcn/ui, React Router, TanStack Query, Recharts, dnd-kit, lucide-react | Same stack as the Figma Make prototype, so its code can be reused |
| API contract | `openapi-typescript` (generates TS types from `/openapi.json`) | Frontend fails to compile if the API changes |
| Tests | `pytest` (backend, mock mode, no API key needed); `tsc` + `vite build` (frontend) | Repeatable checks |

Deliberately left out: vector DB, LangChain/agent frameworks, Docker, and auth. None of them are needed at demo scale.

---

## 4. Folder structure

```
GenX-ComplyX/
├── README.md
├── requirements.txt
├── .env.example                 # copy to .env
├── backend/
│   └── app/
│       ├── main.py              # FastAPI app, router registration, startup (create tables)
│       ├── config.py            # settings read from .env
│       ├── db.py                # engine, session, Base
│       ├── models.py            # SQLAlchemy tables
│       ├── schemas.py           # Pydantic request/response + LLM output schemas
│       ├── api/
│       │   ├── reference.py     # /seed, /users, /policies (+ traceability), /controls
│       │   ├── serializers.py   # DB rows → API shapes (shared)
│       │   ├── documents.py     # upload, ingest URL, list, analyse
│       │   ├── findings.py      # list findings, review (approve/edit/reject)
│       │   ├── actions.py       # list/update action items
│       │   ├── dashboard.py     # summary metrics
│       │   ├── audit.py         # audit log
│       │   └── qa.py            # employee Q&A (bonus)
│       ├── agents/
│       │   ├── ingestion.py     # PDF/URL → text → clauses
│       │   ├── extraction.py    # clauses → obligations (+ summary)
│       │   ├── mapping.py       # obligation → policies/controls → gap + severity
│       │   ├── drafting.py      # gap → action item + policy update draft
│       │   ├── qa.py            # grounded Q&A over approved policies
│       │   └── pipeline.py      # runs ②→③→④ for a document
│       ├── llm/
│       │   ├── client.py        # Claude call wrapper (structured output) + mode switch
│       │   ├── mock.py          # offline deterministic fallback
│       │   └── prompts.py       # all system prompts in one place
│       └── services/
│           ├── citations.py     # quote-in-clause verification
│           ├── audit.py         # write audit entries
│           ├── codes.py         # readable codes: DOC-001, OBL-007, F-012, ACT-004 (+ write lock)
│           ├── severity.py      # severity rubric enforced in code
│           ├── review.py        # officer decisions + action status rules
│           ├── documents.py     # store an ingested circular (+ duplicate detection)
│           └── seed.py          # load policy handbook + control register
├── frontend/                    # React 19 + Vite + TypeScript 5 + Tailwind v4
│   ├── package.json             # exact dependency versions (package-lock.json pins the rest)
│   ├── openapi.json             # FROZEN API contract (exported from the backend)
│   ├── vite.config.ts           # "@/..." import alias (shadcn / Figma Make convention)
│   └── src/
│       ├── api/                 # schema.d.ts (GENERATED) + client.ts (typed fetch client)
│       ├── lib/utils.ts         # cn() class-name helper
│       ├── components/          # shared UI (citation chip, confidence pill, severity tag…)
│       └── pages/               # Dashboard, Ingest, Circulars, ReviewQueue, Actions,
│                                #   Policies, AuditTrail, AskPolicy
├── data/
│   ├── circulars/               # 4 sample circular PDFs (generated)
│   │   └── source/              # editable .txt sources the PDFs are rendered from
│   ├── policy_handbook.md       # mock internal policy handbook (7 policies, 21 sections)
│   ├── control_register.xlsx    # mock control register (12 controls, generated)
│   └── expected_findings.md     # answer key for checking the AI output
├── scripts/
│   ├── make_sample_data.py      # builds the sample PDFs + control register
│   └── export_openapi.py        # writes the API contract to frontend/openapi.json
└── tests/
    ├── test_ingestion.py
    ├── test_citations.py
    ├── test_pipeline.py         # end to end in mock mode
    └── test_review.py           # approve/edit/reject + audit trail
```

---

## 5. Data model (SQLite)

Defined in [backend/app/models.py](backend/app/models.py).

| Table | Key columns |
|-------|-------------|
| `users` | id, name, role (`officer` / `owner` / `employee`), department |
| `documents` | id, code (`DOC-001`), title, regulator, ref_no, issue_date, source_type (`pdf` / `url`), source, content_hash (duplicate detection), page_count, summary (JSON bullets), is_sample, status (`ingested` / `analysing` / `analysed` / `error`) |
| `clauses` | id, document_id, clause_ref, text, seq |
| `pipeline_runs` | id, document_id, step (`ingestion` / `extraction` / `citation_check` / `mapping` / `drafting`), status, message, started_at, finished_at |
| `policies` | id, code (`IS-POL-07`), title, section_ref, section_title, text, owner_id, version, approved |
| `controls` | id, code (`CTRL-IT-014`), name, description, owner_id, system, frequency, policy_code |
| `obligations` | id, code (`OBL-007`), document_id, clause_id, clause_ref, quote, requirement, actor, deadline_text, due_date, confidence, citation_verified, plain_summary |
| `findings` | id, code (`F-012`), obligation_id, coverage (`covered` / `partial` / `gap`), severity, rationale, confidence, review_status (`pending_review` / `approved` / `edited` / `rejected`), reviewer_id, reviewer_comment, reviewed_at, original_ai_output (JSON) |
| `finding_links` | finding_id, target_type (`policy` / `control`), target_id |
| `action_items` | id, code (`ACT-004`), finding_id, owner_id, title, description, policy_code, policy_current_text, policy_proposed_text, due_date, status (`draft` / `open` / `in_progress` / `done` / `cancelled`) |
| `audit_log` | id, ts, actor_type (`ai` / `human`), actor_name, action, entity_type, entity_code, before (JSON), after (JSON), comment |

`audit_log` is append-only. SQLite triggers make the database itself reject any `UPDATE` or `DELETE` on it.

---

## 6. API

Interactive docs: `http://localhost:8000/docs`

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/seed` | Load users, the policy handbook and the control register (idempotent) |
| GET | `/users` | List users (filter by `role`), used for the owner/reviewer dropdowns and the role switcher |
| GET | `/policies` | Policy handbook grouped by policy, with sections and linked-finding counts |
| GET | `/controls` | Control register with owners and linked-finding counts |
| POST | `/documents/upload` | Upload a circular PDF (multipart: `file`; optional `regulator`, `title`, `ref_no`, `issue_date`, auto-detected if empty). 409 if already ingested, 422 if unreadable (e.g. scanned). |
| POST | `/documents/from-url` | Ingest a circular from a regulator URL (PDF or HTML). Internal or private addresses are refused. |
| GET | `/documents` | List circulars with clause/obligation/pending-review counts |
| GET | `/documents/{id}` | Circular with clauses, obligations, summary and pipeline status |
| GET | `/documents/{id}/pipeline` | Status of each agent step (polled by the progress strip) |
| GET | `/documents/{id}/file` | Download the original uploaded PDF |
| POST | `/documents/{id}/analyze` | Start extraction → citation check → mapping → drafting in the background (202). 409 if already running or already reviewed. |
| GET | `/policies/{code}/traceability` | Which regulatory clauses map to each section of a policy (reverse traceability) |
| GET | `/findings` | Review queue: filter by `review_status`, `severity`, `coverage`, `regulator`, `document_id`. Pending first, then most severe, then earliest due. |
| GET | `/findings/{id}` | Review panel: source clause text, obligation, mapped policies and controls, gap rationale, draft actions with redline, AI's original output |
| POST | `/findings/{id}/review` | `{decision: approve / edit / reject, reviewer_id, comment, edits?}` (see the review rules below) |
| GET | `/actions` | Owners' tasks: filter by `owner_id`, `status`. Drafts are hidden unless `include_drafts=true`. |
| PATCH | `/actions/{id}` | `{status: open / in_progress / done, actor_id, comment}`. Owner or officer only. |
| GET | `/dashboard` | KPIs, counts by severity/coverage/regulator, upcoming deadlines, recent circulars |
| GET | `/audit` | Audit trail, newest first. Filter by `entity_code`, `entity_type`, `actor_type`, `action`, `date_from`, `date_to`. |
| GET | `/audit/export.csv` | Same filters, as a CSV download that opens correctly in Excel |
| POST | `/qa` | `{question, user_id?}` → answer from **approved** policies only, with citations. Returns `not_covered` when nothing applies. |
| POST | `/qa/escalate` | "Raise to Compliance": records an unanswered question in the audit trail |

### Review rules (enforced by the API)

| Decision | Who | Effect |
|---|---|---|
| **Approve** | officer only | finding `approved`; its draft actions become `open` and appear in the owners' task lists |
| **Edit & Approve** | officer only | the officer's changes (coverage, severity, rationale; action owner, title, due date, policy text) are applied and logged with exact before/after values; finding `edited`; actions `open` |
| **Reject** | officer only, **comment required** | finding `rejected`; its draft actions `cancelled` |

- A decision is final: reviewing a finding that has already been reviewed returns 409.
- Invalid edits are rejected as a whole and nothing is half-applied. That includes a non-owner as assignee, an action belonging to a different finding, or an "edit" that changes nothing.
- Action status can only be changed by the action's owner or an officer, via `open` ⇄ `in_progress` → `done`, and `done` → `in_progress` to re-open. Draft and cancelled actions are locked.

### Dashboard definitions

| KPI | Meaning |
|---|---|
| Open obligations | Findings that are not rejected, not "covered", and still have unfinished work |
| Pending review | Findings awaiting the compliance officer |
| Critical gaps | Open obligations with severity critical |
| Overdue actions | Open or in-progress actions past their due date |
| Due in next 30 days | Open obligations whose next deadline is 0–30 days away |

---

## 7. Prerequisites

- Python **3.11 or newer** (`python --version`)
- Node.js **20 or newer** (`node --version`), for the frontend
- Git
- *(Optional, for real AI output)* An Anthropic API key from https://console.anthropic.com. Without a key the app runs in **mock mode**: deterministic heuristics, so the demo and tests still work offline.

---

## 8. Installation

**Windows (PowerShell)**
```powershell
cd GenX-ComplyX
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env      # then edit .env
```

**macOS / Linux**
```bash
cd GenX-ComplyX
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

## 9. Environment variables (`.env`)

| Variable | Default | Meaning |
|----------|---------|---------|
| `LLM_MODE` | `mock` | `claude` = use the Anthropic API; `mock` = offline heuristics |
| `ANTHROPIC_API_KEY` | — | Required when `LLM_MODE=claude` |
| `LLM_MODEL` | `claude-opus-5-5` | Model ID |
| `LLM_EFFORT` | `high` | Reasoning depth: `low` / `medium` / `high` / `xhigh` / `max` |

> The names are `LLM_*`, not `CLAUDE_*`, on purpose: tools such as Claude Code export `CLAUDE_*` variables into the shell, and those would silently override these settings.
| `DATABASE_URL` | `<repo>/complyx.db` | Database URL (SQLite by default) |
| `CORS_ORIGINS` | `http://localhost:5173,…` | Frontend origins allowed to call the API |
| `VITE_API_BASE_URL` (in `frontend/.env`) | `http://localhost:8000` | Address the React UI uses to reach the API |

## 10. Database setup

No manual step is needed: tables are created when the API starts. To reset, stop the API and delete `complyx.db`.

The sample data files are already in the repo. Rebuild them only if you edit the sources:

```powershell
python scripts/make_sample_data.py     # rebuilds data/circulars/*.pdf and data/control_register.xlsx
```

Then load the reference data (users, policy handbook, control register) into the database. This is safe to run any number of times:

```powershell
curl.exe -X POST http://localhost:8000/seed
# → {"users":6,"policies":7,"policy_sections":21,"controls":12}
```

## 11. Running

Use two terminals, both with the virtual environment activated:

```powershell
# Terminal 1 — API
uvicorn backend.app.main:app --reload --port 8000

# Terminal 2 — UI (first time only: npm install; Copy-Item .env.example .env)
cd frontend
npm run dev
```

Open the UI at http://localhost:5173 and the API docs at http://localhost:8000/docs.

## 12. Testing

```powershell
pytest -q                 # backend: all tests run in mock mode, no API key needed
cd frontend
npm run build             # frontend: type-check against the API contract + production build
```

### API contract (the "API freeze")

The frontend's TypeScript types are **generated** from a committed snapshot of the backend API, so the two can't drift apart:

```
backend (FastAPI) ──export──► frontend/openapi.json ──npm run gen:api──► frontend/src/api/schema.d.ts
```

- `tests/test_api_contract.py` fails if the backend API changes but the snapshot wasn't updated.
- `npm run build` fails if the frontend uses a field or endpoint that isn't in the contract.

To make an **intentional** API change:

```powershell
python scripts/export_openapi.py     # 1. update the snapshot (repo root)
cd frontend; npm run gen:api         # 2. regenerate the TypeScript types
npm run build                        # 3. fix whatever the compiler reports
```

Never edit `schema.d.ts` by hand. All API calls go through the typed client in [frontend/src/api/client.ts](frontend/src/api/client.ts).

## 13. Demo walkthrough

1. **Setup** → run `POST /seed` (or use the UI button) to load the policy handbook, control register, and users.
2. **Ingest** → upload the 4 sample PDFs from `data/circulars/` (or paste a regulator URL).
3. **Circulars** → pick one → *Analyze*. You'll see the plain-language summary, the clauses, and the extracted obligations, each with its clause citation, confidence, and a ✅/⚠️ citation-verified badge.
4. **Review queue** → for each finding, see the obligation, the cited clause text, the mapped policy/control, the gap, the severity, and the draft action. Then **Approve / Edit / Reject** it with a comment.
5. **Action items** → approved actions appear under their owners. Move them to *In progress* or *Done*.
6. **Dashboard** → open obligations by severity, overdue items, and what's due in the next 30 days.
7. **Audit trail** → every AI output and human decision, with before/after values.
8. **Ask policy** *(bonus)* → "Can we store customer data in this tool?" The answer cites approved policy sections only.

## 14. Sample data note

The PDFs in `data/circulars/` are **short sample excerpts written for this demo**. They paraphrase the themes of real regulations (RBI KYC Master Direction, RBI/SEBI cyber-security frameworks, DPDP Act 2023 breach notification and consent) and are clearly marked "SAMPLE — not an official document". For a real evaluation, drop official PDFs from rbi.org.in, sebi.gov.in, irdai.gov.in, or meity.gov.in into the upload screen; the pipeline is the same.

## 15. Limitations

- The clause splitter relies on numbered headings. Scanned (image-only) PDFs need OCR, which is not included.
- Mapping puts the whole handbook and register in the prompt. That works for tens of policies; a larger handbook would need retrieval.
- There are no user logins. The reviewer name is typed in, which is fine for a demo but not for production.
