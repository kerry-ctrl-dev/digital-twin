# Digital Twin — Code Wiki

> A modular, local-first personal-assistant control plane for coordinating coursework, schedules,
> software projects, authorized lab work, civic communications, and routine planning.

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [High-Level Architecture](#2-high-level-architecture)
3. [Request Lifecycle](#3-request-lifecycle)
4. [Module & Package Responsibilities](#4-module--package-responsibilities)
5. [Key Classes & Functions Reference](#5-key-classes--functions-reference)
6. [Data Model](#6-data-model)
7. [Configuration Files](#7-configuration-files)
8. [Dependency Relationships](#8-dependency-relationships)
9. [Running the Project](#9-running-the-project)
10. [Testing](#10-testing)
11. [Design Invariants & Safety Boundaries](#11-design-invariants--safety-boundaries)
12. [Extension Points](#12-extension-points)

---

## 1. Project Overview

**Digital Twin** is a runnable, inspectable foundation for a personal AI assistant ("agent") that
coordinates a person's projects, calendar, communications, and routine tasks under an explicit
**autonomy policy**.

The system is deliberately **local-first**:

- All third-party integrations (calendar, email, messaging) default to **local mocks** — no real
  external accounts are accessed or mutated.
- Persistence defaults to **SQLite**; PostgreSQL can be enabled via `DATABASE_URL`.
- Semantic memory uses an **optional local Ollama embedding** service, with a deterministic
  keyword-ranking fallback. Memory content is never sent to a hosted inference provider.
- Network auditing tooling is **disabled by default** and gated behind an explicit allowlist.

The repository exposes a **FastAPI HTTP API**, a **browser administration dashboard**, an
**orchestrator** for task dispatch, a **policy engine**, a **safety-state gate**, a **SQLAlchemy
persistence layer**, and an **audit subsystem**.

### Tech Stack

| Layer | Technology |
| --- | --- |
| Language | Python ≥ 3.12 |
| Web framework | FastAPI + Uvicorn |
| Validation | Pydantic / pydantic-settings |
| Persistence | SQLAlchemy 2.x (SQLite default, PostgreSQL optional) |
| Configuration | YAML (`config/`) + environment variables (`.env`) |
| Frontend | Static HTML + vanilla JS + Tailwind CSS v4 CLI |
| Testing | pytest + httpx (FastAPI TestClient) |
| Packaging | setuptools / pip (`pyproject.toml`) |
| Container | Docker / Docker Compose |

---

## 2. High-Level Architecture

```
                    ┌────────────────────────────────────────────┐
                    │        Browser Dashboard (static)          │
                    │  index.html + dashboard.js + dashboard.css  │
                    └───────────────────────┬────────────────────┘
                                            │  Bearer token (Authorization header)
                                            ▼
                    ┌────────────────────────────────────────────┐
                    │      FastAPI app  (api/app.py)             │
                    │  • auth middleware (/api/* protected)       │
                    │  • request models (Pydantic)                │
                    │  • route handlers                          │
                    └───────┬─────────────────────┬──────────────┘
                            │                     │
              ┌─────────────▼──────┐   ┌──────────▼───────────────┐
              │   Orchestrator      │   │  Direct feature routes    │
              │  (core/orchestrator)│   │  memory / calendar / ... │
              └──┬─────────┬────────┘   └──────────────────────────┘
                 │         │
        ┌────────▼──┐  ┌───▼─────────┐
        │  Policy    │  │  SafetyState│
        │ (tiers)    │  │ (safe_mode) │
        └────────────┘  └─────────────┘
                 │
        ┌────────▼──────────┐        ┌───────────────────────────┐
        │  Task queue (DB)  │        │  Audit logger (DB)        │
        │  Task / Approval  │        │  AuditEvent               │
        └───────────────────┘        └───────────────────────────┘
                 │
        ┌────────▼───────────────────────────────────────────────┐
        │  Adapters & Domain Modules                             │
        │  • calendar (Mock)   • trading_monitor (read-only)     │
        │  • repo_runner       • network_audit (disabled)        │
        │  • campaigns         • notifications                   │
        └────────────────────────────────────────────────────────┘
                 │
        ┌────────▼───────────┐
        │  Memory (SQL store)│
        │  MemoryItem        │
        └────────────────────┘
```

**Core principle:** external providers are **never** coupled directly to business logic. They sit
behind adapter interfaces, and the control plane (policy + safety + approval) is evaluated *before*
any dispatch occurs.

---

## 3. Request Lifecycle

Every state-changing request to `/api/*` passes through a fixed pipeline:

1. **Authentication middleware** — `protect_api` in [app.py](file:///workspace/src/digital_twin/api/app.py#L47-L56).
   Compares the `Authorization` header against `DASHBOARD_TOKEN` using `secrets.compare_digest`
   (timing-safe). Fails closed with **401** if missing/incorrect, or **503** if no token is configured.
2. **Route handler** — parses a Pydantic input model and delegates to the appropriate subsystem.
3. **Policy gate** — `AutonomyPolicy.check()` classifies the action into a tier, or denies unknown
   actions (*fail closed*).
4. **Safety gate** — if `safe_mode` is on, Tier ≥ 2 actions are denied; Tier 3 actions are queued
   for approval instead of executing.
5. **Dispatch / persistence** — the task is written to the queue; approvals are recorded.
6. **Audit** — every accepted, denied, or toggled action is appended to the audit store.

---

## 4. Module & Package Responsibilities

### `src/digital_twin/core/` — Control plane

| File | Responsibility |
| --- | --- |
| [orchestrator.py](file:///workspace/src/digital_twin/core/orchestrator.py) | Task admission. Applies policy + safety, persists tasks, opens approvals for Tier 3, records the decision, and handles the approval decision flow. |
| [policy.py](file:///workspace/src/digital_twin/core/policy.py) | Loads `autonomy_policy.yaml`, maps action names to permission tiers, and enforces safe-mode blocking. |
| [safety.py](file:///workspace/src/digital_twin/core/safety.py) | Thread-safe holder for runtime state: `safe_mode` and `handover` flags. |
| [audit.py](file:///workspace/src/digital_twin/core/audit.py) | Appends and reads immutable audit events for every meaningful action. |

### `src/digital_twin/api/` — HTTP surface

| File | Responsibility |
| --- | --- |
| [app.py](file:///workspace/src/digital_twin/api/app.py) | FastAPI application: composition root (wires all subsystems), auth middleware, request models, and all REST routes. |
| [static/index.html](file:///workspace/src/digital_twin/api/static/index.html) | Dashboard markup; loads the local CSS and JS. |
| [static/dashboard.js](file:///workspace/src/digital_twin/api/static/dashboard.js) | Client logic: token session handling, API calls, rendering of all panels. |
| [static/input.css](file:///workspace/src/digital_twin/api/static/input.css) | Tailwind v4 source + theme tokens (compiled to `dashboard.css`). |
| [static/dashboard.css](file:///workspace/src/digital_twin/api/static/dashboard.css) | Generated, minified stylesheet served locally (no CDN). |

### `src/digital_twin/memory/` — Persistence & retrieval

| File | Responsibility |
| --- | --- |
| [models.py](file:///workspace/src/digital_twin/memory/models.py) | SQLAlchemy declarative models (`MemoryItem`, `Task`, `Approval`, `AuditEvent`) and the `make_session_factory` engine/session factory. |
| [store.py](file:///workspace/src/digital_twin/memory/store.py) | `MemoryStore` CRUD plus deterministic keyword retrieval. |
| [semantic.py](file:///workspace/src/digital_twin/memory/semantic.py) | Optional semantic retriever backed by a **local** Ollama embedding endpoint, with lexical fallback. |

### `src/digital_twin/adapters/` — Integration adapters

| File | Responsibility |
| --- | --- |
| [calendar.py](file:///workspace/src/digital_twin/adapters/calendar.py) | `MockCalendar` and `MockMessaging` in-memory adapters (no external accounts). |
| [trading_monitor.py](file:///workspace/src/digital_twin/adapters/trading_monitor.py) | Read-only exposure/loss limit monitor. No order capability, no credentials. |
| [repo_runner.py](file:///workspace/src/digital_twin/adapters/repo_runner.py) | Sandboxed repository validation via Docker (Python syntax profile only). |
| [network_audit.py](file:///workspace/src/digital_twin/adapters/network_audit.py) | Allowlist-gated network discovery wrapper; disabled by default. |

### `src/digital_twin/modules/` — Domain modules

| File | Responsibility |
| --- | --- |
| [campaigns.py](file:///workspace/src/digital_twin/modules/campaigns.py) | `CampaignQueue` state machine for civic/public content: `idea → draft → approved → scheduled → published`. |
| [notifications.py](file:///workspace/src/digital_twin/modules/notifications.py) | `NotificationRouter` — priority-based routing with quiet-hours handling. |

### `tests/` — Test suite

| File | Responsibility |
| --- | --- |
| [test_core.py](file:///workspace/tests/test_core.py) | Covers policy enforcement, approval flow, memory retrieval, network fail-closed, campaign state machine, mock adapters, repo-runner rejection, API auth, and semantic fallback. |

---

## 5. Key Classes & Functions Reference

### Core

#### `Orchestrator` — [core/orchestrator.py](file:///workspace/src/digital_twin/core/orchestrator.py)

```python
Orchestrator(sessions, policy, audit, safety)
```

- **`submit(action, payload=None) -> dict`** — Classifies the action via policy; on `PolicyDenied`
  records a `denied` audit event and re-raises. Otherwise persists a `Task`. Tier 3 → status
  `pending_approval` and inserts an `Approval`; Tier 1/2 → status `queued`. Returns
  `{id, action, tier, status}`.
- **`list_tasks() -> list[dict]`** — Most recent tasks first, with decoded JSON payload.
- **`decide(task_id, approve, actor)`** — Only valid for tasks in `pending_approval`; transitions
  the `Approval` (`approved`/`rejected`) and updates the task status, then audits with the actor.

#### `AutonomyPolicy` — [core/policy.py](file:///workspace/src/digital_twin/core/policy.py)

- **`tier_for(action) -> int | None`** — Returns the tier (1/2/3) or `None` for unregistered actions.
- **`check(action, safe_mode=False) -> int`** — Raises `PolicyDenied` when the action is unknown,
  or when `safe_mode` is on and the tier is ≥ 2. Otherwise returns the tier.
- **`PolicyDenied`** — `PermissionError` subclass used for fail-closed denials.

#### `SafetyState` — [core/safety.py](file:///workspace/src/digital_twin/core/safety.py)

- **`snapshot()`** — Returns `{safe_mode, handover_mode}` under an `RLock`.
- **`set_safe_mode(enabled)` / `set_handover(enabled)`** — Thread-safe runtime toggles.

#### `AuditLogger` — [core/audit.py](file:///workspace/src/digital_twin/core/audit.py)

- **`record(action, outcome, detail="") -> int`** — Inserts an `AuditEvent`, returns its id.
- **`list(limit=100)`** — Most recent events first, ISO-8601 timestamps.

### API

#### `app.py` composition root & routes — [api/app.py](file:///workspace/src/digital_twin/api/app.py)

At import time the module builds the shared session factory and singletons:

```python
sessions = make_session_factory(os.getenv("DATABASE_URL", "sqlite:///./data/digital_twin.db"))
audit    = AuditLogger(sessions)
safety   = SafetyState(SAFE_MODE, HANDOVER_MODE)
policy   = AutonomyPolicy(os.getenv("POLICY_PATH", "config/autonomy_policy.yaml"))
agent    = Orchestrator(sessions, policy, audit, safety)
memory   = MemoryStore(sessions)
semantic_memory = configured_retriever(memory)
```

Adapters/modules are instantiated as module-level singletons:
`MockCalendar`, `MockMessaging`, `CampaignQueue`, `NotificationRouter`, `TradingLimitMonitor`.

**Key routes**

| Method & Path | Handler | Purpose |
| --- | --- | --- |
| `GET /api/status` | `status` | Runtime snapshot: state, safe/handover mode, adapter & memory mode. |
| `POST /api/tasks` | `create_task` | Submit an action → orchestrator; 403 on policy denial. |
| `GET /api/tasks` | `tasks` | List task queue. |
| `POST /api/tasks/{id}/decision` | `decide` | Approve/reject a pending Tier 3 task. |
| `GET /api/approvals` | `approvals` | Tasks in `pending_approval`. |
| `GET /api/approvals/{id}` | `approval_detail` | Single pending approval, 404 otherwise. |
| `GET /api/logs` | `logs` | Audit trail. |
| `POST /api/safe-mode` | `safe_mode` | Toggle safe mode (audited). |
| `POST /api/handover` | `handover` | Toggle handover mode (audited). |
| `POST/GET/PUT/DELETE /api/memory[...]` | memory handlers | CRUD for memory items (audited). |
| `GET /api/memory/search` | `search_memory` | Semantic/keyword retrieval. |
| `GET/POST /api/calendar/events` | calendar handlers | Mock calendar events (ISO timestamps). |
| `GET /api/messages`, `POST /api/messages/mock-inbound`, `/drafts`, `/classification` | messaging handlers | Mock inbox/draft/classification. |
| `GET/POST /api/campaigns`, `POST /api/campaigns/{id}/transition` | campaign handlers | Civic campaign state machine. |
| `GET/POST /api/trading[...]` | trading handlers | Read-only limit snapshot. |
| `GET /api/notifications` | `notification_events` | Routed notification events. |
| `GET/PUT /api/projects` | project handlers | Configure/validate local repo paths. |
| `GET /api/builds/{language}`, `GET /api/projects/{name}/build` | build handlers | Sandboxed repo validation. |
| `GET /` | `dashboard` | Serves the dashboard HTML. |

### Memory

#### `MemoryStore` — [memory/store.py](file:///workspace/src/digital_twin/memory/store.py)

- **`add(category, content)`** — Validates non-empty fields, persists, returns id.
- **`all_items(limit=200)`** — Newest first.
- **`update(item_id, category, content)`** — Raises `KeyError` if missing, `ValueError` if empty.
- **`delete(item_id) -> bool`** — `False` if not found.
- **`retrieve(query, limit=8)`** — Deterministic keyword ranking: splits the query into terms
  (length > 2), scores each item by term matches, sorts by `(-score, id)`.

#### `SemanticRetriever` & `LocalOllamaEmbeddings` — [memory/semantic.py](file:///workspace/src/digital_twin/memory/semantic.py)

- **`SemanticRetriever.search(query, limit=8) -> dict`** — With no embedder, returns
  `{"method": "lexical_fallback", ...}`. Otherwise embeds the query plus all stored items, ranks by
  cosine similarity, and returns `{"method": "local_embeddings", "items": [...]}`. **Any exception
  falls back to lexical retrieval** (graceful degradation).
- **`LocalOllamaEmbeddings.embed(texts)`** — POSTs to the local Ollama `/api/embed` endpoint and
  validates the response shape.
- **`configured_retriever(store)`** — Reads `OLLAMA_BASE_URL` / `OLLAMA_EMBEDDING_MODEL`. Refuses
  any base URL that is not HTTP on `127.0.0.1`, `localhost`, or `host.docker.internal`.

### Adapters

- **`MockCalendar`** — `list_events()`, `create_event(title, start, end, fixed)`; validates ISO
  timestamps via `datetime.fromisoformat`.
- **`MockMessaging`** — `receive()`, `draft()`, `classify(message_id)`; urgency is `urgent` when the
  text contains `urgent`/`today`/`deadline`.
- **`TradingLimitMonitor`** — `snapshot(exposure, daily_loss, api_status="mock")`; `circuit_breaker`
  triggers when exposure or loss reaches its limit. Read-only by design.
- **`run_checks(repo, language, image="digital-twin:local")`** — Only `python` is accepted (runs
  `python -m compileall`). The Docker invocation enforces `--network none`, `--read-only`,
  `--cap-drop ALL`, `no-new-privileges`, pids/memory/cpu limits, non-root user, and a `noexec`
  `/tmp` tmpfs. Any other language raises `ValueError`.
- **`NetworkAuditGuard`** — `authorize(target)` fails closed unless `network_auditing.enabled` is
  true **and** the target matches the allowlist (IP-in-network or case-insensitive hostname).
  `hydra_strength_check` intentionally raises `NotImplementedError`.

### Modules

- **`CampaignQueue`** — `create(channel, content)`, `transition(item_id, status)`; enforces the
  adjacency map `idea→draft→approved→scheduled→published`.
- **`NotificationRouter`** — `route(message, priority, now=None)`; validates priority
  (`urgent`/`standard`/`silent`), maps to channels `immediate`/`digest`/`dashboard`, and downgrades
  `standard` to `quiet_digest` during quiet hours (default 22:00–07:00).

---

## 6. Data Model

Defined in [memory/models.py](file:///workspace/src/digital_twin/memory/models.py) using SQLAlchemy 2.x
typed mappings.

| Table | Columns | Purpose |
| --- | --- | --- |
| `memory_items` | `id`, `category` (indexed), `content`, `created_at` | Retained profile/history context. |
| `tasks` | `id`, `action` (indexed), `payload`, `status` (indexed), `tier`, `created_at` | Task queue. |
| `approvals` | `id`, `task_id` (indexed), `state`, `decided_by`, `decided_at` | Tier 3 approval records. |
| `audit_events` | `id`, `action` (indexed), `outcome`, `detail`, `created_at` | Immutable action log. |

`make_session_factory(url)` creates the engine, calls `Base.metadata.create_all(engine)` (schema is
auto-created), and returns a `sessionmaker` with `expire_on_commit=False`.

---

## 7. Configuration Files

### Environment (`.env`) — [.env.example](file:///workspace/.env.example)

| Variable | Default | Meaning |
| --- | --- | --- |
| `APP_ENV` | `development` | Runtime environment label. |
| `APP_HOST` / `APP_PORT` | `127.0.0.1` / `8000` | Bind address. |
| `APP_TIMEZONE` | `Africa/Nairobi` | Display timezone. |
| `DATABASE_URL` | `sqlite:///./data/digital_twin.db` | SQLAlchemy URL (PostgreSQL supported). |
| `SAFE_MODE` | `true` | Blocks Tier ≥ 2 mutations. |
| `HANDOVER_MODE` | `false` | Face-time/away state flag. |
| `MOCK_ADAPTERS` | `true` | Force local mock adapters. |
| `DASHBOARD_TOKEN` | *(required)* | Bearer token for `/api/*`. |
| `OLLAMA_BASE_URL` | *(blank)* | Local embedding endpoint; blank ⇒ keyword mode. |
| `OLLAMA_EMBEDDING_MODEL` | `nomic-embed-text` | Embedding model name. |
| `POLICY_PATH` | `config/autonomy_policy.yaml` | Policy file location. |
| `TRADING_EXPOSURE_LIMIT` / `TRADING_DAILY_LOSS_LIMIT` | `1000` / `100` | Read-only monitor caps. |
| `FASTMESS_PATH` / `RESQKENYA_PATH` | *(blank)* | Configured repo paths for build checks. |

### YAML config (`config/`)

- **[autonomy_policy.yaml](file:///workspace/config/autonomy_policy.yaml)** — Permission tiers:
  - **Tier 1** (safe/local): `read_files`, `summarize`, `draft_content`, `run_local_tests`,
    `run_linters`, `update_internal_tasks`, `schedule_flexible_block`, `audit_allowlisted_lab`,
    `write_dashboard_log`.
  - **Tier 2** (external but reversible): `push_agent_branch`, `deploy_staging`,
    `send_preapproved_acknowledgement`, `shift_flexible_calendar_slot`, `generate_audit_report`.
  - **Tier 3** (sensitive/irreversible): `push_main`, `merge_main`, `deploy_production`,
    `send_sensitive_external_message`, `publish_public_campaign`, `audit_non_allowlisted_target`,
    `execute_financial_order`, `modify_financial_order`, `delete_file`, `delete_database`,
    `spend_money`.
  - **defaults**: `unknown_action: deny`, `safe_mode: deny_external_mutations`,
    `audit_every_action: true`.
- **[allowlist.yaml](file:///workspace/config/allowlist.yaml)** — `network_auditing.enabled: false`,
  empty `authorized_targets`; permitted tools `nmap`, `hydra`.
- **[settings.yaml](file:///workspace/config/settings.yaml)** — Declarative reference for app name,
  storage, memory backend, and adapter modes.

---

## 8. Dependency Relationships

**Internal import graph (high level):**

```
api/app.py
 ├── memory.models.make_session_factory   (→ creates DB schema)
 ├── memory.store.MemoryStore
 ├── memory.semantic.configured_retriever
 ├── core.audit.AuditLogger
 ├── core.policy.AutonomyPolicy / PolicyDenied
 ├── core.safety.SafetyState
 ├── core.orchestrator.Orchestrator
 │     ├── core.policy.PolicyDenied
 │     └── memory.models.Task, Approval
 ├── adapters.calendar.MockCalendar, MockMessaging
 ├── adapters.trading_monitor.TradingLimitMonitor
 ├── adapters.repo_runner.run_checks          (lazy import in handlers)
 ├── modules.campaigns.CampaignQueue
 └── modules.notifications.NotificationRouter
```

**Dependency rules:**

- `core` depends only on `memory.models` (for ORM entities) — **not** on `api` or `adapters`.
- `api` is the composition root; it is the only layer that wires everything together.
- `adapters` and `modules` are dependency-light and independently testable.
- `memory.semantic` depends on `math`/`urllib` only — no heavy SDK.

**External dependencies** ([pyproject.toml](file:///workspace/pyproject.toml)):
`fastapi`, `uvicorn[standard]`, `pydantic-settings`, `PyYAML`, `SQLAlchemy`.
Dev extras: `pytest`, `httpx`. Frontend dev: `tailwindcss` + `@tailwindcss/cli`.

---

## 9. Running the Project

### Local (Linux/macOS)

```sh
cp .env.example .env
# Edit .env and set a unique, long DASHBOARD_TOKEN
python3.12 -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
uvicorn digital_twin.api.app:app --reload
```

- Dashboard: http://127.0.0.1:8000/
- API docs (OpenAPI): http://127.0.0.1:8000/docs
- Keep `MOCK_ADAPTERS=true` in `.env` to stay fully local.

### Dashboard styling (Tailwind v4)

The dashboard ships a **pre-built**, minified `dashboard.css`. Only rebuild when you change markup,
JS-rendered classes, or `input.css`:

```sh
npm install
npm run build:css     # one-shot, minified
npm run watch:css     # during styling work
```

### Docker Compose

```sh
docker compose build
docker compose up
```

Compose binds to `127.0.0.1:8000`, forces `SAFE_MODE=true` and `MOCK_ADAPTERS=true`, and mounts
`./data`, read-only `./config`, and read-only `./src`.

### VS Code tasks — [.vscode/tasks.json](file:///workspace/.vscode/tasks.json)

- **Digital Twin: run API** — `uvicorn digital_twin.api.app:app --reload`
- **Digital Twin: pytest** — `python -m pytest`

### Staging deploy guard — [scripts/staging_deploy.sh](file:///workspace/scripts/staging_deploy.sh)

Runs `git diff --check`, refuses to deploy outside an `agent/*` branch, runs pytest, and then
prompts the operator to wire in a real deploy command.

---

## 10. Testing

Run the suite on the host:

```sh
python -m pytest -q
```

Coverage highlights ([tests/test_core.py](file:///workspace/tests/test_core.py)):

- Unknown actions are denied **and** audited.
- Tier 3 actions require approval (`pending_approval`).
- Memory add/retrieve/update/delete round-trips.
- Network audit fails closed by default.
- Campaign transitions reject invalid jumps; notifications route urgent immediately.
- Mock calendar + message classification behave as specified.
- `run_checks` rejects non-`python` profiles.
- The API requires the dashboard token (401 without, 200 with).
- Semantic retrieval uses the embedder when present and falls back on failure.

---

## 11. Design Invariants & Safety Boundaries

1. **Fail closed.** Unknown actions are denied; missing token returns 503; wrong token returns 401.
2. **Safe mode blocks mutations.** With `SAFE_MODE=true`, any Tier ≥ 2 action is denied.
3. **Tier 3 pauses for humans.** Sensitive actions become `pending_approval` and never auto-execute.
4. **Everything is audited.** Accepted, denied, and toggled actions all produce `AuditEvent` rows.
5. **No outbound secrets by default.** Calendar/email/messaging are local mocks; network auditing is
   disabled until targets are explicitly allowlisted.
6. **No financial execution.** The trading monitor is read-only and holds no credentials.
7. **Memory is local.** Semantic search only talks to a local HTTP Ollama endpoint; otherwise it
   ranks by keywords.

> **Operational caveats (from the README):** the dashboard itself has no authentication — bind it to
> a trusted interface only. Handover mode is a *state flag*, not a persistent autonomous worker.
> C sandbox checks are disabled until a compiler image is provided. The Docker daemon is a trusted
> host component.

---

## 12. Extension Points

| To add… | Do this |
| --- | --- |
| A new user action | Add its name to a tier in `config/autonomy_policy.yaml`; submit it via `POST /api/tasks`. |
| A real integration (calendar/email) | Implement an adapter beside `adapters/calendar.py` and wire it in `api/app.py`, keeping secrets in env vars. |
| A new memory backend | Swap `make_session_factory`'s URL, or replace `MemoryStore` while keeping its method contract. |
| A hosted embedding model | Point `OLLAMA_BASE_URL` at a local service — remote hosts are rejected by `configured_retriever`. |
| Network discovery | Populate `authorized_targets` in `config/allowlist.yaml` **and** set `enabled: true` (subject to threat modeling). |
| A build profile | Extend `run_checks` for `c` once a compiler image exists, preserving the hardened Docker flags. |

---

*Generated as a Code Wiki for the Digital Twin repository. Behavioral details reflect the current
source; review [README.md](file:///workspace/README.md) for deployment-level caveats and future
hardening requirements.*
