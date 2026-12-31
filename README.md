# Digital Twin

## About

Digital Twin is a modular, local-first personal-assistant platform for coordinating coursework, schedules, software projects, authorized lab work, civic communications, and routine planning. Its architecture separates the HTTP API, orchestration layer, policy engine, task queue, adapter interfaces, persistence services, and audit subsystem so capabilities can be extended without coupling external providers to core business logic. The default deployment uses mock adapters, allowing the control plane and workflow lifecycle to be exercised without granting access to third-party accounts.

The application exposes a FastAPI service and browser-based administrative dashboard. API requests are authenticated with a bearer token, evaluated against an explicit autonomy policy and safe-mode state, then dispatched to a task queue or approval workflow according to their permission tier. Structured profile and project memories, task state, and audit events are persisted through SQLAlchemy, with SQLite as the local default and PostgreSQL available through `DATABASE_URL`. Memory retrieval currently uses deterministic keyword ranking; an optional local embedding retriever can provide semantic search without sending memory content to a hosted inference provider.

The platform includes mock calendar and messaging adapters, a civic-campaign state machine, a notification router, repository validation for Python and C projects, and a read-only trading-risk monitor. Network auditing is disabled by default; when explicitly enabled, requested targets are checked against `config/allowlist.yaml` before the discovery wrapper can execute. There is no trading-order execution capability. Gmail and Google Calendar are represented by mock integrations, and no Google OAuth client or account connection is configured.

Security and governance controls are enforced in the request path. The policy engine denies unregistered actions, classifies privileged operations into approval-required tiers, and blocks external mutations while safe mode is enabled. Task decisions and control-plane changes are recorded in the audit store. Handover mode is currently an operational state flag; it does not launch a persistent autonomous worker. These controls provide an inspectable baseline and must be threat-modeled against the target deployment before additional adapters or credentials are introduced.

The repository is intended for engineering teams evaluating a runnable, inspectable foundation rather than a hosted autonomous service. It includes typed configuration examples, Docker Compose orchestration, VS Code tasks, generated OpenAPI documentation, and pytest coverage for policy enforcement and mock workflows. The current implementation is designed for local development and iterative extension. A production deployment would require a broader authorization model, durable distributed workers, managed secret provisioning and rotation, operational telemetry, deployment-specific threat modeling, and expanded integration and resilience testing.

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
