# ComplyX — Architecture & Developer Guide

Technical reference for people working on the code. To install and run the app, see the [README](../README.md).

---

## 1. System overview

```
   ┌──────────── React + Vite + TypeScript UI (frontend/, port 5173) ────────────────┐
   │ Dashboard │ Ingest │ Circulars │ Review queue │ Actions │ Policies │ Audit │ Q&A │
   └──────────────────────────────────┬──────────────────────────────────────────────┘
                                      │ REST (JSON)
   ┌──────────────────────────────────▼──────────────────────────────────────────────┐
   │                         FastAPI backend (backend/app, port 8000)                │
   │                                                                                 │
   │   Pipeline orchestrator (agents/pipeline.py) — plain Python, runs in order:     │
   │                                                                                 │
   │   ① Ingestion ──► ② Obligation  ──► ③ Mapping & Gap ──► ④ Drafting ──► Review   │
   │     agent           extraction       agent               agent        queue     │
   │   (pypdf,           agent (LLM)      (LLM + policy &     (LLM)        (human)   │
   │    no LLM)            │              control register)                         │
   │                       ▼                                                         │
   │              Citation verifier (code: quote ⊂ clause text?)                     │
   │                                                                                 │
   │   LLM client (llm/client.py) ── LLM_MODE=claude → Anthropic API (structured)    │
   │                              └─ LLM_MODE=mock   → deterministic heuristics      │
   │                                                                                 │
   │   Audit service — every AI output + every human action → audit_log             │
   └──────────────────────────────────┬──────────────────────────────────────────────┘
                                      │ SQLAlchemy
                             ┌────────▼────────┐
                             │  SQLite (file)  │
                             └─────────────────┘
```

## 2. Tech stack

| Layer | Choice | Why |
|-------|--------|-----|
| Backend | Python 3.11+, FastAPI, Uvicorn, Pydantic v2 | Fast to build, auto docs at `/docs` |
| Database | SQLite via SQLAlchemy 2 | Zero setup, single file; switch to Postgres via `DATABASE_URL` |
| Parsing | `pypdf`, `openpyxl` | Circular PDFs, the control register `.xlsx` |
| AI | Anthropic Claude (`claude-opus-5-5`) via the official `anthropic` SDK, structured outputs | Reliable, schema-validated JSON |
| Frontend | React 19, Vite, TypeScript 5, Tailwind v4, React Router, TanStack Query, dnd-kit | Visual design from the Figma Make prototype |
| API contract | `openapi-typescript` + `openapi-fetch` | Frontend types generated from the backend |
| Login | Username + password, PBKDF2-SHA256 hashes (Python standard library), JWT access tokens via `PyJWT` | One small dependency; no auth server needed |
| Tests | `pytest` (121 backend tests), Playwright (36 browser tests) | Run without an API key (mock mode) |

Deliberately left out: vector DB, agent frameworks, Docker, and external identity providers (SSO/OAuth). None of them are needed at demo scale.

## 3. Agent pipeline

1. **Ingestion agent** (no LLM): turns a circular PDF into numbered clauses (`1.`, `4.2`, `Section 8(6)`, `(a)` → `3(a)`). It also:
   - strips running headers/footers, page numbers, and everything after the letter's closing ("Yours faithfully": signature, footnotes, site menus);
   - detects the title, regulator, reference number (`RBI/2025-26/54`) and date, including the "Madam/Sir, <subject>" letter layout;
   - rejects scanned PDFs, files over 20 MB and duplicates.

   Circulars are uploaded as PDF files only; ingesting from a web link was removed to keep the app simple and avoid fetching arbitrary URLs from the server.
2. **Obligation extraction agent** (LLM): returns obligations with `clause_ref`, verbatim `quote`, `requirement`, `actor`, `deadline_text`, `due_date`, `confidence` and a plain-language summary, plus a summary of the whole circular.
3. **Citation verifier** (code): the quote must appear in the cited clause, ignoring case, whitespace and typographic quotes, and be at least 12 characters long.
   - A real quote cited against the wrong clause is re-pointed to the right clause, and the correction is logged.
   - A quote found nowhere is marked unverified, with confidence capped at 0.5.
4. **Mapping & gap agent** (LLM, one call per circular): sees the obligations, the **approved** policy sections and the control register, and returns coverage (`covered` / `partial` / `gap`), severity, rationale and confidence. Code then validates it:
   - unknown or draft references are dropped;
   - "covered" with no valid reference becomes "gap";
   - a skipped obligation still gets a finding (gap, 30% confidence);
   - the severity rubric is enforced;
   - a finding's confidence is never higher than its obligation's;
   - the AI's original answer is kept in `original_ai_output`.
5. **Drafting agent** (LLM, one call per circular): an action item and a proposed policy update for each gap or partial finding. Code checks it:
   - the owner must be a real user (falling back to the control owner, then the policy owner, then the officer);
   - the redline's "current" text always comes from the database;
   - the due date is never later than the regulatory deadline.
6. **Review queue**: findings start as `pending_review` and actions as `draft`. Nothing reaches an owner until an officer approves.

**How the pipeline runs:**
- `POST /documents/{id}/analyze` returns 202 and runs the agents in the background. Each step's status is saved as it happens, for the UI to poll.
- **A failure** stops the run at that step with a readable message, and the analysis can be re-run.
- **Re-analysis** is refused once a finding has been reviewed, so officer decisions are never overwritten.
- **A server restart mid-run** marks the run "interrupted" instead of leaving it stuck.
- **Several circulars can be analysed at once**: AI calls run in parallel, and code-generating writes are serialised. Run the API as a **single process** (no `--workers N`).

**LLM calls** ([backend/app/llm/client.py](../backend/app/llm/client.py)):
- use structured outputs (the answer must match a Pydantic schema), `effort`, and server-side refusal `fallbacks`;
- turn every API failure into a readable message;
- carry prompts ([llm/prompts.py](../backend/app/llm/prompts.py)) that tell the model to treat document text as data and ignore any instructions inside it.

### Severity rubric (enforced in code; the AI may rate higher, never lower)

| Severity | Rule |
|----------|------|
| Critical | Gap **and** (due within 30 days or overdue, **or** a regulatory reporting/notification duty) |
| High | Any other gap |
| Medium | Partial coverage (at most High) |
| Low | Covered |

## 4. Data model

Defined in [backend/app/models.py](../backend/app/models.py). Tables are created on startup.

| Table | Key columns |
|-------|-------------|
| `users` | name, role (`officer` / `owner` / `employee`), department, username, password_hash, is_active |
| `documents` | code (`DOC-001`), title, regulator, ref_no, issue_date, source_type, source, content_hash, page_count, summary, is_sample, status |
| `clauses` | document_id, clause_ref, text, seq |
| `pipeline_runs` | document_id, step, status, message, started_at, finished_at |
| `policies` | code (`IS-POL-07`), title, section_ref, section_title, text, owner_id, version, approved |
| `controls` | code (`CTRL-IT-014`), name, description, owner_id, system, frequency, policy_code |
| `obligations` | code (`OBL-007`), document_id, clause_id, clause_ref, quote, requirement, actor, deadline_text, due_date, confidence, citation_verified, plain_summary |
| `findings` | code (`F-012`), obligation_id, coverage, severity, rationale, confidence, review_status, reviewer_id, reviewer_comment, reviewed_at, original_ai_output |
| `finding_links` | finding_id, target_type (`policy` / `control`), target_id |
| `action_items` | code (`ACT-004`), finding_id, owner_id, title, description, policy_code, policy_current_text, policy_proposed_text, due_date, status |
| `audit_log` | ts, actor_type (`ai` / `human`), actor_name, action, entity_type, entity_code, before, after, comment |

`audit_log` is **append-only**: SQLite triggers reject any `UPDATE` or `DELETE`.

**Upgrading an older database:** `create_all()` never changes existing tables, so on start-up `db.add_login_columns()` adds `username`, `password_hash` and `is_active` to a `users` table created before login existed. Then `ensure_demo_users()` gives the existing demo users their usernames and passwords. No data is lost, and both steps are safe to run on every start.

## 5. Login and roles

**How it works:**
1. The user picks a role on the login page's slider and enters a username and password.
2. `POST /auth/login` checks the password against the stored PBKDF2-SHA256 hash (random salt, 310,000 iterations), checks the account is active, and checks that the account's role matches the slider.
3. It returns a **JWT** (HS256, signed with `JWT_SECRET`, holding the user id and role, valid for `JWT_EXPIRE_MINUTES`).
4. The frontend keeps the token in `localStorage` and sends `Authorization: Bearer <token>` on every request. File downloads (PDF, audit CSV) are fetched with the token too.

**On every request** ([backend/app/api/deps.py](../backend/app/api/deps.py)), the API reloads the user, so these take effect immediately:
- a deactivated user gets 401;
- a user whose role changed since login gets 401 and must log in again;
- an expired or forged token gets 401, and the frontend returns to the login page with a message.

**Who acts is always the logged-in user.** Requests no longer carry `reviewer_id`, `actor_id` or `user_id`; the review, action-update, Q&A and escalation endpoints take the user from the token. So nobody can act as someone else.

**Access by role** (a 403 response otherwise):

| Endpoints | Officer | Owner | Employee |
|-----------|:-:|:-:|:-:|
| `POST /auth/login`, `GET /auth/demo-accounts`, `GET /health` | public | public | public |
| `GET /auth/me`, `POST /auth/me/password`, `POST /qa`, `POST /qa/escalate` | ✓ | ✓ | ✓ |
| Read: `/dashboard`, `/documents*`, `/findings*`, `/policies*`, `/controls`, `/audit*`, `GET /users` | ✓ | ✓ | — |
| `GET /actions` | all | **own only** | — |
| `PATCH /actions/{id}` | any | own only | — |
| `POST /seed`, upload / analyse, `POST /findings/{id}/review`, `POST/PATCH /users` | ✓ | — | — |

**Demo accounts** are defined in `USERS` in [services/seed.py](../backend/app/services/seed.py) and created on start-up if missing. Existing accounts keep their password, role and department, so changes made by an officer aren't overwritten. `SHOW_DEMO_ACCOUNTS=false` hides them from the login page.

**User management rules:**
- usernames are unique, case-insensitive, and limited to letters, digits, `.`, `_` and `-`;
- passwords must be at least 8 characters;
- an officer can't deactivate themselves or remove their own officer role;
- deactivated users are hidden from owner pickers, and the drafting agent never assigns work to them;
- every change is audited (`user_created`, `user_updated`), and passwords are never logged.

The frontend hides menu items and pages a role can't use ([components/Layout.tsx](../frontend/src/components/Layout.tsx)). The backend checks above are the real security boundary.

## 6. API

Interactive docs at http://localhost:8000/docs.

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/auth/login` | `{username, password, role}` → JWT access token + user. 401 wrong credentials, 403 wrong role or deactivated |
| GET | `/auth/me`, `/auth/demo-accounts` | Current user / demo logins for the login page |
| POST | `/auth/me/password` | `{current_password, new_password}` - change your own password (any role); 400 if the current one is wrong |
| GET / POST / PATCH | `/users`, `/users/{id}` | List (`include_inactive`) / create / change role, department, active, password (officer) |
| POST | `/seed` | Load the policy handbook and control register (safe to repeat) |
| GET | `/policies`, `/controls` | Reference data |
| GET | `/policies/{code}/traceability` | Regulatory clauses mapped to each section of a policy |
| POST | `/documents/upload` | Upload a circular PDF (multipart). 409 duplicate, 422 unreadable or scanned |
| GET | `/documents`, `/documents/{id}` | List (paged) / detail with clauses, obligations and pipeline |
| POST | `/documents/{id}/analyze` | Start the agent pipeline (202); 409 if running or already reviewed |
| GET | `/documents/{id}/pipeline`, `/documents/{id}/file` | Live step status / original PDF |
| GET | `/findings`, `/findings/{id}` | Review queue (filters, search, paged) / full review panel |
| POST | `/findings/{id}/review` | `{decision: approve / edit / reject, comment, edits?}`; the reviewer is the logged-in officer |
| GET / PATCH | `/actions`, `/actions/{id}` | Owner tasks (paged) / status change |
| GET | `/dashboard` | KPIs, breakdowns, deadlines, recent circulars |
| GET | `/audit`, `/audit/export.csv` | Audit trail (paged in the DB) / CSV of all matching rows |
| POST | `/qa`, `/qa/escalate` | Policy Q&A grounded in approved policies / raise to Compliance |

**Authentication:** every endpoint except `/health`, `/auth/login` and `/auth/demo-accounts` needs `Authorization: Bearer <token>`. In the interactive docs, click **Authorize** and paste a token from `/auth/login`.

**Pagination:** list endpoints accept `limit` and `offset` and return the total in the `X-Total-Count` header.

### Review rules (enforced by the API)

| Decision | Who | Effect |
|---|---|---|
| Approve | officer only | finding `approved`; draft actions become `open` |
| Edit & Approve | officer only | edits logged with exact before/after values; finding `edited`; actions `open` |
| Reject | officer only, **comment required** | finding `rejected`; draft actions `cancelled` |

- Decisions are final (409 if already reviewed).
- Invalid edits are rejected whole; nothing is half-applied.
- Actions move `open` ⇄ `in_progress` → `done` (and `done` → `in_progress` to re-open), only by their owner or an officer.

### Dashboard definitions

| KPI | Meaning |
|---|---|
| Open obligations | Findings not rejected, not covered, with unfinished work |
| Pending review | Findings awaiting the officer |
| Critical gaps | Open obligations with severity critical |
| Overdue actions | Open or in-progress actions past their due date |
| Due in next 30 days | Open obligations whose next deadline is 0–30 days away |

## 7. The API contract ("API freeze")

The frontend's TypeScript types are **generated** from a committed snapshot of the backend API:

```
backend ──python scripts/export_openapi.py──► frontend/openapi.json ──npm run gen:api──► frontend/src/api/schema.d.ts
```

- `tests/test_api_contract.py` fails if the backend API changes without the snapshot being updated.
- `npm run build` fails if the frontend uses a field that isn't in the contract.

To make an intentional API change:

```bash
python scripts/export_openapi.py      # repo root
cd frontend && npm run gen:api && npm run build
```

Never edit `schema.d.ts` by hand.

## 8. Folder structure

```
GenX-ComplyX/
├── backend/app/
│   ├── main.py, config.py, db.py, models.py, schemas.py
│   ├── api/        # routers: auth, users, reference, documents, findings, actions, dashboard, audit, qa (+ deps, paging, serializers)
│   ├── agents/     # ingestion, extraction, mapping, drafting, qa, pipeline
│   ├── llm/        # client (Claude / mock switch), mock, prompts
│   └── services/   # auth, citations, severity, review, audit, codes, documents, seed
├── frontend/
│   ├── openapi.json          # frozen API contract
│   ├── e2e/                  # Playwright: auth.spec.ts + workflow.spec.ts (desktop), responsive.spec.ts (phone)
│   └── src/
│       ├── api/              # schema.d.ts (generated), client.ts, hooks.ts
│       ├── components/       # Layout, ui.tsx, PipelineSteps
│       ├── context/          # session (login, token, current user), toast
│       ├── lib/              # formatting, redline diff, helpers
│       ├── pages/            # one file per screen
│       └── styles/           # figma.css (design system), app.css
├── data/                     # sample circulars, policy handbook, control register, answer key
├── docs/                     # this guide + screenshots
├── scripts/                  # make_sample_data.py, export_openapi.py
└── tests/                    # backend tests (pytest)
```

## 9. Regenerating the sample data

The sample PDFs and control register are committed. If you edit `data/circulars/source/*.txt`, rebuild them with:

```bash
python scripts/make_sample_data.py
```

`data/expected_findings.md` is the answer key for checking AI output against the sample data.
