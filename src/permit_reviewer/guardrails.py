"""Owner: A. Hard constraints enforced in code."""
from .schemas import CheckResult, CheckStatus, Decision


def decide(results: list[CheckResult]) -> Decision:
    """R20: ESCALATE if any result is escalate; else REQUEST CORRECTIONS if any fail; else APPROVE."""
    if any(r.status == CheckStatus.ESCALATE for r in results):
        return Decision.ESCALATE
    if any(r.status == CheckStatus.FAIL for r in results):
        return Decision.REQUEST_CORRECTIONS
    return Decision.APPROVE
