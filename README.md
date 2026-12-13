# Tech Interviewer Agent

An AI agent that conducts a technical interview round for fresher SDE
roles — DSA, DBMS, core CS and live coding — then produces a skill-wise
scorecard with evidence and a hire / hold / reject recommendation for
the human panel.

Built with **Python + FastAPI + PostgreSQL** and a plain HTML/CSS/JS
frontend (no build step), deployed on **AWS** (Docker) with the
database on AWS RDS PostgreSQL. The flow, screens and
guardrails follow the assignment PDF exactly; where the stack differs
from the PDF's proposal, the table below says so plainly.

A short readable overview — problem, interview flow, tech stack,
architecture, panel separation and future improvements — is in
[`docs/project-overview.pdf`](docs/project-overview.pdf).

> **Try it in 10 seconds:** open the deployed link, then open
> **Panel view** — a completed **demo session** (clearly labelled
> "Demo") is seeded into PostgreSQL on first startup, so you
> immediately see a finished scorecard with evidence. Or start your
> own interview from the candidate page.

## Tech stack: assignment PDF proposal vs this build

| Part | PDF proposed | This build | Why |
|---|---|---|---|
| Frontend | Next.js | HTML/CSS/JavaScript + CodeMirror editor | No build step; simple to explain and demo |
| Backend | Next.js server side (implied) | FastAPI (Python) | My main stack; I can explain and debug every part |
| Database | PostgreSQL (Supabase) | PostgreSQL (AWS RDS) | Same PostgreSQL as proposed; hosted on AWS with the app |
| LLM grading | Claude API with tool use | Groq/Gemini via LiteLLM (key required) | Free tier; same LLM-as-judge idea |
| Code runner | Sandboxed container | Timed subprocess, Python/JavaScript/C++ (5s limit, output caps) | A container sandbox is the production step; documented as a limitation below |
| ATS integration | Push results to ATS | Not built — listed under "What I would build next" | No ATS access was given in the assignment |
| Deployment | Not specified | Docker on AWS, `DATABASE_URL`/`GROQ_API_KEY` as host env vars | My choice; the submission requires a production link |
| Build method | "Build with vibe coding" (AI pair-programming) | Built exactly that way, then hardened with automated tests | Matches the PDF |

The PDF calls its stack a "design sketch" and asks to confirm
systems, access, policies and approvals with the client before
development — so the functional requirements (flow, screens,
guardrails, outputs) were followed exactly, while stack choices were
adapted to what I can explain and defend, and documented here rather
than hidden.

## Interview flow (5 stages)

| Stage | What happens |
|---|---|
| 01 Candidate | Profile form (name, email, college) starts a session |
| 02 DSA | 3 concept questions graded easy → medium → hard |
| 03 DBMS & Core CS | 2 DBMS + OS + networks + OOP questions |
| 04 Coding | 2 problems in a code editor (Python, JavaScript or C++), run against hidden tests |
| 05 Scorecard | Skill-wise ratings, evidence, recommendation (panel only) |

After every concept answer the agent asks **one follow-up probe
question** before moving on. A session state machine on the server
enforces the stage order — stages cannot be skipped or answered out
of order (the API returns `409 Conflict`). The candidate page shows a
stage stepper (Profile → DSA → DBMS & Core CS → Coding → Done) so
candidates always know where they are.

## Architecture

```
                        ┌─────────────────────────────────────────┐
  CANDIDATE             │              FastAPI app                │
  ┌──────────────┐      │                                         │
  │ /  candidate │─JSON─▶  session state machine (app/main.py)    │
  │    test page │      │    profile → DSA → core CS → coding     │
  │  code editor │      │         │              │         │      │
  └──────────────┘      │  question bank    grading     code      │
                        │  + fixed plan   LLM judge /  runner     │
  PANEL                 │  (questions.py)              (runner.py)│
  ┌──────────────┐      │                                         │
  │ /panel       │─JSON─▶  scorecard.py ── skill ratings,        │
  │ /scorecard   │      │    evidence, hire/hold/reject           │
  │ notes (.md)  │      │  notes.py ────── interview notes export │
  └──────────────┘      │  seed.py ─────── demo session on boot   │
                        │         │                               │
                        │     PostgreSQL (app/db.py, psycopg)     │
                        │     sessions · answers · coding_results │
                        └─────────────────────────────────────────┘
  data/question_bank.json — 30 concept questions + 5 coding problems,
  each with rubric points and a follow-up probe.
```

**Grading.** Each concept answer (+ its follow-up answer) is scored
against the question's fixed rubric:

- Grading is **LLM-as-judge only** (LiteLLM, Groq primary, Gemini
  fallback, temperature 0; `GROQ_API_KEY` or `GEMINI_API_KEY`
  required). The judge returns structured JSON: score,
  per-rubric-point evidence quoting the candidate's own words, and
  feedback. The reply is parsed defensively (markdown fences,
  surrounding prose, string scores) and validated before storing.
  If every provider fails, the candidate is asked to submit again —
  the answer is kept, no score is ever guessed. Follow-up probes
  use the LLM too, with the bank's stored follow-up as fallback.

**Per-question timer.** The candidate page shows a countdown per
step (concept answer 3 minutes, follow-up 2 minutes, coding 15
minutes) and auto-submits whatever is written when time runs out.
It is a frontend timer; backend enforcement of the deadline is a
production next step (see Limitations).

**Integrity checks.** Pasting is disabled in answer boxes and the
code editor — answers and code must be typed. Leaving the interview
tab is counted per session, warned on screen, and flagged in the
panel ("Tab switches: N"). The follow-up probe itself is an
anti-cheating measure: it is built from the candidate's own answer,
so a copied answer stalls at the follow-up.

**Coding round.** Problems are stdin/stdout style: the candidate
picks Python, JavaScript or C++ and writes a full program. "Run tests" and "Submit" execute the
code in a separate subprocess (5s timeout per test, temp directory,
capped output) against hidden test cases and report only pass/fail
counts.

**Scorecard.** Scores aggregate per skill (DSA, DBMS, Core CS,
Coding) with colour-coded bars (green ≥70%, amber 50–69%, red <50%).
Recommendation thresholds on the overall percentage: **≥70% Hire,
50–69% Hold, <50% Reject**. Every rating carries evidence lines
(rubric points covered/missed, hidden-test pass counts). The panel
can also download **interview notes** (markdown) per session —
candidate, per-question scores + evidence, coding results,
recommendation, and blank lines for the human panel's decision.

**Demo session.** On startup, if the sessions table is empty, one
completed sample interview is seeded (realistic answers with fixed demo grades, flagged as demo and labelled "Demo"
in the panel). Seeding is idempotent — restarts never duplicate it —
so reviewers see a finished scorecard immediately instead of an
empty panel.

## Database (PostgreSQL, required)

The app is **PostgreSQL-only**. It reads its connection string from
the `DATABASE_URL` environment variable — set in your shell, on
your host, or in a local `.env` file loaded automatically at
startup (real env vars take precedence over `.env` values) — and
**fails fast at startup with instructions if it is missing** — it
never silently runs without persistence. Tables are created automatically on first
start (`CREATE TABLE IF NOT EXISTS`), and the demo session seeds
itself into an empty database.

Get a database and wire it up (AWS RDS):

1. AWS Console → **RDS** → **Create database** → PostgreSQL →
   **Easy create** → **Free tier**.
2. Set a DB instance identifier, master username `postgres`, and a
   strong master password (letters and numbers only — special
   characters break the connection URL). Create the database.
3. When it is available, open it → **Modify** → set **Public
   access: Yes**, and in its security group allow inbound TCP
   **5432**. Without this the app cannot connect.
4. Copy the **Endpoint** and build the connection string:
   `postgresql://postgres:YOUR_PASSWORD@ENDPOINT:5432/postgres`
5. Give it to the app as `DATABASE_URL` in a local `.env` file
   (loaded automatically at startup), or set it in the host's
   environment variables when deployed (AWS / Docker `-e` flag) —
   do not ship a `.env` file. **Never commit it to git or paste it
   in chat** — it contains the database password.
6. Verify: open `https://<your-deployed-url>/api/health` — it should
   show `"database": "postgres"`.

Details handled in `app/db.py`: a `postgres://` scheme is
normalised to `postgresql://`, and `sslmode=require` is added
automatically for external hosts (localhost URLs are left alone
for local development).
Connections are opened per operation — simple and robust at this
scale, with no stale pooled connection to a cloud database; a
connection pool is the production upgrade at real traffic.

> **Free-tier note:** RDS free tier covers this demo window; stop
> or delete the instance after the assignment so it never bills.

## Guardrails — and where each is enforced in code

| Guardrail (from spec) | Enforced in |
|---|---|
| Same question bank and rubric for every candidate | `build_round_plan()` in `app/questions.py` — fixed, deterministic plan, no per-candidate randomness. Tested: two candidates get the same first question. |
| No bias on college or background | Grading prompts in `app/grading.py` score only against rubric points and explicitly ignore college/background/style; College is stored for panel records, never passed to the grader. |
| Answers never shown to the candidate | `public_question()` in `app/questions.py` strips rubric, follow-up text and hidden tests server-side; candidate endpoints return only that shape. Coding runs return pass/fail counts only (`app/runner.py`). `tests/test_no_leak.py` walks a full interview and asserts no rubric/test string appears in any candidate payload. Scores are never returned to the candidate. |
| Final hiring decision stays with the human panel | `app/scorecard.py` labels output a *recommendation* with a human-checkpoint note; interview notes end with blank decision lines for the panel; the candidate only sees "the panel will review your scorecard". |
| Consistency across candidates | Same plan + same rubric + temperature 0 for the LLM judge (`app/grading.py`). |
| Demo never breaks | LLM grading failure asks the candidate to retry with the answer kept (`grade_answer` in `app/grading.py`); follow-up probes fall back to the bank; demo session seeded on empty database (`app/seed.py`); missing `DATABASE_URL` fails fast with setup instructions instead of running stateless (`app/db.py`). |

## Run locally

You need a PostgreSQL connection string first (see **Database**
above — the RDS endpoint string works from your laptop and from
the deployed app, once public access and port 5432 are open).

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # then edit .env: DATABASE_URL
                                 # (AWS RDS endpoint string),
                                 # GROQ_API_KEY, ADMIN_PASSWORD
                                 # (Windows: copy .env.example .env)
uvicorn app.main:create_app --factory --reload
# or simply: python -m app.main
```

The app loads `.env` automatically at startup, so there is nothing
to export in every new terminal. (Exporting `DATABASE_URL` in your
shell instead also works — a real environment variable takes
precedence over the `.env` value.) `.env` is gitignored: never
commit it.

Open http://127.0.0.1:8000 — candidate page. Panel view:
http://127.0.0.1:8000/panel (the seeded demo session is already
there). The `--factory` flag tells uvicorn to call `create_app()`
to build the app — the same entry point tests use to inject a fake
database.

Grading needs an LLM key: put `GROQ_API_KEY` (free from
https://console.groq.com → API Keys) in your `.env` locally, or set
it in your shell / hosting dashboard; see `.env.example`. Keys are
read only from the environment (or local `.env`), never hardcoded.

Run the tests — 18 tests, each one easy to explain: full interview
flow, mocked-LLM grading, code runner in all three languages,
no-answer-leak, panel login, one-attempt-per-email, tab-switch
flag, demo seeding. **The suite needs no real database and no
credentials** — tests inject an in-memory fake with the same
interface as the PostgreSQL layer (`tests/fake_db.py`):

```bash
python -m pytest tests/ -q
```

## Deploy

The app reads `PORT` from the environment (default 8000) and
requires `DATABASE_URL`. Set both as environment variables wherever
you deploy — do not ship a `.env` file to the host (it is a
local-development convenience, and host env vars take precedence
over it anyway) — plus
optionally `GROQ_API_KEY` for real LLM grading (free key from
https://console.groq.com → API Keys; verify via `/api/health`
showing `"llm_grading": true`).

### AWS EC2 with Docker (primary)

A `Dockerfile` is included (Python 3.12 slim, dependencies cached
in their own layer, runs uvicorn on `0.0.0.0:$PORT`).

```bash
# On the EC2 instance (Docker installed, repo cloned):
docker build -t tech-interviewer-agent .
docker run -d --name tech-interviewer-agent --restart unless-stopped \
  -p 8000:8000 \
  -e DATABASE_URL="<your Render Postgres External Database URL>" \
  -e GROQ_API_KEY="<optional>" \
  tech-interviewer-agent
```

Then open the port in the instance's **security group** (inbound
TCP 8000, or put nginx/a load balancer in front on 80/443) and
visit `http://<ec2-public-ip>:8000`. Check
`http://<ec2-public-ip>:8000/api/health` shows
`"database": "postgres"`. `DATABASE_URL` is passed at run time
only — it is never baked into the image.

### AWS EC2 without Docker (alternative)

```bash
git clone <your-repo-url> && cd tech-interviewer-agent
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export DATABASE_URL="postgres://..."
uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000
```

For a service that survives reboots, run that command under
**systemd** (a small unit file with `Environment=DATABASE_URL=...`,
`ExecStart=/path/.venv/bin/uvicorn app.main:create_app --factory
--host 0.0.0.0 --port 8000`, `Restart=on-failure`), and open the
port in the security group as above.

## Project structure

```
app/
  main.py        FastAPI routes, session state machine, page serving
  questions.py   bank loading, fixed round plan, candidate-safe views
  grading.py     LLM-as-judge grading, follow-up probes
  runner.py      subprocess code runner vs hidden tests
  scorecard.py   skill aggregation, recommendation thresholds
  notes.py       interview notes (markdown) export for the panel
  seed.py        demo session seeded on an empty database
  db.py          PostgreSQL storage (psycopg, DATABASE_URL)
data/
  question_bank.json   30 concept questions + 5 coding problems
static/
  candidate.html/.js   candidate test page (stage stepper, CodeMirror)
  panel.html/.js       interviewer panel view (badges, notes links)
  scorecard.html/.js   scorecard report (colour-coded skill bars)
  styles.css
tests/           18 pytest tests: flow, grading, runner (all 3
                 languages), no-leak, panel login, one-attempt,
                 tab-switch flag, seed; fake_db.py = in-memory DB
Dockerfile       container image for AWS / any Docker host
.env.example     required DATABASE_URL + LLM key + admin password
```

## Honest limitations

- **Code runner is not a true sandbox.** Subprocess + timeout + temp
  dir stops infinite loops and output floods, but candidate code
  could still read files or use the network. Production: run each
  submission in a locked-down container (no network, read-only FS,
  CPU/memory limits), as the spec's "sandboxed container" suggests.
- **Grading needs an LLM key.** There is no offline grader by
  design: if Groq and Gemini are both unreachable, grading pauses
  and the candidate retries — a score is never guessed.
- **Timer is frontend-only.** The countdown auto-submits on time,
  but a determined candidate could tamper with the page. Production:
  store the question start time server-side and enforce the deadline
  on submit.
- **One attempt per email, but email is not verified.** The same
  email cannot start a second interview, yet a candidate could
  still return with a different email. Production: per-candidate
  invite links (one-time tokens) and email OTP verification.
- **Panel login is a single shared admin password.** Set
  `ADMIN_PASSWORD` on the host and `/panel`, `/scorecard` and
  `/api/panel/*` require username `admin` + that password
  (candidates never log in). Without it the panel is open, which
  is only for local development. Production: per-interviewer
  accounts and candidate invite links.
- **Free-tier database.** The demo database is an AWS RDS free-tier
  instance. Data persists across app restarts/redeploys; stop or
  delete the instance after the assignment so it never bills.
- **Connection per operation.** Simple and robust at demo scale; a
  connection pool (`psycopg_pool`) is the upgrade for real traffic.
- **Question bank is fixed at 10 questions per round** drawn from
  30+ bank questions, identical for every candidate (by design, for
  consistency).

## What I would build next

1. **Per-interviewer accounts + candidate invite links**, so each
   panellist has their own login (today: one shared admin password)
   and each candidate gets a private session URL.
2. **ATS push** from the scorecard API
   (`GET /api/panel/sessions/{id}/scorecard` is the natural
   integration point the spec asks for), plus a connection pool for
   the database layer.
3. **Sandboxed code runner** in a locked-down container, with
   support for more languages than Python.
4. **Rotating equivalent-difficulty question variants** per
   candidate — same rubric, different surface questions — with
   difficulty and rubric weights agreed with a senior engineer (per
   the spec's development note), plus score-distribution analytics
   to check the rubric stays fair across cohorts.
5. **Voice mode** for the concept rounds (speech-to-text answers),
   closer to a real spoken interview.


## Logging

Simple console logging is built in — one line per important event
(app start, interview started, answer graded, coding submitted,
tab-switch flagged, admin login denied, grading/provider failures
with the full error). Logs appear in the terminal locally and in the
host logs on AWS. Keys, passwords, answers and code are never logged.
Set `LOG_LEVEL=DEBUG` in the environment for more detail.
