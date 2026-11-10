"""Owner: A. Append-only JSONL audit log of every plan step, tool call, retry, handoff."""
import json, datetime
from .schemas import AuditEntry


class AuditLog:
    def __init__(self, path: str, app_id=None, agent="orchestrator"):
        self.path, self.app_id, self.agent = path, app_id, agent

    def __call__(self, e: dict):
        entry = AuditEntry(ts=datetime.datetime.now().isoformat(), app_id=self.app_id, agent=e.get("agent", self.agent),
                           kind=e.get("kind", "reasoning"), action=e.get("action", ""),
                           inputs=e.get("inputs", {}), outputs=e.get("outputs"), reason=e.get("reason", ""))
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(entry.model_dump_json() + "\n")
