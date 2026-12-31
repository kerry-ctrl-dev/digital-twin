import json
from sqlalchemy import select
from digital_twin.core.policy import PolicyDenied
from digital_twin.memory.models import Task, Approval

class Orchestrator:
    def __init__(self, sessions, policy, audit, safety):
        self.sessions = sessions; self.policy = policy; self.audit = audit; self.safety = safety
    def submit(self, action: str, payload: dict | None = None) -> dict:
        try: tier = self.policy.check(action, self.safety.snapshot()["safe_mode"])
        except PolicyDenied as exc:
            self.audit.record(action, "denied", str(exc)); raise
        state = self.safety.snapshot()
        status = "pending_approval" if tier == 3 else "queued"
        with self.sessions.begin() as session:
            task = Task(action=action, payload=json.dumps(payload or {}), status=status, tier=tier)
            session.add(task); session.flush()
            if tier == 3: session.add(Approval(task_id=task.id))
            result = {"id": task.id, "action": action, "tier": tier, "status": status}
        self.audit.record(action, "accepted", status)
        return result
    def list_tasks(self):
        with self.sessions() as session:
            rows = session.scalars(select(Task).order_by(Task.id.desc())).all()
            return [{"id": r.id, "action": r.action, "payload": json.loads(r.payload), "status": r.status, "tier": r.tier} for r in rows]
    def decide(self, task_id: int, approve: bool, actor: str):
        with self.sessions.begin() as session:
            task = session.get(Task, task_id)
            if task is None or task.status != "pending_approval": raise ValueError("Pending approval not found")
            approval = session.scalar(select(Approval).where(Approval.task_id == task_id, Approval.state == "pending"))
            if approval is None: raise ValueError("Approval record not found")
            from datetime import datetime, timezone
            approval.state = "approved" if approve else "rejected"; approval.decided_by = actor; approval.decided_at = datetime.now(timezone.utc)
            task.status = "approved" if approve else "rejected"
        self.audit.record(task.action, task.status, f"actor={actor}")
        return {"id": task_id, "status": task.status}
