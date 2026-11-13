from .intake import parse_number
import re
from .schemas import Package, CheckResult, CheckStatus, Evidence, MISSING_DOC_ID
from .tools import Toolbox

DRAW, SITE, DEED = "architectural drawings", "site plan", "title deed"
EPS = 1e-9

def _num(x):
    return parse_number(x, allow_zero=False)

def _doc_ev(pkg: Package, doc_type: str) -> Evidence:
    d = next((d for d in pkg.documents if d["document_type"] == doc_type), None)
    return Evidence(doc_id=d["doc_id"], page=1) if d else Evidence(doc_id=MISSING_DOC_ID)

def _calc(tb: Toolbox, expr: str, fallback: float) -> float:
    out = tb.call("calculate", expression=expr)
    return float(out["result"]) if isinstance(out, dict) and "result" in out else fallback

def _res(pkg, rule, status, expected=None, observed=None, msg="", ev=None):
    return CheckResult(app_id=pkg.app_id, rule_id=rule, status=status, expected=expected, observed=observed, message=msg, evidence=ev or [])

def _r03(tb: Toolbox, pkg: Package) -> CheckResult:
    if pkg.form.get("project_type") == "commercial fit-out":
        return _res(pkg, "R03", CheckStatus.NOT_APPLICABLE, msg="Not applicable to commercial fit-out.")
    df, sf = pkg.get(DEED, "plot area (m2)"), pkg.get(SITE, "plot area (m2)")
    if not df or not sf or _num(df.value) is None or _num(sf.value) is None:
        return _res(pkg, "R03", CheckStatus.ESCALATE, msg="Cannot verify plot area consistency: missing/unreadable value.", ev=[_doc_ev(pkg, DEED)])
    da, sa = _num(df.value), _num(sf.value)
    diff_pct = abs(sa - da) / da * 100.0
    if diff_pct <= 1.0 + EPS:
        return _res(pkg, "R03", CheckStatus.PASS, "<= 1% difference", f"{diff_pct:.2f}%", f"Plot area matches within 1% (deed {da:g} m2 vs site plan {sa:g} m2).", [df.evidence(), sf.evidence()])
    fp = _num(pkg.get(DRAW, "ground-floor footprint (m2)").value) if pkg.get(DRAW, "ground-floor footprint (m2)") else None
    max_cov, max_far = _num(pkg.zoning.get("max_coverage")), _num(pkg.zoning.get("max_far"))
    fs = [f for f in pkg.fields if f.document_type == DRAW and f.field.startswith("floor area - ") and "(new extension)" not in f.field]
    gfa = sum(_num(f.value) for f in fs if _num(f.value) is not None)
    flips = False
    if fp and max_cov:
        flips |= ((fp / da <= max_cov + EPS) != (fp / sa <= max_cov + EPS))
    if gfa and max_far:
        flips |= ((gfa / da <= max_far + EPS) != (gfa / sa <= max_far + EPS))
    ev = [df.evidence(), sf.evidence()]
    if flips:
        return _res(pkg, "R03", CheckStatus.ESCALATE, f"deed {da:g} m2 (<= 1%)", f"site plan {sa:g} m2 ({diff_pct:.1f}% diff)", f"Plot area contradiction (deed {da:g} m2 vs site plan {sa:g} m2) flips R10/R11 compliance; escalating.", ev)
    return _res(pkg, "R03", CheckStatus.FAIL, f"deed {da:g} m2 (<= 1%)", f"site plan {sa:g} m2 ({diff_pct:.1f}% diff)", f"Site plan plot area ({sa:g} m2) differs from title deed ({da:g} m2) by {diff_pct:.1f}%.", ev)

def _r12(tb: Toolbox, pkg: Package) -> CheckResult:
    decl = _num(pkg.form.get("declared_total_gfa_m2"))
    fs = [f for f in pkg.fields if f.document_type == DRAW and f.field.startswith("floor area - ")]
    if decl is None or not fs or any(_num(f.value) is None for f in fs):
        return _res(pkg, "R12", CheckStatus.ESCALATE, msg="Cannot verify GFA arithmetic: missing/unreadable floor area.", ev=[_doc_ev(pkg, DRAW)])
    vals = [_num(f.value) for f in fs]
    ev = [_doc_ev(pkg, "application form")] + [f.evidence() for f in fs]
    total = _calc(tb, " + ".join(f"{v:g}" for v in vals), sum(vals))
    if abs(total - decl) <= 1.0 + EPS:
        return _res(pkg, "R12", CheckStatus.PASS, f"{decl:g} m2 (+/- 1 m2)", f"{total:g} m2", f"Drawing floor areas sum ({total:g} m2) matches declared GFA ({decl:g} m2).", ev)
    return _res(pkg, "R12", CheckStatus.FAIL, f"{decl:g} m2 (+/- 1 m2)", f"{total:g} m2", f"GFA mismatch: drawings sum to {total:g} m2 vs form declared {decl:g} m2.", ev)

def check_consistency(tb: Toolbox, pkg: Package) -> list[CheckResult]:
    return [_r03(tb, pkg), _r12(tb, pkg)]

def _r18(pkg: Package) -> CheckResult:
    roof = pkg.get(DRAW, "rooftop structure")
    if roof is None or str(roof.value).strip() in ("", "None", "none"):
        return _res(pkg, "R18", CheckStatus.NOT_APPLICABLE, msg="No rooftop structure present.")
    txt = str(roof.value).strip()
    if txt.upper() in ("ILLEGIBLE", "N/A", "UNKNOWN"):
        return _res(pkg, "R18", CheckStatus.ESCALATE, msg="Cannot decide R18: rooftop structure text is unreadable.", ev=[roof.evidence()])
    if re.search(r"\b(stair|mechanical)\b", txt, re.I):
        return _res(pkg, "R18", CheckStatus.PASS, "stair/mechanical enclosure (handled by R08)", txt, f"Rooftop structure ('{txt}') is a stair/mechanical enclosure (checked under R08 if > 3 m).", [roof.evidence()])
    h, max_h = pkg.get(DRAW, "building height to roof slab (m)"), _num(pkg.zoning.get("max_height_m"))
    m = re.search(r"(\d+(?:\.\d+)?)\s*m\b", txt, re.I)
    if h is None or _num(h.value) is None or max_h is None:
        return _res(pkg, "R18", CheckStatus.ESCALATE, msg=f"Cannot decide R18 for '{txt}': roof height or zone limit unreadable.", ev=[roof.evidence()])
    if m is None:
        return _res(pkg, "R18", CheckStatus.ESCALATE, msg=f"Ambiguous rooftop structure ('{txt}') has no stated height; escalating.", ev=[h.evidence(), roof.evidence()])
    extra = float(m.group(1))
    if _num(h.value) + extra > max_h + EPS:
        return _res(pkg, "R18", CheckStatus.ESCALATE, f"<= {max_h:g} m", f"{_num(h.value):g} m + {extra:g} m ({txt})", f"Ambiguous rooftop structure ('{txt}') exceeds height limit {max_h:g} m; escalating.", [h.evidence(), roof.evidence()])
    return _res(pkg, "R18", CheckStatus.PASS, "does not change height compliance", txt, f"Rooftop structure ('{txt}') does not change height compliance.", [roof.evidence()])



def _r19(pkg: Package) -> CheckResult:
    can = pkg.get(SITE, "parking shade canopy")
    if can is None or str(can.value).strip() in ("", "None", "none"):
        return _res(pkg, "R19", CheckStatus.NOT_APPLICABLE, msg="No parking shade canopy present.")
    txt = str(can.value).strip()
    if txt.upper() in ("ILLEGIBLE", "N/A", "UNKNOWN"):
        return _res(pkg, "R19", CheckStatus.ESCALATE, msg="Cannot decide R19: parking shade canopy text is unreadable.", ev=[can.evidence()])
    if re.search(r"open on (2|3|4|two|three|four)\s+sides", txt, re.I):
        return _res(pkg, "R19", CheckStatus.PASS, "open on >= 2 sides", txt, f"Shade canopy ('{txt}') is open on at least two sides.", [can.evidence()])
    fp_f = pkg.get(DRAW, "ground-floor footprint (m2)")
    plot_f = pkg.get(DEED, "plot area (m2)") or pkg.get(SITE, "plot area (m2)")
    max_cov = _num(pkg.zoning.get("max_coverage"))
    m = re.search(r"(\d+(?:\.\d+)?)\s*m2\b", txt, re.I)
    if fp_f is None or plot_f is None or _num(fp_f.value) is None or _num(plot_f.value) is None or max_cov is None:
        return _res(pkg, "R19", CheckStatus.ESCALATE, msg=f"Cannot decide R19 for '{txt}': footprint, plot area, or max coverage unreadable.", ev=[can.evidence()])
    if m is None:
        return _res(pkg, "R19", CheckStatus.ESCALATE, msg=f"Ambiguous shade canopy ('{txt}') has no stated area; escalating.", ev=[fp_f.evidence(), can.evidence()])
    area = float(m.group(1))
    if (_num(fp_f.value) + area) / _num(plot_f.value) > max_cov + EPS:
        return _res(pkg, "R19", CheckStatus.ESCALATE, f"<= {max_cov:.2f}", txt, f"Ambiguous/non-exempt shade canopy ('{txt}') exceeds max coverage {max_cov:.2f}; escalating.", [fp_f.evidence(), can.evidence()])
    return _res(pkg, "R19", CheckStatus.PASS, "does not change coverage compliance", txt, f"Shade canopy ('{txt}') does not change coverage compliance.", [can.evidence()])


def check_ambiguous(tb: Toolbox, pkg: Package) -> list[CheckResult]:
    return [_r18(pkg), _r19(pkg)]
