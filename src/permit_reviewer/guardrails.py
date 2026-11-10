"""Owner: A. Hard constraints enforced in code."""
from .schemas import CheckResult, CheckStatus, Decision

CONFIDENCE_THRESHOLD = 0.6   # below this the agent must ESCALATE, never decide


def decide(results: list[CheckResult]) -> Decision:
    """R20: ESCALATE if any result is escalate; else REQUEST CORRECTIONS if any fail; else APPROVE."""
    if any(r.status == CheckStatus.ESCALATE for r in results):
        return Decision.ESCALATE
    if any(r.status == CheckStatus.FAIL for r in results):
        return Decision.REQUEST_CORRECTIONS
    return Decision.APPROVE


def confidence(results: list[CheckResult], module_errors: int = 0) -> float:
    """Placeholder score (refine on Day 3 with practice results)."""
    checked = [r for r in results if r.status != CheckStatus.NOT_APPLICABLE]
    if not checked:
        return 0.0                      # nothing was checked: we know nothing
    c = 0.95
    if any(r.status == CheckStatus.FAIL for r in checked):
        c = 0.9
    if any(r.status == CheckStatus.ESCALATE for r in checked):
        c = 0.5
    return max(0.0, c - 0.3 * module_errors)
