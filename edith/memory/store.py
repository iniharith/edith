"""Append-only JSONL store for reviewed, provenance-aware records."""
import json
from pathlib import Path
from .records import MemoryRecord

class JsonlMemoryStore:
    def __init__(self, root: str | Path) -> None:
        self.path = Path(root) / "records.jsonl"

    def append(self, record: MemoryRecord) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record.__dict__, ensure_ascii=False) + "\n")

    def read(self, kind: str | None = None) -> list[dict]:
        if not self.path.exists():
            return []
        rows = [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines() if line]
        records = {row["record_id"]: row for row in rows if "record_id" in row}
        for event in rows:
            if event.get("event") == "delete" and event["record_id"] in records:
                records[event["record_id"]]["deleted"] = True
            elif event.get("event") == "correction" and event["record_id"] in records:
                records[event["record_id"]].update(event["correction"])
        return [row for row in records.values() if (kind is None or row["kind"] == kind) and not row.get("deleted", False)]

    def search(self, query: str, kind: str | None = None, reviewed_only: bool = False) -> list[dict]:
        terms = {term.lower() for term in query.split() if term}
        matches = []
        for row in self.read(kind):
            haystack = json.dumps(row, ensure_ascii=False).lower()
            if terms and not all(term in haystack for term in terms):
                continue
            if reviewed_only and not row.get("reviewed", False):
                continue
            if not row.get("deleted", False):
                matches.append(row)
        return matches

    def delete(self, record_id: str) -> None:
        self._append_event({"event": "delete", "record_id": record_id})

    def correct(self, record_id: str, correction: dict) -> None:
        self._append_event({"event": "correction", "record_id": record_id, "correction": correction})

    def _append_event(self, event: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(event, ensure_ascii=False) + "\n")
