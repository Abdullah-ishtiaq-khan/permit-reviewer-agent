"""Owner: C. Pure Python numeric checks. No LLM. Limits come from the zoning table (pkg.zoning), never hard-coded.

check_zoning is DONE (R05-R11 + R17). C still owns check_technical (R13 parking, R14 fire exits)."""
import re
from .schemas import (CheckResult, CheckStatus, Evidence, Package, ExtractedField, MISSING_DOC_ID)
from .tools import Toolbox

DRAW, SITE, DEED = "architectural drawings", "site plan", "title deed"
EPS = 1e-9


class Unreadable(Exception):
    """A needed value is missing or not a number. Never guess: the rule becomes ESCALATE (R20)."""
    def __init__(self, msg: str, evidence: Evidence):
        super().__init__(msg)
        self.msg, self.evidence = msg, evidence


def _doc_evidence(pkg: Package, doc_type: str) -> Evidence:
    d = next((d for d in pkg.documents if d["document_type"] == doc_type), None)
    return Evidence(doc_id=d["doc_id"], page=1) if d else Evidence(doc_id=MISSING_DOC_ID)


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _read(pkg: Package, doc_type: str, field: str):
    f = pkg.get(doc_type, field)
    if f is None:
        raise Unreadable(f"'{field}' not found in {doc_type}", _doc_evidence(pkg, doc_type))
    v = _num(f.value)
    if v is None:
        raise Unreadable(f"'{field}' in {doc_type} is not readable as a number ({f.value!r})", f.evidence())
    return v, f


def _calc(tb: Toolbox, expr: str, fallback: float) -> float:
    """Exact arithmetic through the API's calculate tool (shows in the audit log); python fallback if it errors."""
    out = tb.call("calculate", expression=expr)
    if isinstance(out, dict) and "result" in out:
        return float(out["result"])
    return fallback


def _floor_fields(pkg: Package, new_only: bool) -> list[ExtractedField]:
    fs = [f for f in pkg.fields if f.document_type == DRAW and f.field.startswith("floor area - ")]
    return [f for f in fs if ("(new extension)" in f.field) == new_only] if new_only else \
           [f for f in fs if "(new extension)" not in f.field]


def _plot_area(pkg: Package):
    """Title deed is the legal reference (R03). Falls back to the site plan only if there is no deed."""
    for dt in (DEED, SITE):
        if pkg.get(dt, "plot area (m2)") is not None:
            return _read(pkg, dt, "plot area (m2)")
    raise Unreadable("plot area not found on the title deed or site plan", _doc_evidence(pkg, DEED))


def _res(pkg, rule, status, expected=None, observed=None, msg="", ev=None):
    return CheckResult(app_id=pkg.app_id, rule_id=rule, status=status, expected=expected, observed=observed,
                       message=msg, evidence=ev or [])


def _cmp(pkg, rule, label, value, limit, unit, ev, op="<="):
    ok = value >= limit - EPS if op == ">=" else value <= limit + EPS
    word = "at least" if op == ">=" else "at most"
    u = f" {unit}" if unit else ""
    return _res(pkg, rule, CheckStatus.PASS if ok else CheckStatus.FAIL,
                f"{op} {limit:g}{u}", f"{value:g}{u}",
                f"{label}: {value:g}{u} {'meets' if ok else 'does not meet'} the zone requirement of {word} {limit:g}{u}.", ev)


def _setbacks(pkg):
    z, out = pkg.zoning, []
    for rule, label, field, key in [("R05", "Front setback", "front setback (m)", "min_front_setback_m"),
                                    ("R06", "Side setback (minimum)", "side setback (m) - minimum", "min_side_setback_m"),
                                    ("R07", "Rear setback", "rear setback (m)", "min_rear_setback_m")]:
        out.append((rule, lambda r=rule, l=label, fl=field, k=key: (lambda v, f: _cmp(pkg, r, l, v, float(z[k]), "m", [f.evidence()], ">="))(*_read(pkg, SITE, fl))))
    return out


def _height(pkg):
    v, f = _read(pkg, DRAW, "building height to roof slab (m)")
    ev, total, note = [f.evidence()], v, ""
    roof = pkg.get(DRAW, "rooftop structure")
    if roof is not None:     # stair / mechanical enclosures up to 3 m are excluded; taller ones count (R08). Others -> R18 (B).
        m = re.search(r"(stair|mechanical).*?(\d+(?:\.\d+)?)\s*m", str(roof.value), re.I)
        if m and float(m.group(2)) > 3.0:
            total, note = v + float(m.group(2)), f" (includes {m.group(1)} enclosure of {m.group(2)} m, above the 3 m exclusion)"
            ev.append(roof.evidence())
    r = _cmp(pkg, "R08", "Building height", total, float(pkg.zoning["max_height_m"]), "m", ev)
    r.message = r.message.replace("Building height:", "Building height" + note + ":", 1)
    return r


def _floors(pkg):
    n = _num(pkg.form.get("floors_above_ground"))
    ev = _doc_evidence(pkg, "application form")
    if n is None:
        raise Unreadable("floors_above_ground is missing on the application form", ev)
    return _cmp(pkg, "R09", "Floors above ground", n, float(pkg.zoning["max_floors"]), "", [ev])


def _coverage(tb, pkg):
    plot, pf = _plot_area(pkg)
    fp, ff = _read(pkg, DRAW, "ground-floor footprint (m2)")
    ev, parts = [ff.evidence(), pf.evidence()], [fp]
    ext = pkg.form["project_type"] == "villa extension"          # R17: existing + new together
    if ext:
        ex, ef = _read(pkg, DRAW, "existing footprint (m2)")
        parts.append(ex); ev.append(ef.evidence())
    cov = _calc(tb, f"({' + '.join(f'{p:g}' for p in parts)}) / {plot:g}", sum(parts) / plot)
    r = _cmp(pkg, "R10", "Plot coverage" + (" (existing + new, R17)" if ext else ""),
             cov, float(pkg.zoning["max_coverage"]), "", ev)
    r.observed = f"{cov:.4f} ({sum(parts):g} m2 / {plot:g} m2)"
    return r


def _far(tb, pkg):
    plot, pf = _plot_area(pkg)
    new_only = pkg.form["project_type"] == "villa extension"
    fs = _floor_fields(pkg, new_only=new_only)
    if not fs:
        raise Unreadable("no floor areas found in the drawings' area schedule", _doc_evidence(pkg, DRAW))
    vals, ev = [], [pf.evidence()]
    for f in fs:
        v = _num(f.value)
        if v is None:
            raise Unreadable(f"'{f.field}' is not readable as a number", f.evidence())
        vals.append(v); ev.append(f.evidence())
    if new_only:
        ex, ef = _read(pkg, DRAW, "existing building GFA (m2)")
        vals.append(ex); ev.append(ef.evidence())
    far = _calc(tb, f"({' + '.join(f'{v:g}' for v in vals)}) / {plot:g}", sum(vals) / plot)
    r = _cmp(pkg, "R11", "Floor area ratio" + (" (existing + new, R17)" if new_only else ""),
             far, float(pkg.zoning["max_far"]), "", ev)
    r.observed = f"{far:.4f} ({sum(vals):g} m2 / {plot:g} m2)"
    return r


def check_zoning(tb: Toolbox, pkg: Package) -> list[CheckResult]:
    """R05-R07 setbacks, R08 height (rooftop up to 3 m excluded), R09 floors, R10 coverage, R11 FAR,
    R17 (extensions: existing + new areas together). Missing/unreadable value -> ESCALATE, never a guess."""
    rules = {"R05": None, "R06": None, "R07": None, "R08": lambda: _height(pkg), "R09": lambda: _floors(pkg),
             "R10": lambda: _coverage(tb, pkg), "R11": lambda: _far(tb, pkg)}
    for rule, fn in _setbacks(pkg):
        rules[rule] = fn
    if pkg.form["project_type"] == "commercial fit-out":     # no site plan / title deed in a fit-out package
        return [_res(pkg, r, CheckStatus.NOT_APPLICABLE, msg="Not applicable to a commercial fit-out (no plot or building envelope).")
                for r in rules]
    out = []
    for rule, fn in rules.items():
        try:
            out.append(fn())
        except Unreadable as u:
            out.append(_res(pkg, rule, CheckStatus.ESCALATE, msg=f"Cannot decide: {u.msg}. Reported as unreadable, not guessed.",
                            ev=[u.evidence]))
    return out


def check_technical(tb: Toolbox, pkg: Package) -> list[CheckResult]:
    """R13 parking (round up, per zone rule), R14 fire exit width and 2-exit rule above load 50."""
    return []
