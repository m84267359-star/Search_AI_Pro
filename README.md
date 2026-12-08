# Agentic Nexus

An advanced Flask learning/portfolio application with accounts, private chat history, live web search via OpenAI Responses API, streaming, citations, PDF/TXT/MD upload, browser speech input, PDF export, per-user settings, rate limiting, admin statistics and estimated token costs.

## Windows PowerShell setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
python app.py
```

Open http://127.0.0.1:5000 and register. Configure `OPENAI_API_KEY`, `FLASK_SECRET_KEY` and `ADMIN_EMAIL` in `.env` **before** registering the admin account. Generate a secret with `python -c "import secrets; print(secrets.token_hex(32))"`. API usage requires a separately billed OpenAI API account. For live web search, your API account/model must support the `web_search_preview` tool. Uncheck Live web search to send an ordinary AI chat request.

## Features

- Register/login/logout; password hashing; cookie sessions; CSRF protection; user-scoped chat/document data.
- Live web search and source citation links, streamed text, conversation memory, model choices, custom instructions.
- Search, rename, delete chat history; PDF conversation export.
- PDF/TXT/MD file upload and question answering using extracted text; document management.
- Browser speech recognition where supported (typically Chromium-based browsers); microphone permission required.
- Dark/light theme, token usage and estimated token cost, admin counts.
- Per-IP in-memory rate limiting, basic file validation, upload size limits, server-side API key.
- Job Agent: encrypted resume/profile storage, user-reviewed PDF/DOCX/TXT extraction, structured preferences, explainable matching, saved jobs, application drafts and an assisted application tracker.

## Job Agent

The Job Agent is available from the workspace sidebar. Resume fields are heuristically extracted and must be reviewed; profile text is treated as data, not instructions. User-provided LinkedIn profile text is optional. A LinkedIn URL is stored but is never fetched or scraped. Job search uses the Adzuna API only when `ADZUNA_APP_ID` and `ADZUNA_APP_KEY` are configured. Adzuna supports a subset of countries; the country selector accepts all ISO regions, while searches outside the provider's supported-country list are rejected rather than fabricated. City suggestions are provider-backed when available, and custom locations remain supported.

Set a stable `JOB_DATA_ENCRYPTION_KEY` (recommended, at least 32 characters) or the already-required stable `FLASK_SECRET_KEY` to encrypt resume contents, extracted personal data, and application drafts. Do not rely on the app's development-time random Flask secret for persistent encrypted data. The job schema is additive and is initialized by the application; it can also be installed explicitly with `python -m scripts.migrations.migrate_job_agent_schema`.

No LinkedIn authorization or employer application-submission integration is included. Applications are encrypted drafts; after review and explicit confirmation, the app opens the original employer page. The tracker changes external status only when the user reports it, and duplicate applications for the same discovered job are blocked. Job match scores use resume skills, stated experience, detected professional domain, qualifications, and location—not protected personal characteristics.

## Important limits and production checklist

This is an **advanced educational starter**, not a production-audited service. Use HTTPS and `COOKIE_SECURE=true` for deployment; a production WSGI server and reverse proxy; a persistent Redis rate-limit store; stronger account security (email verification, password reset, MFA); logging/monitoring; database migrations and backups; malware scanning and isolated document processing; security reviews and tests; background jobs for large documents; token/context limits and billing budgets; prompt-injection defenses. The app sends selected uploaded text to OpenAI when queried. Browser speech recognition may use the browser vendor's speech service. Text extraction does not OCR scanned PDFs. PDF exports use basic fonts and may not render every Unicode character.

**Cost estimate:** the provided per-token prices are examples in `.env`, not a live price feed. They exclude web search tool fees and other charges. Actual OpenAI billing is authoritative.

**Streaming:** if the network disconnects mid-response, the user's message may remain saved without a complete AI answer. Retry by sending another message.

**Admin:** `ADMIN_EMAIL` grants admin status when that address registers. For public deployment, do not rely on email alone for admin provisioning: manually provision and verify admin accounts.

**Local-only:** Flask's built-in development server is not for production.

## Test

```powershell
python -m pytest -q
```

## Organized source layout

Runtime entry point remains `python app.py`. Database modules are in `database/`, AI routing in `core/`, and shared services in `services/`. Historical patch scripts are under `scripts/legacy/` and must not be rerun. Run maintained migration and diagnostic scripts from the project root using `python -m scripts.migrations.prepare_postgres_schema --self-test` or `python -m scripts.diagnostics.test_telegram_delivery --self-test`. Other diagnostics can contact live services or databases; inspect them before running.

## Live progress SSE

Progress delivery uses a thread condition, 15-second idle heartbeats, sequential event IDs, and Last-Event-ID replay. Login and user/request isolation are retained. Each request retains the latest 256 events for a 15-minute idle lifetime; the in-memory store is limited to 500 requests. This works in a single process only; use a shared event store before deploying multiple workers. Faster event delivery does not shorten external AI or API calls. Run `python -m pytest tests/test_live_progress.py -q` to test without external services.
