# Digital Twin

## About

Digital Twin is a modular personal productivity and project-operations assistant starter designed to help manage coursework, schedules, software projects, authorized lab work, civic communications, and routine planning from one local service. It is built for incremental extension: the initial installation runs with local mock adapters, while the core API, task queue, memory store, policy checks, and audit history can be exercised without connecting external accounts.

The system is organized around a FastAPI service and a lightweight browser dashboard. Requests enter through the API, pass through an explicit autonomy policy and safe-mode check, and are then queued or held for approval. Structured profile and project memories are stored in SQLite by default, with SQLAlchemy allowing a PostgreSQL database URL when the deployment needs a shared database. Retrieval currently uses deterministic keyword matching so local behavior is predictable and does not require a hosted embedding service.

Digital Twin includes mock calendar and messaging adapters, a civic campaign state queue, a notification router, repository checks for Python and C projects, and a read-only trading-limit monitor. Network auditing is disabled by default and checks requested targets against `config/allowlist.yaml` before its discovery wrapper can run. The project intentionally contains no trading-order execution path. Gmail and Google Calendar remain mock integrations; Google OAuth is not configured.

Safety is part of the application design. Unknown actions are denied, sensitive operations are represented as approval-required policy actions, external mutations are blocked in safe mode, and accepted or rejected task requests are written to the audit store. Handover mode is exposed as an operational status so a user can see when the assistant is expected to manage queued work while they are away. These controls are a starter foundation and should be reviewed against the deployment environment before enabling new adapters or granting external access.

The repository is intended for developers who want a runnable, inspectable starting point rather than a hosted autonomous service. It provides configuration examples, Docker Compose setup, a VS Code task file, API documentation through FastAPI, and pytest coverage for core policy and mock workflows. The implementation is suitable for local evaluation and further development; production use requires operational hardening, authentication and authorization for the dashboard, durable background workers, external-provider credential management, and expanded integration testing.

### Design goals

- Keep ordinary development and evaluation local by default.
- Make permission tiers and safe-mode behavior visible in code and configuration.
- Keep task, memory, and audit data in a replaceable SQL persistence layer.
- Support project-specific build checks without pushing to or deploying from `main`.
- Require explicit authorized target configuration before network discovery.
- Provide a clear path to add external adapters without embedding secrets in source files.

### Current boundaries

- The dashboard has no authentication and should only be bound to a trusted local interface until authentication is added.
- Calendar, email, and messaging flows are local mocks. No real messages or calendar events are accessed or sent.
- The network module is disabled by default; Hydra execution is intentionally not implemented in the general wrapper.
- Trading support only evaluates supplied exposure and loss values against configured caps.
- Handover mode currently records status and does not run a persistent autonomous worker.
- Semantic memory is not implemented yet; current retrieval ranks text by matching words.

Architecture flow: Dashboard/CLI → FastAPI → Orchestrator → policy/safety gate → task queue and adapters. Memory and audit use the shared SQL database. Tier 3 actions pause in the approval queue.

## Current behavior

- SQLite by default; `DATABASE_URL` may point to PostgreSQL.
- Memory retrieval ranks saved profile/history text by matching query terms.
- Unknown actions fail closed. Safe mode blocks Tier 2 actions; Tier 3 actions are queued for approval.
- Every accepted, denied, or toggled action is audited.
- Handover mode is visible in status and can be toggled through the API.
- Calendar, messaging, and civic channel integrations use local mock adapters. No Google OAuth client or account connection is configured.
- Network auditing remains disabled until explicit authorized targets are added to `config/allowlist.yaml`.
- Trading monitoring accepts sample values and only reports configured limits; it cannot submit orders.

## Run on Linux

```sh
cp .env.example .env
python3.12 -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
uvicorn digital_twin.api.app:app --reload
```

Open `/` for the dashboard and `/docs` for the API. To keep the app fully local, leave `MOCK_ADAPTERS=true` in `.env`.

### Dashboard styles

The dashboard uses Tailwind CSS v4 with the official CLI. Its source styles and theme tokens are in `src/digital_twin/api/static/input.css`; the generated, minified stylesheet is served locally by FastAPI. No runtime CDN request is needed.

```sh
npm install
npm run build:css
# During dashboard styling work:
npm run watch:css
```

Rebuild the CSS after changing dashboard markup, JavaScript-rendered classes, or `input.css`.

## Local access and sandbox checks

Set a unique `DASHBOARD_TOKEN` in the untracked `.env` file before starting the service. The dashboard keeps this token only in the browser session and sends it as a bearer token. API requests fail closed when the token is missing or incorrect. Docker Compose binds the dashboard to `127.0.0.1` on the host.

Python syntax checks run in the `digital-twin:local` container with networking disabled, a read-only repository mount, dropped Linux capabilities, resource limits, and a temporary writable `/tmp`. Run the pytest suite on the host with `python -m pytest -q`.

```sh
docker compose build
```

The runner accepts only the built-in Python syntax check profile; it does not accept arbitrary command strings. C sandbox checks remain disabled until a compiler image can be built reliably. The Docker daemon remains a trusted host component, so do not expose it to untrusted users.
