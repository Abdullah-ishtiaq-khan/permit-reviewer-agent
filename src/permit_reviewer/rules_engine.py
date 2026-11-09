"""Owner: C. Pure Python numeric checks. No LLM. Read limits from tb.call('lookup_zoning'/'get_rule'), never hard-code."""
from .schemas import Package, CheckResult
from .tools import Toolbox


def check_zoning(tb: Toolbox, pkg: Package) -> list[CheckResult]:
    """R05-R07 setbacks, R08 height (rooftop up to 3 m excluded), R09 floors,
    R10 coverage, R11 FAR, R17 (extensions: existing + new areas together)."""
    return []


def check_technical(tb: Toolbox, pkg: Package) -> list[CheckResult]:
    """R13 parking (round up, per zone rule), R14 fire exit width and 2-exit rule above load 50."""
    return []
