"""Owner: C. Pure Python numeric checks. No LLM. Limits come from the zoning table (pkg.zoning), never hard-coded.

check_zoning is DONE (R05-R11 + R17). C still owns check_technical (R13 parking, R14 fire exits)."""
import re
import math
from .intake import parse_number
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



def _num(x, unit=None, allow_zero=True):
    """
    Read numeric values safely.

    unit:
        None   = accept supported units
        "m"    = metres only
        "m2"   = square metres only
        ""     = no unit (counts or ratios)
    """
    value = parse_number(x, allow_zero=allow_zero)

    if value is None:
        return None

    if unit is not None and isinstance(x, str):
        text = x.strip().lower()
        match = re.fullmatch(
            r"([+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)"
            r"\s*(m2|m²|m)?",
            text,
        )

        if match is None:
            return None

        actual_unit = match.group(2) or ""
        actual_unit = actual_unit.replace("m²", "m2")

        if actual_unit and actual_unit != unit:
            return None

    return value


def _read(pkg: Package, doc_type: str, field: str):
    f = pkg.get(doc_type, field)
    if f is None:
        raise Unreadable(f"'{field}' not found in {doc_type}", _doc_evidence(pkg, doc_type))
    
    if "(m2)" in field or "(m²)" in field:
        expected_unit = "m2"
    elif "(m)" in field:
        expected_unit = "m"
    elif field in (
        "parking spaces shown",
        "fire exits",
        "design occupant load",
    ):
        expected_unit = ""
    else:
        expected_unit = None

    v = _num(f.value, unit=expected_unit)

    if v is None:
        raise Unreadable(f"'{field}' in {doc_type} is not readable as a number ({f.value!r})", f.evidence())
    return v, f




def _calc(
    tb: Toolbox,
    expr: str,
    fallback: float,
    evidence: Evidence | None = None,
) -> float:
    """Calculate safely and cite the source document on failure."""
    source = evidence or Evidence(doc_id="documents_list")

    try:
        out = tb.call("calculate", expression=expr)
    except Exception as exc:
        raise Unreadable(
            f"calculator tool failed: {exc}",
            source,
        ) from exc

    if not isinstance(out, dict) or "result" not in out:
        raise Unreadable(
            "calculator returned no result",
            source,
        )

    try:
        value = float(out["result"])
    except (TypeError, ValueError, OverflowError) as exc:
        raise Unreadable(
            "calculator returned an invalid number",
            source,
        ) from exc

    if not math.isfinite(value):
        raise Unreadable(
            "calculator returned a non-finite number",
            source,
        )

    return value


def _floor_fields(pkg: Package) -> list[ExtractedField]:
    """Every floor area in the drawings' area schedule (new floors, roof rooms, mezzanines...). Same set R12 sums."""
    return [f for f in pkg.fields if f.document_type == DRAW and f.field.startswith("floor area - ")]



def _plot_area(pkg: Package):
    """Use the title deed as the legal plot-area reference."""
    for dt in (DEED, SITE):
        if pkg.get(dt, "plot area (m2)") is not None:
            area, field = _read(pkg, dt, "plot area (m2)")

            if not math.isfinite(area) or area <= 0:
                raise Unreadable(
                    "plot area must be greater than zero",
                    field.evidence(),
                )

            return area, field

    raise Unreadable(
        "plot area not found on the title deed or site plan",
        _doc_evidence(pkg, DEED),
    )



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


def _zone_limit(pkg, key, evidence, positive=True):
    """Read a zoning limit without guessing missing values."""
    raw = pkg.zoning.get(key)
    value = _num(raw)

    if value is None or not math.isfinite(value):
        raise Unreadable(
            f"zoning limit '{key}' is missing or invalid",
            evidence,
        )

    if positive and value <= 0:
        raise Unreadable(
            f"zoning limit '{key}' must be positive",
            evidence,
        )

    return value


def _setbacks(pkg):
    z, out = pkg.zoning, []
    for rule, label, field, key in [("R05", "Front setback", "front setback (m)", "min_front_setback_m"),
                                    ("R06", "Side setback (minimum)", "side setback (m) - minimum", "min_side_setback_m"),
                                    ("R07", "Rear setback", "rear setback (m)", "min_rear_setback_m")]:
        out.append((rule, lambda r=rule, l=label, fl=field, k=key: (lambda v, f: _cmp(pkg, r, l, v, _zone_limit(pkg, k, _doc_evidence(pkg, SITE)), "m", [f.evidence()], ">="))(*_read(pkg, SITE, fl))))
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
    r = _cmp(pkg, "R08", "Building height", total, _zone_limit(pkg, "max_height_m", f.evidence()), "m", ev)
    r.message = r.message.replace("Building height:", "Building height" + note + ":", 1)
    return r


def _floors(pkg):
    n = _num(pkg.form.get("floors_above_ground"))
    ev = _doc_evidence(pkg, "application form")
    if n is None:
        raise Unreadable("floors_above_ground is missing on the application form", ev)
    return _cmp(pkg, "R09", "Floors above ground", n, 	_zone_limit(pkg, "max_floors", ev), "", [ev])


def _coverage(tb, pkg):
    plot, pf = _plot_area(pkg)
    fp, ff = _read(pkg, DRAW, "ground-floor footprint (m2)")
    ev, parts = [ff.evidence(), pf.evidence()], [fp]
    ext = pkg.form["project_type"] == "villa extension"          # R17: existing + new together
    if ext:
        ex, ef = _read(pkg, DRAW, "existing footprint (m2)")
        parts.append(ex); ev.append(ef.evidence())
    cov = _calc(
        tb,
        f"({' + '.join(f'{p:g}' for p in parts)}) / {plot:g}",
        sum(parts) / plot,
        evidence=pf.evidence(),
    )
    r = _cmp(pkg, "R10", "Plot coverage" + (" (existing + new, R17)" if ext else ""),
             cov, _zone_limit(pkg, "max_coverage", pf.evidence()), "", ev)
    r.observed = f"{cov:.4f} ({sum(parts):g} m2 / {plot:g} m2)"
    return r


def _far(tb, pkg):
    plot, pf = _plot_area(pkg)
    new_only = pkg.form["project_type"] == "villa extension"
    fs = _floor_fields(pkg)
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
    far = _calc(
        tb,
        f"({' + '.join(f'{v:g}' for v in vals)}) / {plot:g}",
        sum(vals) / plot,
        evidence=pf.evidence(),
    )
    r = _cmp(pkg, "R11", "Floor area ratio" + (" (existing + new, R17)" if new_only else ""),
             far, 	_zone_limit(pkg, "max_far", pf.evidence()), "", ev)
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


def _required_numeric(pkg: Package, field: str):
    """Read an exact drawing field; missing or unreadable data requires escalation."""
    return _read(pkg, DRAW, field)


def _whole(value, field, evidence):
    import math
    if not math.isfinite(value) or value < 0 or not value.is_integer():
        raise Unreadable(f"{field} must be a non-negative whole number", evidence)
    return int(value)


def _gfa_from_drawings(pkg: Package):
    """R13: sum the documented area schedule, including existing GFA for extensions."""
    extension = pkg.form.get("project_type") == "villa extension"
    fields = _floor_fields(pkg)
    if not fields:
        raise Unreadable("floor area schedule missing in drawings", _doc_evidence(pkg, DRAW))
    values, evidence = [], []
    for f in fields:
        v = _num(f.value)
        if v is None or not __import__('math').isfinite(v) or v < 0:
            raise Unreadable(f"invalid floor area: {f.field}", f.evidence())
        values.append(v)
        evidence.append(f.evidence())
    if extension:
        v, f = _read(pkg, DRAW, "existing building GFA (m2)")
        if not __import__('math').isfinite(v) or v < 0:
            raise Unreadable("invalid existing building GFA", f.evidence())
        values.append(v)
        evidence.append(f.evidence())
    return sum(values), evidence


def _parking(pkg: Package) -> CheckResult:
    """R13 exactly as written in the supplied workbook's Rulebook sheet."""
    import math
    provided, pf = _required_numeric(pkg, "parking spaces shown")
    provided = _whole(provided, "parking spaces shown", pf.evidence())
    zone = pkg.zoning.get("zone")
    evidence = [pf.evidence()]
    if zone == "R1":
        required = 2
        basis = "2 spaces per villa"
    elif zone == "R2":
        units = _num(pkg.form.get("residential_units"))
        form_evidence = _doc_evidence(pkg, "application form")
        if units is None:
            raise Unreadable("residential_units missing from application form", form_evidence)
        required = _whole(units, "residential_units", form_evidence)
        evidence.append(form_evidence)
        basis = "1 space per residential unit"
    elif zone in ("C1", "I1"):
        area_per_space = {"C1": 50, "I1": 200}[zone]
        gfa, gfa_evidence = _gfa_from_drawings(pkg)
        evidence.extend(gfa_evidence)
        required = math.ceil(gfa / area_per_space)
        basis = f"ceil({gfa:g} m2 GFA / {area_per_space} m2 per space)"
    else:
        raise Unreadable(f"unknown or missing zone {zone!r}", pf.evidence())
    result = _cmp(pkg, "R13", "Parking", provided, required, "spaces", evidence, ">=")
    result.message += f" Calculation: {basis}."
    return result


def _fire_exits(pkg: Package) -> CheckResult:
    """R14: zoning width, and at least two exits only when load is above 50."""
    import math
    width, wf = _required_numeric(pkg, "narrowest fire exit width (m)")
    count, cf = _required_numeric(pkg, "fire exits")
    load, lf = _required_numeric(pkg, "design occupant load")
    evidence = [wf.evidence(), cf.evidence(), lf.evidence()]
    if not math.isfinite(width) or width <= 0:
        raise Unreadable("fire exit width is invalid", wf.evidence())
    count = _whole(count, "fire exits", cf.evidence())
    load = _whole(load, "design occupant load", lf.evidence())
    minimum = _num(pkg.zoning.get("min_fire_exit_width_m"))
    if minimum is None or not math.isfinite(minimum) or minimum <= 0:
        raise Unreadable("zoning fire-exit width is missing or invalid", wf.evidence())
    required_exits = 2 if load > 50 else 1
    ok = width + EPS >= minimum and count >= required_exits
    return _res(pkg, "R14", CheckStatus.PASS if ok else CheckStatus.FAIL,
                expected=f"width >= {minimum:g} m; exits >= {required_exits} (load {load})",
                observed=f"narrowest width {width:g} m; exits {count}",
                msg=f"R14: narrowest exit width {width:g} m vs required {minimum:g} m; "
                    f"{count} exits vs required {required_exits} for occupant load {load}. "
                    + ("Compliant." if ok else "Correction required."),
                ev=evidence)


def check_technical(tb: Toolbox, pkg: Package) -> list[CheckResult]:
    """R13 parking and R14 fire exits; never guess an absent measurement."""
    results = []
    for rule, check in (("R13", _parking), ("R14", _fire_exits)):
        try:
            results.append(check(pkg))
        except Unreadable as exc:
            results.append(_res(pkg, rule, CheckStatus.ESCALATE,
                                msg=f"Cannot decide: {exc.msg}. Human review required; no value guessed.",
                                ev=[exc.evidence]))
    return results
