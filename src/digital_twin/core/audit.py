import json
from datetime import datetime, timezone
from sqlalchemy import select
from digital_twin.memory.models import AuditEvent

class AuditLogger:
    def __init__(self, sessions): self.sessions = sessions
    def record(self, action: str, outcome: str, detail: str = "") -> int:
        with self.sessions.begin() as session:
            event = AuditEvent(action=action, outcome=outcome, detail=detail)
            session.add(event); session.flush(); return event.id
    def list(self, limit: int = 100) -> list[dict]:
        with self.sessions() as session:
            rows = session.scalars(select(AuditEvent).order_by(AuditEvent.id.desc()).limit(limit)).all()
            return [{"id": x.id, "action": x.action, "outcome": x.outcome, "detail": x.detail, "created_at": x.created_at.isoformat()} for x in rows]
