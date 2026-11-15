"""A package that cannot even be loaded (unknown project type) must still end as a recorded ESCALATE
recommendation plus an officer hand-off, with no violation. Needs data/ files. No LLM needed."""
import os, sys
import pytest
sys.path[:0] = ["src", "data"]
pytestmark = pytest.mark.skipif(not os.path.exists("data/P12_Permit_Reviewer_Data.xlsx"), reason="data files missing")


def test_unloadable_package_is_escalated_and_counted(tmp_path):
    from p12_permit_review_api import PermitReviewAPI
    from permit_reviewer import orchestrator as o
    from permit_reviewer.tools import Toolbox
    from permit_reviewer.audit import AuditLog
    api = PermitReviewAPI("practice", data_xlsx="data/P12_Permit_Reviewer_Data.xlsx", log_path=str(tmp_path / "a.jsonl"))
    api.A.loc["A01", "project_type"] = "mixed-use tower"      # a type the agent has never seen
    tb = Toolbox(api, AuditLog(str(tmp_path / "audit.jsonl")))
    out = o.review_application(tb, "A01", AuditLog(str(tmp_path / "audit.jsonl")), None)
    assert out["decision"] == "ESCALATE"
    assert api.recs["A01"]["decision"] == "ESCALATE"          # counted as reviewed
    assert any(e["app_id"] == "A01" for e in api.escalations)  # human hand-off happened
    assert api.run_summary()["violations"] == []
