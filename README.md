# CV TrapCheck

CV TrapCheck is a Python-first PDF inspection tool for AI-assisted recruitment. It combines the existing rule-based document and prompt-injection pipeline with optional Gemini analysis, an authenticated FastAPI/Jinja interface, and private scan history. Risk labels are review signals, not proof of intent or automated hiring decisions.

## Run locally

Python 3.11 or newer is recommended. On Ubuntu:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

On Windows activate with `.venv\Scripts\Activate.ps1`. Open <http://127.0.0.1:8000>. The first start creates `cvtrapcheck.db`. Set `SESSION_SECRET` in `.env` to keep sessions across restarts. The existing API remains available at `/api/health` and `/api/analyze`; it is a legacy unauthenticated endpoint and does not create user history. Restrict or disable it at your gateway if you deploy the application privately.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `SESSION_SECRET` | random per process | Long random secret for signed session cookies. Required and at least 32 characters in production. Generate with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. |
| `APP_ENV` | development | Set to `production` to enforce the session-secret and secure-cookie requirements. |
| `COOKIE_SECURE` | `false` | Set to `true` behind HTTPS. Required in production. |
| `DATABASE_URL` | `sqlite:///./cvtrapcheck.db` | SQLAlchemy database URL. SQLite is appropriate for local/single-host use; use a persistent PostgreSQL service and an appropriate SQLAlchemy driver for multi-instance production. |
| `GEMINI_API_KEY` | unset | Enables Gemini secondary review and scoring; without it, rules are used. |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini model. |
| `MAX_FILE_MB` / `MAX_PAGES` | `5` / `10` | Upload and PDF page limits. |
| `OCR_ENGINE` | `tesseract` | Set to `off` to disable OCR. Tesseract and its language data must be installed separately. |
| `OCR_SCOPE`, `OCR_LANGUAGES`, `OCR_DPI`, `OCR_TIMEOUT_SECONDS` | `images`, `eng+fra+ara`, `200`, `60` | OCR settings. |
| `EVALUATION_REPETITIONS`, `GEMINI_TIMEOUT_SECONDS`, `GEMINI_MAX_RETRIES` | `3`, `45`, `2` | AI evaluation and request limits. |
| `MAX_FILES` | `10` | Existing batch API limit (the legacy endpoint caps it at five). |

Keep `.env`, databases and backups out of version control. Reports contain extracted personal data and evidence; protect database files, backups, and access accordingly. Passwords are Argon2 hashes. Session cookies are signed, HttpOnly and SameSite=Lax, expire after eight hours of inactivity, and must be Secure in production. Changing a password or signing out invalidates existing sessions for that account.

## Deployment and limitations

Run `uvicorn app.main:app --host 0.0.0.0 --port 8000` behind an HTTPS reverse proxy. Set `APP_ENV=production`, `COOKIE_SECURE=true`, a strong stable `SESSION_SECRET`, and `DATABASE_URL`. For PostgreSQL install a compatible driver (for example `psycopg[binary]`) and use a `postgresql+psycopg://` URL. Provision backups, access controls, schema migrations, monitoring, and a reverse-proxy request-body limit. SQLite must live on a persistent volume and is not suitable for multiple serverless instances.

The existing `vercel.json` deploys the **legacy static frontend and API only**, not the new authenticated application. Vercel's ephemeral filesystem cannot persist SQLite; deploying the new platform there requires a durable external database, routing the complete ASGI application and static assets to Vercel, shared rate limiting, and validation against function size, request-body and execution limits. No production-ready Vercel deployment is claimed here.

Login/signup throttling is per-process and IP-based (10 attempts per 15 minutes); use a shared gateway or distributed limiter for multiple workers/instances. The app has no email verification, password reset, user self-deletion, or account recovery workflow. The upload UI shows an honest in-progress state, not stage-level progress: the existing synchronous engine does not expose progress events. It stores reports, not uploaded PDF files. Legacy `/api/analyze` is deliberately retained for compatibility and remains unauthenticated. It is not covered by account history or access controls. Apply network/authentication restrictions before production use.

When Gemini is enabled, extracted CV content is sent to Google; obtain appropriate consent and review the provider's data handling terms. OCR may be unavailable; report warnings identify uninspected image-only pages. PDF parsing processes untrusted input; use isolation and resource limits appropriate to your threat model. Detection can miss attacks or flag benign content.

## Tests

```bash
pip install pytest httpx
python -m compileall -q app api modules models utils
python -m pytest -q
```

The integration tests use a temporary database and exercise CSRF, account registration/login/logout, a real PDF scan and cross-user report isolation. Gemini is disabled in those tests; live Gemini operation requires credentials and network access.

## Existing engine

`modules/` contains PDF validation, extraction, OCR, structural inspection, injection detection, sanitization, ranking and scoring. `models/` contains the shared Pydantic models. The authenticated application is in `app/`; `api/index.py` retains the original API. PyMuPDF is available under AGPL-3.0 or a commercial license; review its licensing before distributing a closed-source product.
