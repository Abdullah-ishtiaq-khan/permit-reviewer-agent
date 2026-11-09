"""Owner: B. Cross-document checks and the two ambiguous rules."""
from .schemas import Package, CheckResult
from .tools import Toolbox


def check_consistency(tb: Toolbox, pkg: Package) -> list[CheckResult]:
    """R03 plot area (title deed is the legal reference; escalate if it flips R10/R11),
    R12 GFA arithmetic (use tb.call('calculate')), plus form vs drawings mismatches
    (parking, floors, GFA)."""
    return []


def check_ambiguous(tb: Toolbox, pkg: Package) -> list[CheckResult]:
    """R18 rooftop structures, R19 shade canopies. Escalate ONLY if it would change
    the height / coverage result; otherwise pass. Uses LLM judgement on the text value."""
    return []
