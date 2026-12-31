from datetime import datetime, timezone


class MockCalendar:
    def __init__(self):
        self.events = []

    def list_events(self):
        return list(self.events)

    def create_event(self, title: str, start: str, end: str, fixed: bool = False):
        # ISO timestamps are required so sorting and timezone handling stay explicit.
        datetime.fromisoformat(start.replace("Z", "+00:00"))
        datetime.fromisoformat(end.replace("Z", "+00:00"))
        event = {"id": len(self.events) + 1, "title": title, "start": start, "end": end, "fixed": fixed, "timezone": "Africa/Nairobi"}
        self.events.append(event)
        return event


class MockMessaging:
    def __init__(self):
        self.inbox = []
        self.drafts = []

    def receive(self, sender: str, subject: str, body: str):
        urgency = "urgent" if any(w in (subject + " " + body).lower() for w in ("urgent", "today", "deadline")) else "standard"
        item = {"id": len(self.inbox) + 1, "sender": sender, "subject": subject, "body": body, "urgency": urgency}
        self.inbox.append(item)
        return item

    def draft(self, recipient: str, subject: str, body: str):
        item = {"id": len(self.drafts) + 1, "recipient": recipient, "subject": subject, "body": body, "status": "draft"}
        self.drafts.append(item)
        return item

    def classify(self, message_id: int):
        item = next((x for x in self.inbox if x["id"] == message_id), None)
        if item is None:
            raise KeyError("Message not found")
        return {"id": item["id"], "urgency": item["urgency"], "intent": "deadline" if "deadline" in item["body"].lower() else "general"}
