# Leadline: Lead Management & Automation

A mini-CRM for a small agency or sales team. Leads come in from website forms (signed webhooks), the REST API, manual entry and CSV imports. Each lead lands in one pipeline exactly once: duplicates are caught. The team gets notified by background jobs, and every lead keeps a full history.

> Portfolio project. Backend: Django REST Framework, PostgreSQL, Celery and Redis. Frontend: React and TypeScript. Runs in Docker.

![Today screen: leads waiting for a reply, pipeline and lead sources](docs/screenshots/02-today.png)

## The problem it solves

Leads get lost across email, forms, spreadsheets and messengers. Nobody has the full picture, and people forget to reply on time. Leadline puts every lead in one list, shows what needs attention today, and automates the routine: notifications, follow-up dates and duplicate checks.

## Live demo

**https://lead-crm-4ebb.onrender.com**

On the login page, pick **Sales manager** or **Admin** to sign in to a demo account in one click.

- The demo runs on a free plan and sleeps when idle, so the first visit can take 30–60 seconds.
- Demo data is restored on every start, so feel free to move deals, add notes or import a CSV.
- To see the webhook in action, open **Integrations** and use the "Try it" buttons: new submission, the same person again, and the same request resent.
- Demo data is fictional: made-up names, `@example.com` emails and `555` phone numbers.

## Features

**Lead intake from four channels**
- Manual entry in the app, the REST API (`POST /api/leads/`), a signed webhook for external forms, and CSV import.
- One deduplication rule for every channel. Email (case-insensitive) is the main key. When there is no email, the phone number (digits only) is used.
- A duplicate never creates a second lead and never overwrites existing data. Only empty fields (phone, company) are filled in, and the repeat submission is added to the existing lead's history together with what was submitted.

**Working with leads**
- Lead list with search (name, email, phone, company), filters (stage, source, owner, "due today or overdue"), sorting and pagination. Filters are kept in the URL.
- Pipeline board: New → Contacted → Qualified → Won / Lost. Drag a card to move a deal. The stages are configurable.
- Lead card with contact details, owner, next contact date, notes and a timeline of everything that happened: created, stage changes, notes, assignments, notifications and repeat submissions.
- The "Today" screen shows open leads whose next contact is today or overdue, a pipeline summary, where leads come from and the latest activity.

**CSV import with preview**
- Upload a file, then see what will happen to every row before anything is saved: will be added, already in the CRM, repeated in this file, or has errors (with the reason).
- Header aliases (`Full Name`, `E-mail`, `Organization`…), comma, semicolon or tab separators, UTF-8 and Windows-1251 files, and size and row limits.
- The confirmed import runs as a background job, all-or-nothing. Duplicates are checked again at that moment.

**Secure webhook** (`POST /api/webhooks/leads/`)
- HMAC-SHA256 signature of `timestamp.body` with a shared secret, compared in constant time. Without a valid signature nothing is stored.
- Timestamp window (5 minutes) against replayed requests.
- Payload validation with field-level errors.
- `Idempotency-Key`: repeating a request with the same key returns the stored answer and creates nothing. The same key with a different body is rejected with 422. Rejected requests do not use up the key.
- Every call is logged: status, response, related lead and whether it was a duplicate.

**Automations and background jobs**
- Rules: "new lead (optionally from one source) → email notification / schedule follow-up" and "lead moved to stage X → email notification".
- Notifications are sent by Celery workers through Redis, after the database transaction has committed.
- Job journal: status, attempts, duration and last error. A failing job is retried up to 3 times with exponential backoff. If it still fails, it stays visible as failed and can be retried from the UI. If the broker is down, the job is marked as failed and the lead is still saved.

**Roles**
- **Manager**: works with leads, the pipeline, notes, imports and the webhook log.
- **Admin**: everything a manager can do, plus deleting leads and changing pipeline stages, sources and automation rules.

## Screenshots

| Lead card with history | Pipeline |
|---|---|
| ![Lead card](docs/screenshots/05-lead-card.png) | ![Pipeline](docs/screenshots/04-pipeline.png) |
| **CSV import preview** | **Webhooks: try it and the call log** |
| ![CSV preview](docs/screenshots/06-csv-preview.png) | ![Webhooks](docs/screenshots/07-webhooks.png) |
| **Leads list** | **Automations and job journal** |
| ![Leads](docs/screenshots/03-leads.png) | ![Automations](docs/screenshots/08-automations.png) |

## Tech stack

| Part | Tools |
|---|---|
| Backend | Python, Django 6, Django REST Framework, django-filter |
| Database | PostgreSQL (SQLite for quick local runs) |
| Background jobs | Celery, Redis |
| Frontend | React 19, TypeScript, React Router, Tailwind CSS 4, Vite |
| Tests | pytest, pytest-django (68 tests) |
| Deploy | Docker (one image for web and worker), Gunicorn, WhiteNoise |

## Architecture

```mermaid
flowchart LR
    form[Website form / external service] -- signed webhook --> api
    user[Manager in the browser] -- session + CSRF --> api
    csv[CSV file] -- upload, preview, confirm --> api
    subgraph web [Django web container]
        api[DRF API] --> intake[Lead intake + dedup]
        intake --> rules[Automation rules]
        spa[React app, served by WhiteNoise]
    end
    intake --> db[(PostgreSQL)]
    rules -- task id, after commit --> redis[(Redis)]
    redis --> worker[Celery worker]
    worker -- email --> smtp[SMTP / console]
    worker -- status, attempts, errors --> db
```

All channels go through one function (`leads/services.py: ingest_lead`), so the deduplication rule and the history entries are the same whether a lead was typed in, posted to the API, sent by a form or imported.

## Data model

```mermaid
erDiagram
    USER ||--o{ LEAD : owns
    PIPELINE_STAGE ||--o{ LEAD : "is in"
    LEAD_SOURCE ||--o{ LEAD : "came from"
    LEAD ||--o{ ACTIVITY : "has history"
    USER ||--o{ ACTIVITY : "made by"
    LEAD ||--o{ TASK_LOG : "jobs for"
    AUTOMATION_RULE ||--o{ TASK_LOG : started
    LEAD ||--o{ WEBHOOK_EVENT : "created / matched"
    USER ||--o{ LEAD_IMPORT : uploaded

    LEAD {
        string name
        string email "unique, case-insensitive"
        string phone
        string phone_normalized
        string company
        datetime next_contact_at
    }
    PIPELINE_STAGE {
        string name
        string slug
        int order
        bool is_won
        bool is_lost
    }
    ACTIVITY {
        string type
        text message
        json meta
    }
    AUTOMATION_RULE {
        string trigger
        string action
        string recipients
        int follow_up_days
        bool is_active
    }
    TASK_LOG {
        string kind
        string status
        int attempts
        int max_attempts
        text error
        datetime started_at
        datetime finished_at
    }
    WEBHOOK_EVENT {
        string idempotency_key "unique"
        string body_sha256
        json payload
        string status
        int response_status
        json response_body
    }
    LEAD_IMPORT {
        string file_name
        string status
        json rows
        int created_count
        int skipped_count
    }
```

## Run locally

### With Docker (PostgreSQL + Redis + worker, the same as production)

```bash
docker compose up --build
```

Open http://localhost:8000 and pick a demo role on the login page. Demo data is recreated on every start.

Send a signed lead the way an external form would. Run it twice with the same `--key` to see the idempotent replay, or with the same `--email` to see the duplicate handling:

```bash
python scripts/send_webhook.py --secret local-docker-webhook-secret --email jane@example.com --key form-1
```

### Without Docker (SQLite, background jobs run in-process)

```bash
python -m venv .venv
.venv/Scripts/pip install -r backend/requirements.txt   # Windows; use .venv/bin/pip on macOS/Linux
cd backend
python manage.py migrate
python manage.py seed_demo
DEMO_MODE=true python manage.py runserver               # API on :8000

cd ../frontend
npm install
npm run dev                                             # app on http://localhost:5173 (API is proxied)
```

### Environment variables

All variables are listed with comments in [`backend/.env.example`](backend/.env.example). The main ones:

| Variable | Purpose |
|---|---|
| `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS` | Standard Django settings |
| `DATABASE_URL` | PostgreSQL connection; SQLite when empty |
| `REDIS_URL` | Celery broker; without it jobs run in-process |
| `RUN_WORKER_IN_WEB` | Start a small Celery worker inside the web container, for hosting plans without a worker service |
| `WEBHOOK_SECRET` | Shared secret for webhook signatures; required in production |
| `EMAIL_HOST` (+ port, user, password) | Real SMTP; notification emails are printed to the log when empty |
| `DEMO_MODE` | One-click demo logins and fresh demo data on every start |

## Tests

```bash
cd backend
pytest -q                                   # SQLite
docker compose run --rm web pytest -q       # PostgreSQL
```

68 tests cover the important business logic:
- **Deduplication**: email in any case, the phone fallback, no overwriting, history entries, the database constraint, CSV duplicates (in the file and in the CRM, checked again on confirm).
- **Webhook**: wrong or missing signature, signature made with another secret, a body changed after signing, an old timestamp, invalid payloads, a missing `Idempotency-Key`, replay with the same key, the same key with a different body, a duplicate person with a new key.
- **Background jobs**: retry after a temporary error, the retry limit, manual retry, broker outage, rule filters by source and stage, follow-up scheduling.
- **API**: permissions by role, search, filters, ordering, pagination, history entries on edit, pipeline, dashboard, demo login.

## Demo accounts

Only with `DEMO_MODE=true`, and only fictional data:

| Role | Email | Password |
|---|---|---|
| Manager | `manager@demo.example.com` | `demo-pass-2026` |
| Admin | `admin@demo.example.com` | `demo-pass-2026` |

The login page also has one-click buttons for both roles.

## Known limitations and next steps

- Notifications go by email only. Slack would be one more rule action.
- Pipeline stages and rules are edited in the Django admin (`/django-admin/`); the app only switches rules on and off.
- The pipeline board shows the 50 most recently updated leads per stage. The full list is one click away.
- Possible additions: a short AI summary of each request, automatic priority, Google Sheets sync and automatic follow-up emails.


## Author

Vladyslav Dub

© 2026 Vladyslav Dub. All rights reserved. The code is published for portfolio review; please contact the author before reusing it.
