
"""Owner: C. Thin wrapper over PermitReviewAPI.

All modules call the API ONLY through this.
- Never raises: API exceptions become {"error": ...}.
- Retries read-only tools because they have no side effects.
- Mutating tools are handled by the orchestrator.
"""

from typing import Any, Callable, Optional


READ_TOOLS = {
    "list_applications",
    "get_application",
    "list_documents",
    "parse_document",
    "get_required_documents",
    "lookup_zoning",
    "search_rules",
    "get_rule",
    "lookup_engineer_licence",
    "lookup_contractor_licence",
    "calculate",
}


class Toolbox:
    def __init__(
        self,
        api,
        audit: Optional[Callable[[dict], None]] = None,
        retries: int = 2,
    ):
        self.api = api
        self.audit = audit
        self.retries = retries

    def _once(self, name: str, args: dict) -> Any:
        try:
            return self.api.call(name, args)
        except Exception as e:
            return {"error": f"{type(e).__name__}: {e}"}

    def call(self, name: str, **args) -> Any:
        out = self._once(name, args)

        tries = 0
        while (
            isinstance(out, dict)
            and "error" in out
            and name in READ_TOOLS
            and tries < self.retries
        ):
            tries += 1

            if self.audit:
                self.audit(
                    dict(
                        kind="retry",
                        action=name,
                        inputs=args,
                        outputs=out,
                        reason=f"Read-only tool failed, retry {tries}/{self.retries}",
                    )
                )

            out = self._once(name, args)

        if self.audit:
            self.audit(
                dict(
                    kind="tool_call",
                    action=name,
                    inputs=args,
                    outputs=out,
                )
            )

        return out
