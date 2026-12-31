from datetime import datetime


class NotificationRouter:
    def __init__(self, quiet_start="22:00", quiet_end="07:00"):
        self.quiet_start, self.quiet_end = quiet_start, quiet_end
        self.events = []

    def route(self, message: str, priority: str, now: datetime | None = None):
        if priority not in {"urgent", "standard", "silent"}:
            raise ValueError("priority must be urgent, standard, or silent")
        now = now or datetime.now()
        quiet = now.strftime("%H:%M") >= self.quiet_start or now.strftime("%H:%M") < self.quiet_end
        channel = "immediate" if priority == "urgent" else "digest" if priority == "standard" else "dashboard"
        if quiet and priority == "standard":
            channel = "quiet_digest"
        event = {"message": message, "priority": priority, "channel": channel, "created_at": now.isoformat()}
        self.events.append(event)
        return event
