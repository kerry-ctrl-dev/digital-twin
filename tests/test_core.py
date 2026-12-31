from pathlib import Path
from digital_twin.core.policy import AutonomyPolicy, PolicyDenied
from digital_twin.core.safety import SafetyState
from digital_twin.core.audit import AuditLogger
from digital_twin.memory.models import make_session_factory
from digital_twin.memory.store import MemoryStore
from digital_twin.core.orchestrator import Orchestrator
from digital_twin.adapters.calendar import MockCalendar, MockMessaging
from digital_twin.adapters.network_audit import NetworkAuditGuard
from digital_twin.modules.campaigns import CampaignQueue
from digital_twin.modules.notifications import NotificationRouter
from digital_twin.adapters.repo_runner import run_checks
from digital_twin.memory.semantic import SemanticRetriever
from datetime import datetime
import pytest

def setup(tmp_path):
    sessions = make_session_factory(f"sqlite:///{tmp_path / 'db.sqlite'}")
    policy = AutonomyPolicy(str(Path(__file__).parents[1] / "config" / "autonomy_policy.yaml"))
    audit = AuditLogger(sessions); safety = SafetyState(False)
    return sessions, policy, audit, safety

def test_unknown_action_denied(tmp_path):
    sessions, policy, audit, safety = setup(tmp_path)
    agent = Orchestrator(sessions, policy, audit, safety)
    with pytest.raises(PolicyDenied): agent.submit("invented_action")
    assert audit.list()[0]["outcome"] == "denied"

def test_tier_three_requires_approval(tmp_path):
    sessions, policy, audit, safety = setup(tmp_path)
    result = Orchestrator(sessions, policy, audit, safety).submit("deploy_production")
    assert result["status"] == "pending_approval"

def test_memory_retrieval(tmp_path):
    sessions, _, _, _ = setup(tmp_path); memory = MemoryStore(sessions)
    item_id = memory.add("project", "FastMess API uses Python")
    assert memory.retrieve("FastMess Python")[0]["category"] == "project"
    assert memory.update(item_id, "project decision", "FastMess uses Python")['content'] == "FastMess uses Python"
    assert memory.all_items()[0]["category"] == "project decision"
    assert memory.delete(item_id) is True
    assert memory.delete(item_id) is False

def test_network_audit_fails_closed_by_default():
    guard = NetworkAuditGuard(str(Path(__file__).parents[1] / "config" / "allowlist.yaml"))
    with pytest.raises(PermissionError): guard.authorize("127.0.0.1")

def test_campaign_state_machine_and_notifications():
    queue = CampaignQueue(); item = queue.create("webhook", "Draft")
    with pytest.raises(ValueError): queue.transition(item["id"], "published")
    assert queue.transition(item["id"], "draft")["status"] == "draft"
    event = NotificationRouter().route("deadline", "urgent", datetime(2025, 1, 1, 23, 0))
    assert event["channel"] == "immediate"

def test_mock_calendar_and_message_classification():
    cal = MockCalendar(); cal.create_event("Class", "2025-03-10T09:00:00+03:00", "2025-03-10T10:00:00+03:00", True)
    msg = MockMessaging(); item = msg.receive("a@example.test", "Assignment", "Deadline today")
    assert cal.list_events()[0]["fixed"] is True
    assert msg.classify(item["id"])["urgency"] == "urgent"

def test_repo_runner_rejects_arbitrary_profiles(tmp_path):
    with pytest.raises(ValueError): run_checks(str(tmp_path), "shell")

def test_api_requires_dashboard_token(monkeypatch):
    from fastapi.testclient import TestClient
    monkeypatch.setenv("DASHBOARD_TOKEN", "test-token")
    from digital_twin.api.app import app
    client = TestClient(app)
    assert client.get("/api/status").status_code == 401
    assert client.get("/api/status", headers={"Authorization": "Bearer test-token"}).status_code == 200

def test_semantic_retrieval_uses_local_embedding_and_falls_back(tmp_path):
    sessions, _, _, _ = setup(tmp_path); store = MemoryStore(sessions)
    store.add("project", "Map-based emergency dispatch")
    store.add("coursework", "Data structures assignment")
    class Embedder:
        def embed(self, texts): return [[1,0],[0,1],[0.98,0.02]]
    semantic = SemanticRetriever(store, Embedder())
    result = semantic.search("geospatial rescue routing")
    assert result["method"] == "local_embeddings"
    assert result["items"][0]["category"] == "project"
    class Broken:
        def embed(self, texts): raise TimeoutError()
    fallback = SemanticRetriever(store, Broken()).search("emergency dispatch")
    assert fallback["method"] == "lexical_fallback"
