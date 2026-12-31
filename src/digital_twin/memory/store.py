from sqlalchemy import select
from digital_twin.memory.models import MemoryItem

class MemoryStore:
    """SQLite/PostgreSQL structured store with deterministic local text retrieval."""
    def __init__(self, sessions):
        self.sessions = sessions

    def add(self, category: str, content: str) -> int:
        with self.sessions.begin() as session:
            item = MemoryItem(category=category, content=content)
            session.add(item)
            session.flush()
            return item.id

    def retrieve(self, query: str, limit: int = 8) -> list[dict]:
        terms = {word.lower() for word in query.split() if len(word) > 2}
        with self.sessions() as session:
            rows = session.scalars(select(MemoryItem).order_by(MemoryItem.created_at.desc()).limit(500)).all()
        ranked = []
        for row in rows:
            text = (row.category + " " + row.content).lower()
            score = sum(term in text for term in terms)
            if score:
                ranked.append((score, row))
        ranked.sort(key=lambda pair: (-pair[0], pair[1].id))
        return [{"id": row.id, "category": row.category, "content": row.content} for _, row in ranked[:limit]]
