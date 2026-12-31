# Digital Twin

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
