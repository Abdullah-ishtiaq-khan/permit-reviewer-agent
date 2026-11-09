"""Owner: C. Thin wrapper over PermitReviewAPI. All modules call the API ONLY through this."""
from typing import Any, Callable, Optional


class Toolbox:
    def __init__(self, api, audit: Optional[Callable[[dict], None]] = None):
        self.api, self.audit = api, audit

    def call(self, name: str, **args) -> Any:
        """api.call returns {"error": ...} on failure. Log every call; retry logic lives in the orchestrator."""
        out = self.api.call(name, args)
        if self.audit:
            self.audit(dict(kind="tool_call", action=name, inputs=args, outputs=out))
        return out
