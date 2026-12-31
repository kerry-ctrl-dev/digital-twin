class CampaignQueue:
    transitions = {"idea": {"draft"}, "draft": {"approved"}, "approved": {"scheduled"}, "scheduled": {"published"}}

    def __init__(self):
        self.items = []

    def create(self, channel: str, content: str):
        item = {"id": len(self.items) + 1, "channel": channel, "content": content, "status": "idea"}
        self.items.append(item)
        return item

    def transition(self, item_id: int, status: str):
        item = next((x for x in self.items if x["id"] == item_id), None)
        if item is None:
            raise KeyError("Campaign not found")
        if status not in self.transitions.get(item["status"], set()):
            raise ValueError(f"Invalid campaign transition: {item['status']} -> {status}")
        item["status"] = status
        return item
