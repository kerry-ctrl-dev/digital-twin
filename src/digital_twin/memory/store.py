from sqlalchemy import select
from digital_twin.memory.models import MemoryItem

class MemoryStore:
    """SQLite/PostgreSQL structured store with deterministic local text retrieval."""
    def __init__(self, sessions):
        self.sessions = sessions

    def add(self, category: str, content: str) -> int:
        if not category.strip() or not content.strip():
            raise ValueError("category and content are required")
        with self.sessions.begin() as session:
            item = MemoryItem(category=category, content=content)
            session.add(item)
            session.flush()
            return item.id

    def all_items(self, limit: int = 200) -> list[dict]:
        with self.sessions() as session:
            rows = session.scalars(select(MemoryItem).order_by(MemoryItem.id.desc()).limit(limit)).all()
            return [{"id": row.id, "category": row.category, "content": row.content, "created_at": row.created_at.isoformat()} for row in rows]

    def update(self, item_id: int, category: str, content: str) -> dict:
        if not category.strip() or not content.strip():
            raise ValueError("category and content are required")
        with self.sessions.begin() as session:
            row = session.get(MemoryItem, item_id)
            if row is None: raise KeyError("Memory item not found")
            row.category, row.content = category.strip(), content.strip()
            result = {"id": row.id, "category": row.category, "content": row.content}
        return result

    def delete(self, item_id: int) -> bool:
        with self.sessions.begin() as session:
            row = session.get(MemoryItem, item_id)
            if row is None: return False
            session.delete(row)
            return True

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
