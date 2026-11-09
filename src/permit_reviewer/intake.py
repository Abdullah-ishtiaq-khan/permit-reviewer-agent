"""Owner: B. Loads a package and checks documents/registers/ambiguous rules."""
from .schemas import Package, CheckResult, ProjectType
from .tools import Toolbox


def load_package(tb: Toolbox, app_id: str) -> Package:
    """get_application + list_documents + parse_document for each doc + lookup_zoning + get_required_documents."""
    raise NotImplementedError


def classify(pkg: Package) -> ProjectType:
    """From form['project_type']; used by the orchestrator to plan which rules apply."""
    raise NotImplementedError


def check_documents(tb: Toolbox, pkg: Package) -> list[CheckResult]:
    """R01 completeness, R02 NOC/licence validity, R04 applicant authority,
    R15 structural engineer, R16 contractor (use lookup_*_licence)."""
    return []
