# ComplyX — AI Regulatory Change & Compliance Copilot

ComplyX helps compliance teams at regulated Indian companies keep up with new regulations. You give it a circular from **RBI, SEBI, IRDAI or MeitY (DPDP Act 2023)** as a PDF, and it:

1. **Reads the circular** and splits it into numbered clauses.
2. **Extracts every obligation**: what must be done, by whom, and by when. Each one quotes the exact clause it comes from, and that quote is checked automatically.
3. **Compares each obligation with your internal policies and controls** and flags gaps, with a severity and a due date.
4. **Drafts the fix**: an action item for the right owner and a proposed policy wording change.
5. **Waits for a compliance officer** to approve, edit or reject every finding. Nothing reaches an owner without sign-off, and every step is recorded in an audit trail.

It also includes an **employee Q&A assistant** ("Can we store customer data in Google Sheets?") that answers only from approved policies.

> The app runs fully **offline in demo mode**, with no API key needed. Add an Anthropic API key to use real AI (see [Using real AI](#using-real-ai-optional)).

| Dashboard | Review Queue |
|---|---|
| ![Dashboard](docs/screenshots/dashboard.png) | ![Review Queue](docs/screenshots/review-queue.png) |
| **Action Items (drag & drop)** | **Works on phones** |
| ![Action Items](docs/screenshots/action-items.png) | ![Mobile review](docs/screenshots/mobile-review.png) |
| **Login with role slider** | |
| ![Login](docs/screenshots/login.png) | |

---

## Contents

- [What you need](#what-you-need)
- [Install and run (step by step)](#install-and-run-step-by-step)
- [Logging in](#logging-in)
- [Your first demo (5 minutes)](#your-first-demo-5-minutes)
- [Starting the app again later](#starting-the-app-again-later)
- [Using real AI (optional)](#using-real-ai-optional)
- [Configuration](#configuration)
- [Running the tests](#running-the-tests)
- [Troubleshooting](#troubleshooting)
- [Project structure](#project-structure)
- [About the sample data](#about-the-sample-data)
- [Limitations](#limitations)

---

## What you need

Install these first. Check each one by running its command in a terminal.

| Tool | Version | Check with | Download |
|------|---------|------------|----------|
| **Git** | any recent | `git --version` | https://git-scm.com/downloads |
| **Python** | **3.11 or newer** | `python --version` (macOS/Linux: `python3 --version`) | https://www.python.org/downloads/ |
| **Node.js** | **22 LTS** recommended (minimum 20.19) | `node --version` | https://nodejs.org/ |

> **Windows users, two things:**
> 1. When installing Python, tick **"Add python.exe to PATH"** on the first screen of the installer.
> 2. **Clone into a short folder path**, such as `C:\Projects\GenX-ComplyX`. One of the Python libraries has very long internal file names. Inside deep folders (OneDrive, `Documents\...\...`) Windows' 260-character path limit breaks the install with *"Could not install packages due to an OSError … Long Path support"*. If you must use a deep folder, [enable long paths](#troubleshooting) once instead.

You do **not** need a database server, Docker or an API key.

---

## Install and run (step by step)

The app has two parts that run at the same time:

| Part | What it is | Address |
|------|-----------|---------|
| **Backend** | Python API that does the analysis and stores the data | http://localhost:8000 |
| **Frontend** | The website you use | http://localhost:5173 |

Steps 1–4 are a **one-time setup**. Choose the commands for your system: **Windows (PowerShell)** or **macOS / Linux (Terminal)**.

### Step 1 — Clone the repository

Open a terminal in the folder where you keep projects (Windows: a short path such as `C:\Projects`), then run:

```bash
git clone https://github.com/Siddartha57/GenX-ComplyX.git
cd GenX-ComplyX
```

All the commands below are run from inside this `GenX-ComplyX` folder unless a step says otherwise.

### Step 2 — Set up the backend (Python)

Create an isolated Python environment, install the dependencies, and create your settings file.

**Windows (PowerShell)**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

**macOS / Linux**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

After activation your prompt starts with `(.venv)`.

> **Windows: if `Activate.ps1` gives "running scripts is disabled on this system"**, run this once, then try again:
> `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`

### Step 3 — Set up the frontend (Node.js)

```bash
cd frontend
npm ci
cd ..
```

`npm ci` installs the exact library versions recorded in `package-lock.json`. It takes a minute or two the first time.

### Step 4 — Check the installation (optional, recommended)

```bash
pytest -q
```

You should see **`121 passed`**. This runs the backend test suite in demo mode and takes about 30 seconds. With the virtual environment active, this command is the same on every system.

### Step 5 — Start the backend (Terminal 1)

In the terminal where the virtual environment is active (`(.venv)` in the prompt):

```bash
uvicorn backend.app.main:app --port 8000
```

Wait for `Uvicorn running on http://127.0.0.1:8000`. **Keep this terminal open.**

To check it: http://localhost:8000/health should show `{"status":"ok", ...}`.

### Step 6 — Start the frontend (Terminal 2)

Open a **second** terminal in the `GenX-ComplyX` folder:

```bash
cd frontend
npm run dev
```

Wait for `Local: http://localhost:5173/`. **Keep this terminal open too.**

### Step 7 — Open the app

Go to **http://localhost:5173** in your browser (Chrome, Edge, Firefox or Safari).

You'll see the **login page**. Leave the slider on **Officer**, click the **Priya Menon** demo account to fill in the form (or type `priya` / `Priya@123`), and click **Sign in as Compliance Officer**. The full list of accounts is in [Logging in](#logging-in).

On the first visit, click **Load reference data** on the Dashboard. This loads the sample company's policy handbook and control register. Then follow [Your first demo](#your-first-demo-5-minutes).

To stop the app, press `Ctrl + C` in both terminals.

---

## Logging in

Every user signs in with a **username and password**. On the login page, first move the **role slider** to your role (**Officer**, **Owner** or **Employee**). If the account doesn't have that role, the login is refused and the message tells you which role to choose.

These demo accounts are created automatically the first time the backend starts. The login page lists them for the role you select; click one to fill in the form.

| Role | Name | Username | Password | What they can do |
|------|------|----------|----------|------------------|
| Compliance Officer | Priya Menon | `priya` | `Priya@123` | Everything: ingest and analyse circulars, approve/edit/reject findings, move any action, manage users |
| Control Owner | Rahul Verma | `rahul` | `Rahul@123` | See circulars, findings, policies and the audit trail; work on **their own** action items |
| Control Owner | Anita Rao | `anita` | `Anita@123` | Same as above |
| Control Owner | Suresh Iyer | `suresh` | `Suresh@123` | Same as above |
| Control Owner | Meera Shah | `meera` | `Meera@123` | Same as above |
| Employee | Karan Mehta | `karan` | `Karan@123` | Only the **Ask Policy** assistant |

- **The menu shows only what your role can use.** Opening another page's address takes you back to your role's home page, and the backend refuses the request anyway.
- **A login lasts 8 hours** and survives a page refresh. Use **Sign out** (top right) to switch users.
- **Your profile:** click your name or picture at the top right. Every role gets a profile page showing their details, what their role can do and a summary of their own work. You can also **change your password** there.
- **Officers manage users** in **Users** (in the menu): add a person with a role and a starting password, change someone's role or department, reset a password, or deactivate an account. Changing a role or deactivating an account signs that person out at once. Every change is written to the audit trail, without the password.

> These passwords are for a local demo. Before putting ComplyX anywhere other people can reach it, set your own `JWT_SECRET`, set `SHOW_DEMO_ACCOUNTS=false`, and change the demo passwords in **Users**.

---

## Your first demo (5 minutes)

ComplyX uses a fictional company, **Acme FinServ Ltd.**, with 4 sample circulars in [`data/circulars/`](data/circulars/).

Sign in as the **Compliance Officer** (`priya` / `Priya@123`). Steps 4 and 8 show you how to try the other roles.

1. **Ingest Circulars** → click the upload box, choose `data/circulars/02_rbi_cyber_incident_reporting.pdf`, then click **Upload & analyse**. Watch the 5 AI agents run: reading, extracting obligations, verifying citations, mapping to policies, and drafting actions. Repeat for the other 3 PDFs if you like. More test files, including ones that should be refused (scanned, duplicate, not a PDF), are in [`data/test_files/`](data/test_files/README.md).
2. **Circulars** → open the circular. You'll see a plain-language summary, the original text with obligation clauses highlighted, and the extracted obligations. Click an obligation to jump to its source clause.
3. **Review Queue** → each finding shows:
   - the source clause, with a ✓ when the quote was verified against it;
   - the obligation: what, who, and by when;
   - the matching policy and control;
   - the gap and its severity;
   - the drafted action, with the policy change as a redline.

   Then choose:
   - **Approve**;
   - **Edit & Approve** to change the severity, owner, due date or policy text;
   - **Reject**, which needs a comment.
4. **Action Items** → approved work appears on a board. **Drag** a card from *Open* to *In Progress*. Then **Sign out** and sign in as a **Control Owner** (e.g. `rahul` / `Rahul@123`): you see only your own tasks.
5. **Dashboard** → the counts, severity chart, coverage chart and deadlines (overdue in red) reflect what you just did.
6. **Audit Trail** → every AI step and human decision with before/after values. Click a row for details, or **Export CSV**.
7. **Policies & Controls** → open a policy to see which regulatory clauses depend on it.
8. **Ask Policy** → sign out, sign in as the **Employee** (`karan` / `Karan@123`) and ask *"Can we store customer data in Google Sheets?"* The answer is **No**, with links to the policy sections. Ask something no policy covers and click **Raise to Compliance**.

You can also ingest a **real circular**: download its PDF from the regulator's website (rbi.org.in, sebi.gov.in and so on) and upload it the same way.

---

## Starting the app again later

You don't need to repeat the setup. Open two terminals in the `GenX-ComplyX` folder:

**Terminal 1 — backend**
```powershell
.\.venv\Scripts\Activate.ps1                     # macOS/Linux: source .venv/bin/activate
uvicorn backend.app.main:app --port 8000
```

**Terminal 2 — frontend**
```bash
cd frontend
npm run dev
```

Then open http://localhost:5173. Your data is kept in `complyx.db`.

**To start over with an empty database:** stop the backend, delete `complyx.db` (and the `data/uploads/` folder), start the backend again, and click **Load reference data**.

---

## Using real AI (optional)

By default ComplyX runs in **demo (mock) mode**. Simple built-in rules stand in for the AI, so it works offline and gives the same results every time. To use **Anthropic's Claude** instead:

1. Create an API key at https://console.anthropic.com.
2. Open the `.env` file in the `GenX-ComplyX` folder and set:
   ```ini
   LLM_MODE=claude
   ANTHROPIC_API_KEY=sk-ant-...your key...
   ```
3. Restart the backend (`Ctrl + C`, then start it again).

The left sidebar shows which mode is active (`AI: mock` or `AI: claude`). Each analysis makes a few API calls, which are billed to your Anthropic account.

> Keep your key private. `.env` is listed in `.gitignore`, so it is never committed.

---

## Configuration

**Backend:** settings live in `.env` in the project root (copied from [`.env.example`](.env.example)). The defaults work as they are.

| Setting | Default | What it does |
|---------|---------|--------------|
| `LLM_MODE` | `mock` | `mock` = offline demo mode, `claude` = real AI |
| `ANTHROPIC_API_KEY` | *(empty)* | Your Anthropic key, needed only when `LLM_MODE=claude` |
| `LLM_MODEL` | `claude-opus-5-5` | Which Claude model to use |
| `LLM_EFFORT` | `high` | How hard the AI thinks: `low`, `medium`, `high`, `xhigh`, `max` |
| `DATABASE_URL` | `complyx.db` in the project folder | Where data is stored (SQLite) |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Web addresses allowed to call the backend |
| `JWT_SECRET` | a built-in demo value | Key that signs login tokens. **Set your own long random value** for anything beyond a local demo: `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `JWT_EXPIRE_MINUTES` | `480` | How long a login lasts (8 hours) |
| `SHOW_DEMO_ACCOUNTS` | `true` | List the demo usernames and passwords on the login page |

**Frontend (optional):** copy `frontend/.env.example` to `frontend/.env` only if the backend is **not** at `http://localhost:8000`:

| Setting | Default | What it does |
|---------|---------|--------------|
| `VITE_API_BASE_URL` | `http://localhost:8000` | Where the website finds the backend |

> Settings are named `LLM_*`, not `CLAUDE_*`, on purpose. Some tools set `CLAUDE_*` variables in your terminal, and those would otherwise override your settings.

---

## Running the tests

Backend tests (no API key needed):
```bash
pytest -q                              # expect: 121 passed
```

Frontend type-check and production build:
```bash
cd frontend
npm run build
```

Browser tests: the whole workflow clicked through in a real Chrome, on desktop and phone screen sizes.
```bash
cd frontend
npx playwright install chromium        # first time only (downloads a test browser)
npm run test:e2e                       # expect: 36 passed
```

The browser tests start their own servers on ports 8001 and 5174 with a **temporary** database. They never touch your data, and they can run while your own copy of the app is open.

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `python` is not recognised (Windows) | Reinstall Python and tick **"Add python.exe to PATH"**, or use `py` instead of `python`. |
| `python: command not found` (macOS/Linux) | Use `python3` instead of `python`. |
| `pip install` fails with *"OSError … Long Path support"* (Windows) | The project folder path is too long. Either clone into a short folder such as `C:\Projects\GenX-ComplyX` (delete `.venv` and redo Step 2), or enable long paths once in an **Administrator** PowerShell: `New-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem" -Name LongPathsEnabled -Value 1 -PropertyType DWORD -Force`, then restart the terminal. |
| `ModuleNotFoundError: No module named 'anthropic.types.shared'` | A previous install was cut off by the path-length problem above. Fix it as above, then delete `.venv` and redo Step 2. |
| "running scripts is disabled" when activating (Windows) | Run `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`, then activate again. |
| `ModuleNotFoundError` when starting the backend | The virtual environment isn't active. Activate it (Step 2), then run the command again **from the `GenX-ComplyX` folder**, not from inside `backend/`. |
| The website says **"Cannot reach the ComplyX API"** | The backend isn't running. Start it (Step 5) and check http://localhost:8000/health. |
| `npm ci` fails or Vite won't start | Check `node --version` is 20.19 or newer (22 LTS recommended), then delete `frontend/node_modules` and run `npm ci` again. |
| "Port 8000 / 5173 is already in use" | Another copy is still running. Close the other terminal, or stop the process using that port. |
| Dashboard shows a **Load reference data** card | Normal on first run. Click it. |
| Login says **"Incorrect username or password"** | Check the [demo accounts](#logging-in). If an officer changed the password, ask them to reset it in **Users**. |
| Login says **"This is a … account - select … on the slider"** | Move the role slider to the role named in the message. |
| You're sent back to the login page with **"Your session has ended"** | Your 8-hour login expired, an officer changed your role or deactivated you, or the backend's `JWT_SECRET` changed. Sign in again. |
| Forgot the officer password and can't sign in | Stop the backend, delete `complyx.db`, and start it again: the demo accounts are recreated (this also removes all ingested data). |
| "This circular was already ingested" | Each circular can be added once. Use **Open existing circular**, or start over with an empty database. |
| "Could not parse PDF — scanned image detected" | The PDF is a scanned image with no text. Use a text-based PDF (one where you can select text). |
| Changed the backend port | Set `VITE_API_BASE_URL` in `frontend/.env` and add the frontend address to `CORS_ORIGINS` in `.env`. |
| Real AI: "API key is missing or invalid" | Check `ANTHROPIC_API_KEY` in `.env` and restart the backend. |

---

## Project structure

```
GenX-ComplyX/
├── backend/app/        Python API: AI agents, review rules, audit trail
├── frontend/           React website (Vite + TypeScript + Tailwind)
├── data/               Sample circulars, policy handbook, control register
├── docs/               Architecture guide and screenshots
├── scripts/            Helpers to regenerate sample data and the API contract
├── tests/              Backend tests
├── requirements.txt    Python dependencies
└── .env.example        Settings template (copy to .env)
```

For how it works inside (agent pipeline, citation checking, severity rules, data model, full API list, review rules), see **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**.

Once the backend is running, interactive API documentation is at http://localhost:8000/docs.

---

## About the sample data

- **Circulars**: the 4 PDFs in `data/circulars/` are short **sample excerpts written for this demo**. They follow the themes of real regulations (RBI KYC, RBI and SEBI cyber security, the DPDP Act 2023) and every page is marked **"SAMPLE — not an official regulatory document"**.
- **Company**: Acme FinServ Ltd. and all its people, policies and controls are **fictional**.
- **Real circulars**: to try one, download the official PDF from the regulator's website and upload it. The process is the same.

## Limitations

- **Scanned PDFs** (images of text) are not supported. There is no OCR.
- **Login is kept simple:** no "forgot password" email, no lock-out after failed attempts, and no single sign-on. Tokens can't be revoked one by one before they expire (but deactivating a user or changing their role takes effect at once).
- **Mapping puts the whole policy handbook into the AI prompt.** That suits tens of policies; a very large handbook would need a search step.
- **Run the backend as a single process** (the default command above). Don't add `--workers`.
