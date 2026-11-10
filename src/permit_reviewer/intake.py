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


def check_documents(tb: Toolbox, pkg: Package) -> list[CheckResult]:
    """R01 completeness, R02 NOC/licence validity, R04 applicant authority,
    R15 structural engineer, R16 contractor (use lookup_*_licence)."""
    return []
