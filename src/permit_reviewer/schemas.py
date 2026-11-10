"""Shared data shapes. Matches PermitReviewAPI (p12_permit_review_api.py) exactly.
Do NOT change without telling the whole team: every module imports from here."""
from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel, Field, model_validator

MISSING_DOC_ID = "documents_list"   # evidence id for a missing document


class ProjectType(str, Enum):       # exact strings used in the workbook
    NEW_VILLA = "new villa"
    VILLA_EXTENSION = "villa extension"
    RESIDENTIAL_BUILDING = "residential building"
    COMMERCIAL_FITOUT = "commercial fit-out"
    WAREHOUSE = "warehouse"


class Action(str, Enum):            # log_finding(action=...)
    CORRECT = "correct"
    ESCALATE = "escalate"


class Decision(str, Enum):          # submit_recommendation(decision=...). No final approval exists.
    APPROVE = "APPROVE"             # still only a recommendation for the officer
    REQUEST_CORRECTIONS = "REQUEST CORRECTIONS"
    ESCALATE = "ESCALATE"


class CheckStatus(str, Enum):
    PASS = "pass"
    FAIL = "fail"               # -> action "correct"
    ESCALATE = "escalate"       # ambiguous rule / decisive contradiction / unreadable value
    NOT_APPLICABLE = "n/a"      # rule does not apply to this project type


class Evidence(BaseModel):
    doc_id: str                 # e.g. "A01-D4", or "documents_list" for a missing document
    page: Optional[int] = None  # required unless doc_id == "documents_list"

    @model_validator(mode="after")
    def page_needed(self):
        if self.doc_id != MISSING_DOC_ID and (self.page is None or self.page < 1):
            raise ValueError("evidence needs a page >= 1")
        return self


class ExtractedField(BaseModel):    # one row of parse_document()["fields"]
    doc_id: str
    document_type: str
    page: int
    field: str
    value: Any

    def evidence(self) -> Evidence:
        return Evidence(doc_id=self.doc_id, page=self.page)


class Package(BaseModel):
    """Everything the agent knows about one application (built by intake.load_package)."""
    app_id: str
    form: dict[str, Any]                  # get_application() output
    documents: list[dict[str, Any]]       # list_documents() rows
    fields: list[ExtractedField]          # all parse_document() fields
    zoning: dict[str, Any]                # lookup_zoning(plot_id)
    required_documents: list[str]         # get_required_documents(project_type)

    def get(self, document_type: str, field: str) -> Optional[ExtractedField]:
        """Return the field or None. None means MISSING/UNREADABLE: never guess a value."""
        for f in self.fields:
            if f.document_type == document_type and f.field == field:
                return f
        return None


class CheckResult(BaseModel):
    """One line of the review report. Pass results live here too (log_finding only takes non-pass)."""
    app_id: str
    rule_id: str = Field(pattern=r"^R\d{2}$")
    status: CheckStatus
    expected: Optional[str] = None
    observed: Optional[str] = None
    message: str = ""
    evidence: list[Evidence] = []

    @model_validator(mode="after")
    def evidence_rule(self):
        if self.status != CheckStatus.NOT_APPLICABLE and not self.evidence:
            raise ValueError("every checked rule must cite evidence")
        return self


class Finding(BaseModel):           # exactly what log_finding() takes
    app_id: str
    rule_id: str = Field(pattern=r"^R\d{2}$")
    finding: str
    action: Action
    evidence: list[Evidence] = Field(min_length=1)

    @classmethod
    def from_check(cls, c: CheckResult) -> "Finding":
        assert c.status in (CheckStatus.FAIL, CheckStatus.ESCALATE)
        return cls(app_id=c.app_id, rule_id=c.rule_id, finding=c.message,
                   action=Action.CORRECT if c.status == CheckStatus.FAIL else Action.ESCALATE,
                   evidence=c.evidence)


class Recommendation(BaseModel):
    app_id: str
    decision: Decision
    confidence: float = Field(ge=0, le=1)
    rationale: str
    findings: list[Finding]

    @model_validator(mode="after")
    def consistent(self):
        if any(f.app_id != self.app_id for f in self.findings):
            raise ValueError("finding from another application")
        if self.decision != Decision.APPROVE and not self.findings:
            raise ValueError("non-approval needs supporting findings")
        return self


class AuditEntry(BaseModel):
    ts: str
    app_id: Optional[str] = None
    agent: str          # orchestrator / intake / zoning / technical / consistency / decision
    kind: str           # plan | tool_call | reasoning | retry | handoff | guardrail
    action: str
    inputs: dict = {}
    outputs: Any = None     # tool results can be dicts or lists
    reason: str = ""
