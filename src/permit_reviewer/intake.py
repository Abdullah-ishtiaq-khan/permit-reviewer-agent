"""Owner: B. Loads a package and checks documents/registers/ambiguous rules."""
from .schemas import Package, CheckResult, ProjectType, ExtractedField
from .tools import Toolbox


def load_package(tb: Toolbox, app_id: str) -> Package:
    """get_application + list_documents + parse_document for each doc + lookup_zoning + get_required_documents."""
    def ok(x):
        if isinstance(x, dict) and "error" in x:
            raise RuntimeError(x["error"])
        return x
    form = ok(tb.call("get_application", app_id=app_id))
    docs = ok(tb.call("list_documents", app_id=app_id))
    fields = []
    for d in docs:
        parsed = ok(tb.call("parse_document", doc_id=d["doc_id"]))
        for f in parsed["fields"]:
            fields.append(ExtractedField(doc_id=d["doc_id"], document_type=d["document_type"],
                                         page=int(f["page"]), field=f["field"], value=f["value"]))
    zoning = ok(tb.call("lookup_zoning", plot_id=form["plot_id"]))
    required = ok(tb.call("get_required_documents", project_type=form["project_type"]))
    return Package(app_id=app_id, form=form, documents=docs, fields=fields, zoning=zoning, required_documents=required)


def classify(pkg: Package) -> ProjectType:
    """From form['project_type']; used by the orchestrator to plan which rules apply."""
    return ProjectType(pkg.form["project_type"])


from datetime import date, datetime
import math
import re
from typing import Any, Optional

_NUM_RE = re.compile(r"^\s*([+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)\s*(m2|m²|m)?\s*$", re.I)
_SEP_DATE_RE = re.compile(r"^\s*(\d{1,4})[/\-.](\d{1,2})[/\-.](\d{1,4})(?:[T\s].*)?$")
_TXT_DATE_RE = re.compile(r"^\s*(\d{1,2})[\s\-]([A-Za-z]{3,9})[\s\-,]+(\d{4})\s*$")


def parse_number(val: Any, allow_zero: bool = True) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        v = float(val)
        return v if math.isfinite(v) and (v >= 0 if allow_zero else v > 0) else None
    t = str(val).strip()
    if not t or t.upper() in ("N/A", "NA", "NONE", "NULL", "ILLEGIBLE", "UNKNOWN", "-"):
        return None
    m = _NUM_RE.match(t)
    if not m:
        return None
    try:
        v = float(m.group(1).replace(",", ""))
    except ValueError:
        return None
    return v if math.isfinite(v) and (v >= 0 if allow_zero else v > 0) else None


def parse_date(val: Any) -> Optional[date]:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    t = str(val).strip()
    if not t or t.upper() in ("N/A", "NA", "NONE", "NULL", "ILLEGIBLE", "UNKNOWN", "-"):
        return None
    m = _SEP_DATE_RE.match(t)
    if m:
        a, b, c = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            if len(m.group(1)) == 4:
                return date(a, b, c)
            if len(m.group(3)) == 4:
                if a > 12 and b <= 12:
                    return date(c, b, a)
                if b > 12 and a <= 12:
                    return date(c, a, b)
                if a == b and 1 <= a <= 12:
                    return date(c, a, b)
                return None
        except ValueError:
            return None
    m2 = _TXT_DATE_RE.match(t)
    if m2:
        try:
            return datetime.strptime(f"{int(m2.group(1))} {m2.group(2)[:3].title()} {int(m2.group(3))}", "%d %b %Y").date()
        except ValueError:
            return None
    return None

from .schemas import CheckResult, CheckStatus, Evidence, MISSING_DOC_ID


def _res(pkg, rule, status, expected=None, observed=None, msg="", ev=None):
    return CheckResult(app_id=pkg.app_id, rule_id=rule, status=status, expected=expected,
                       observed=observed, message=msg, evidence=ev or [])


def _doc_ev(pkg: Package, doc_type: str) -> Evidence:
    d = next((d for d in pkg.documents if d["document_type"] == doc_type), None)
    return Evidence(doc_id=d["doc_id"], page=1) if d else Evidence(doc_id=MISSING_DOC_ID)


def _to_date(x):
    return parse_date(x)


def _r01(pkg: Package) -> CheckResult:
    have = {d["document_type"] for d in pkg.documents}
    missing = [r for r in pkg.required_documents if r not in have]
    ev = [Evidence(doc_id=MISSING_DOC_ID)]
    if not missing:
        return _res(pkg, "R01", CheckStatus.PASS, f"{len(pkg.required_documents)} required documents",
                    f"{len(have)} present", "All required documents are present.", ev)
    return _res(pkg, "R01", CheckStatus.FAIL, f"{len(pkg.required_documents)} required documents",
                f"missing: {', '.join(missing)}",
                f"Missing required document(s): {', '.join(missing)}.", ev)


def _r02(pkg: Package) -> CheckResult:
    sub = _to_date(pkg.form.get("submission_date"))
    if sub is None:
        return _res(pkg, "R02", CheckStatus.ESCALATE,
                    msg="Cannot verify document expiry: submission_date is missing or unreadable.",
                    ev=[_doc_ev(pkg, "application form")])
    expired, ev, checked = [], [], 0
    for d in pkg.documents:
        vu = d.get("valid_until")
        if vu is None or str(vu).strip() in ("", "None", "nan"):
            continue
        dt = _to_date(vu)
        if dt is None:
            return _res(pkg, "R02", CheckStatus.ESCALATE,
                        msg=f"Cannot verify expiry of {d['document_type']} ({d['doc_id']}): date {vu!r} unreadable.",
                        ev=[Evidence(doc_id=d["doc_id"], page=1)])
        checked += 1
        if dt < sub:
            expired.append(f"{d['document_type']} ({d['doc_id']}, expired {dt})")
            ev.append(Evidence(doc_id=d["doc_id"], page=1))
    if expired:
        return _res(pkg, "R02", CheckStatus.FAIL, f"all NOCs/licences valid on {sub}",
                    f"expired: {', '.join(expired)}",
                    f"Expired document(s) on submission date {sub}: {', '.join(expired)}.", ev)
    return _res(pkg, "R02", CheckStatus.PASS, f"valid on {sub}",
                f"{checked} dated document(s) valid",
                f"All {checked} dated NOC/licence document(s) are valid on {sub}.",
                [_doc_ev(pkg, "application form")])


def _r16(tb: Toolbox, pkg: Package) -> CheckResult:
    ptype = str(pkg.form.get("project_type") or "").lower()
    needs_contractor = ("fit-out" in ptype or "fitout" in ptype or "renovation" in ptype
                        or "contractor licence" in pkg.required_documents)
    f = pkg.get("contractor licence", "contractor licence number")
    form_lic = str(pkg.form.get("contractor_licence") or "").strip()
    lic = str(f.value).strip() if (f is not None and str(f.value).strip()) else form_lic

    if not needs_contractor and not lic:
        return _res(pkg, "R16", CheckStatus.NOT_APPLICABLE, "contractor not required for project type",
                    "not applicable", "Contractor licence not required for this project type.",
                    [_doc_ev(pkg, "application form")])

    ev = [f.evidence()] if f is not None else [_doc_ev(pkg, "contractor licence")]
    if not lic or lic == "None":
        return _res(pkg, "R16", CheckStatus.ESCALATE,
                    msg="Cannot verify contractor: contractor licence number is missing or unreadable.",
                    ev=ev)

    out = tb.call("lookup_contractor_licence", licence=lic)
    if not isinstance(out, dict) or "error" in out:
        return _res(pkg, "R16", CheckStatus.ESCALATE,
                    msg=f"Cannot verify contractor licence {lic}: register lookup failed.", ev=ev)
    if not out.get("found"):
        return _res(pkg, "R16", CheckStatus.FAIL, "licence in Contractor_Register", f"{lic} not found",
                    f"Contractor licence {lic} is not in the Contractor_Register.", ev)

    valid, sub = _to_date(out.get("valid_until")), _to_date(pkg.form.get("submission_date"))
    if valid is None or sub is None:
        return _res(pkg, "R16", CheckStatus.ESCALATE,
                    msg=f"Cannot verify expiry of contractor licence {lic}: date unreadable.", ev=ev)
    if valid < sub:
        return _res(pkg, "R16", CheckStatus.FAIL, f"valid on {sub}", f"expired {valid}",
                    f"Contractor licence {lic} expired on {valid}, before submission date {sub}.", ev)
    return _res(pkg, "R16", CheckStatus.PASS, f"valid on {sub}", f"valid until {valid}",
                f"Contractor licence {lic} is valid until {valid}.", ev)


def _norm_name(name: str) -> str:
    import re
    t = re.sub(r"\s+", " ", str(name or "").strip().lower())
    t = re.sub(r"^(mr|mrs|ms|miss|dr|eng|sheikh)\.?\s+", "", t)
    t = re.sub(r"\bal[-\s]+", "al ", t)
    return t.strip()


def _r04(pkg: Package) -> CheckResult:
    raw_app = str(pkg.form.get("applicant_name") or "").strip()
    if not raw_app or raw_app.upper() in ("ILLEGIBLE", "N/A", "NONE", "UNKNOWN"):
        return _res(pkg, "R04", CheckStatus.ESCALATE, msg="Cannot verify applicant authority: applicant_name missing or unreadable.", ev=[_doc_ev(pkg, "application form")])
    fit = "fit-out" in str(pkg.form.get("project_type") or "").lower()
    dt, fn = ("tenancy contract", "tenant") if fit else ("title deed", "registered owner")
    f = pkg.get(dt, fn)
    if f is None or not str(f.value).strip() or str(f.value).strip().upper() in ("ILLEGIBLE", "N/A", "NONE", "UNKNOWN"):
        return _res(pkg, "R04", CheckStatus.ESCALATE, msg=f"Cannot verify applicant authority: {fn} missing or unreadable on {dt}.", ev=[f.evidence() if f else _doc_ev(pkg, dt)])
    h = str(f.value).strip()
    if _norm_name(raw_app) == _norm_name(h):
        return _res(pkg, "R04", CheckStatus.PASS, f"applicant matches {fn}", f"{raw_app} == {h}", f"Applicant {raw_app} matches {fn} on {dt}.", [f.evidence()])
    auth = next((d for d in pkg.documents if d["document_type"] == "owner authorisation letter"), None)
    if auth:
        return _res(pkg, "R04", CheckStatus.PASS, "owner authorisation letter", auth["doc_id"], f"Supported by owner authorisation letter ({auth['doc_id']}).", [f.evidence(), Evidence(doc_id=auth["doc_id"], page=1)])
    return _res(pkg, "R04", CheckStatus.FAIL, f"applicant is {h} or has owner authorisation letter", f"{raw_app} != {h}", f"Applicant {raw_app} does not match {fn} ({h}) and no owner authorisation letter was submitted.", [f.evidence()])


def _r15(tb: Toolbox, pkg: Package) -> CheckResult:
    if "structural calculations" not in pkg.required_documents and not any(d["document_type"] == "structural calculations" for d in pkg.documents):
        return _res(pkg, "R15", CheckStatus.NOT_APPLICABLE, msg="Structural calculations not required.")
    f = pkg.get("structural calculations", "signed by engineer licence")
    if f is None or not str(f.value).strip():
        return _res(pkg, "R15", CheckStatus.ESCALATE, msg="Cannot decide: engineer licence number not found on structural calculations.", ev=[_doc_ev(pkg, "structural calculations")])
    ev, lic = [f.evidence()], str(f.value).strip()
    out = tb.call("lookup_engineer_licence", licence=lic)
    if not isinstance(out, dict) or "error" in out:
        return _res(pkg, "R15", CheckStatus.ESCALATE, msg=f"Cannot verify licence {lic}: register lookup failed.", ev=ev)
    if not out.get("found"):
        return _res(pkg, "R15", CheckStatus.FAIL, "licence in Engineer_Register", f"{lic} not found", f"Engineer licence {lic} is not in the Engineer_Register.", ev)
    if str(out.get("discipline", "")).lower() != "structural":
        return _res(pkg, "R15", CheckStatus.FAIL, "structural discipline", str(out.get("discipline")), f"Engineer licence {lic} is not a structural engineer licence.", ev)
    valid, sub = _to_date(out.get("valid_until")), _to_date(pkg.form.get("submission_date"))
    if valid is None or sub is None:
        return _res(pkg, "R15", CheckStatus.ESCALATE, msg=f"Cannot verify expiry of licence {lic}: date unreadable.", ev=ev)
    if valid < sub:
        return _res(pkg, "R15", CheckStatus.FAIL, f"valid on {sub}", f"expired {valid}", f"Engineer licence {lic} expired on {valid}, before {sub}.", ev)
    return _res(pkg, "R15", CheckStatus.PASS, f"valid on {sub}", f"valid until {valid}", f"Engineer licence {lic} is valid until {valid}.", ev)

def check_documents(tb: Toolbox, pkg: Package) -> list[CheckResult]:
    return [_r01(pkg), _r02(pkg), _r04(pkg), _r15(tb, pkg), _r16(tb, pkg)]
