import os
import secrets
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from digital_twin.memory.models import make_session_factory
from digital_twin.memory.store import MemoryStore
from digital_twin.memory.semantic import configured_retriever
from digital_twin.core.audit import AuditLogger
from digital_twin.core.policy import AutonomyPolicy, PolicyDenied
from digital_twin.core.safety import SafetyState
from digital_twin.core.orchestrator import Orchestrator
from digital_twin.adapters.calendar import MockCalendar, MockMessaging
from digital_twin.adapters.trading_monitor import TradingLimitMonitor
from digital_twin.modules.campaigns import CampaignQueue
from digital_twin.modules.notifications import NotificationRouter

Path("data").mkdir(exist_ok=True)
sessions = make_session_factory(os.getenv("DATABASE_URL", "sqlite:///./data/digital_twin.db"))
audit = AuditLogger(sessions)
safety = SafetyState(os.getenv("SAFE_MODE", "true").lower() == "true", os.getenv("HANDOVER_MODE", "false").lower() == "true")
policy = AutonomyPolicy(os.getenv("POLICY_PATH", "config/autonomy_policy.yaml"))
agent = Orchestrator(sessions, policy, audit, safety)
memory = MemoryStore(sessions)
semantic_memory = configured_retriever(memory)
app = FastAPI(title="Digital Twin", version="0.1.0")
app.mount("/static", StaticFiles(directory="src/digital_twin/api/static"), name="static")
calendar = MockCalendar(); messaging = MockMessaging(); campaigns = CampaignQueue(); notifications = NotificationRouter()
trading = TradingLimitMonitor(float(os.getenv("TRADING_EXPOSURE_LIMIT", "1000")), float(os.getenv("TRADING_DAILY_LOSS_LIMIT", "100")))

class TaskInput(BaseModel): action: str; payload: dict = {}
class ToggleInput(BaseModel): enabled: bool
class DecisionInput(BaseModel): approve: bool; actor: str
class MemoryInput(BaseModel): category: str; content: str
class MemoryUpdateInput(BaseModel): category: str; content: str
class EventInput(BaseModel): title: str; start: str; end: str; fixed: bool = False
class MessageInput(BaseModel): sender: str = "mock@example.test"; subject: str; body: str
class DraftInput(BaseModel): recipient: str; subject: str; body: str
class CampaignInput(BaseModel): channel: str; content: str
class TransitionInput(BaseModel): status: str
class LimitsInput(BaseModel): exposure: float = 0; daily_loss: float = 0
class ProjectConfigInput(BaseModel): name: str; path: str
project_paths = {name: os.getenv(f"{name.upper()}_PATH", "") for name in ("FastMess", "ResQKenya")}

@app.middleware("http")
async def protect_api(request, call_next):
    if request.url.path.startswith("/api/"):
        expected = os.getenv("DASHBOARD_TOKEN", "")
        supplied = request.headers.get("authorization", "")
        if not expected:
            return __import__("starlette.responses", fromlist=["JSONResponse"]).JSONResponse({"detail": "DASHBOARD_TOKEN is not configured"}, status_code=503)
        if not secrets.compare_digest(supplied, f"Bearer {expected}"):
            return __import__("starlette.responses", fromlist=["JSONResponse"]).JSONResponse({"detail": "Authentication required"}, status_code=401)
    return await call_next(request)

@app.get("/api/status")
def status(): return {"name": "Digital Twin", "state": "Away/Handover" if safety.snapshot()["handover_mode"] else "Active", **safety.snapshot(), "adapter_mode": "mock" if os.getenv("MOCK_ADAPTERS", "true").lower() == "true" else "live", "memory_mode": "local_embeddings" if semantic_memory.embedder is not None else "keyword"}
@app.post("/api/tasks")
def create_task(body: TaskInput):
    try: return agent.submit(body.action, body.payload)
    except PolicyDenied as exc: raise HTTPException(403, str(exc))
@app.get("/api/tasks")
def tasks(): return agent.list_tasks()
@app.post("/api/tasks/{task_id}/decision")
def decide(task_id: int, body: DecisionInput):
    try: return agent.decide(task_id, body.approve, body.actor)
    except ValueError as exc: raise HTTPException(404, str(exc))
@app.get("/api/approvals")
def approvals(): return [t for t in agent.list_tasks() if t["status"] == "pending_approval"]
@app.get("/api/logs")
def logs(): return audit.list()
@app.post("/api/safe-mode")
def safe_mode(body: ToggleInput):
    safety.set_safe_mode(body.enabled); audit.record("set_safe_mode", "updated", str(body.enabled)); return safety.snapshot()
@app.post("/api/handover")
def handover(body: ToggleInput):
    safety.set_handover(body.enabled); audit.record("set_handover", "updated", str(body.enabled)); return safety.snapshot()
@app.post("/api/memory")
def add_memory(body: MemoryInput):
    try:
        item_id = memory.add(body.category, body.content)
        audit.record("memory_create", "created", f"memory_id={item_id}")
        return {"id": item_id}
    except ValueError as exc: raise HTTPException(400, str(exc))
@app.get("/api/memory")
def list_memory(): return memory.all_items()
@app.put("/api/memory/{item_id}")
def update_memory(item_id: int, body: MemoryUpdateInput):
    try:
        result = memory.update(item_id, body.category, body.content)
        audit.record("memory_update", "updated", f"memory_id={item_id}")
        return result
    except KeyError as exc: raise HTTPException(404, str(exc))
    except ValueError as exc: raise HTTPException(400, str(exc))
@app.delete("/api/memory/{item_id}")
def delete_memory(item_id: int):
    if not memory.delete(item_id): raise HTTPException(404, "Memory item not found")
    audit.record("memory_delete", "deleted", f"memory_id={item_id}")
    return {"id": item_id, "deleted": True}
@app.get("/api/memory/search")
def search_memory(q: str): return semantic_memory.search(q)
@app.get("/")
def dashboard():
    from pathlib import Path
    return HTMLResponse(Path("src/digital_twin/api/static/index.html").read_text(encoding="utf-8"))

@app.get("/api/calendar/events")
def calendar_events(): return calendar.list_events()
@app.post("/api/calendar/events")
def calendar_create(body: dict):
    try: return calendar.create_event(body["title"], body["start"], body["end"], bool(body.get("fixed", False)))
    except (KeyError, ValueError) as exc: raise HTTPException(400, f"Use valid ISO timestamps: {exc}")
@app.get("/api/messages")
def messages(): return {"inbox": messaging.inbox, "drafts": messaging.drafts}
@app.post("/api/messages/mock-inbound")
def mock_inbound(body: dict):
    item = messaging.receive(body.get("sender", "mock@example.test"), body["subject"], body["body"])
    notifications.route(f"Message: {item['subject']}", item["urgency"])
    return item
@app.get("/api/messages/{message_id}/classification")
def classify_message(message_id: int):
    try: return messaging.classify(message_id)
    except KeyError as exc: raise HTTPException(404, str(exc))
@app.post("/api/messages/drafts")
def message_draft(body: dict): return messaging.draft(body["recipient"], body["subject"], body["body"])
@app.get("/api/campaigns")
def campaign_list(): return campaigns.items
@app.post("/api/campaigns")
def campaign_create(body: dict): return campaigns.create(body["channel"], body["content"])
@app.post("/api/campaigns/{item_id}/transition")
def campaign_transition(item_id: int, body: dict):
    try: return campaigns.transition(item_id, body["status"])
    except (KeyError, ValueError) as exc: raise HTTPException(400, str(exc))
@app.get("/api/trading")
def trading_snapshot(): return trading.snapshot(0, 0)
@app.post("/api/trading/snapshot")
def trading_update(body: LimitsInput): return trading.snapshot(body.exposure, body.daily_loss)
@app.get("/api/notifications")
def notification_events(): return notifications.events

@app.get("/api/projects")
def projects():
    return [
        {"name": name, "path": path, "exists": bool(path and Path(path).is_dir()), "status": "configured" if path and Path(path).is_dir() else "path_missing"}
        for name, path in project_paths.items()
    ]

@app.put("/api/projects")
def configure_project(body: ProjectConfigInput):
    if body.name not in project_paths: raise HTTPException(400, "Unknown project name")
    resolved = Path(body.path).expanduser().resolve()
    if not resolved.is_dir(): raise HTTPException(400, "Project path must be an existing directory")
    project_paths[body.name] = str(resolved)
    audit.record("configure_project", "updated", f"{body.name}={resolved}")
    return {"name": body.name, "path": str(resolved), "exists": True}

@app.get("/api/builds/{language}")
def build_status(language: str, repo: str):
    from digital_twin.adapters.repo_runner import run_checks
    try: return run_checks(repo, language)
    except ValueError as exc: raise HTTPException(400, str(exc))

@app.get("/api/projects/{name}/build")
def project_build(name: str, language: str):
    if name not in project_paths or not project_paths[name]: raise HTTPException(404, "Project path is not configured")
    from digital_twin.adapters.repo_runner import run_checks
    try: return run_checks(project_paths[name], language)
    except ValueError as exc: raise HTTPException(400, str(exc))

@app.get("/api/approvals/{task_id}")
def approval_detail(task_id: int):
    task = next((t for t in agent.list_tasks() if t["id"] == task_id and t["status"] == "pending_approval"), None)
    if task is None: raise HTTPException(404, "Pending approval not found")
    return task
