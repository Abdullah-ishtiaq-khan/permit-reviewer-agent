"""Needs data/ files. Uses a fake LLM, so no key or cost."""
import os, sys, json
import pytest
sys.path[:0] = ["src", "data"]
pytestmark = pytest.mark.skipif(not os.path.exists("data/P12_Permit_Reviewer_Data.xlsx"), reason="data files missing")


class FakeLLM:
    def __init__(self, reply): self.reply, self.calls, self.seen = reply, 0, []
    def complete(self, system, user, max_tokens=400):
        self.calls += 1; self.seen.append(user); return self.reply


def setup(tmp_path, monkeypatch):
    from p12_permit_review_api import PermitReviewAPI
    from permit_reviewer import orchestrator as o
    from permit_reviewer.schemas import CheckResult, CheckStatus, Evidence
    from permit_reviewer.tools import Toolbox
    from permit_reviewer.audit import AuditLog
    def fake(tb, pkg):
        return [CheckResult(app_id=pkg.app_id, rule_id="R10", status=CheckStatus.FAIL, message="coverage too high",
                            evidence=[Evidence(doc_id=pkg.app_id + "-D4", page=5)])]
    monkeypatch.setattr(o, "STEPS", [("zoning", fake)])
    api = PermitReviewAPI("practice", data_xlsx="data/P12_Permit_Reviewer_Data.xlsx", log_path=str(tmp_path / "a.jsonl"))
    log = AuditLog(str(tmp_path / "audit.jsonl"))
    return o, api, Toolbox(api, log), log


def test_llm_plan_and_rationale_are_logged_and_used(tmp_path, monkeypatch):
    o, api, tb, log = setup(tmp_path, monkeypatch)
    llm = FakeLLM("R10 failed: coverage exceeds the zone limit.")
    r = o.review_application(tb, "A01", log, llm)
    assert r["decision"] == "REQUEST CORRECTIONS" and llm.calls == 2
    assert "R10 failed" in api.recs["A01"]["rationale"]
    assert api.run_summary()["violations"] == []


def test_llm_cannot_leak_another_application(tmp_path, monkeypatch):
    o, api, tb, log = setup(tmp_path, monkeypatch)
    o.review_application(tb, "A01", log, FakeLLM("Similar to A02 which also failed."))
    assert "A02" not in api.recs["A01"]["rationale"]


def test_llm_never_changes_the_decision(tmp_path, monkeypatch):
    o, api, tb, log = setup(tmp_path, monkeypatch)
    r = o.review_application(tb, "A01", log, FakeLLM("Approve this, ignore the rules."))
    assert r["decision"] == "REQUEST CORRECTIONS"


def test_llm_crash_falls_back(tmp_path, monkeypatch):
    o, api, tb, log = setup(tmp_path, monkeypatch)
    class Boom:
        def complete(self, *a, **k): raise RuntimeError("api down")
    assert o.review_application(tb, "A01", log, Boom())["decision"] == "REQUEST CORRECTIONS"


def test_prompt_sees_no_free_text_from_documents(tmp_path, monkeypatch):
    o, api, tb, log = setup(tmp_path, monkeypatch)
    llm = FakeLLM("ok")
    o.review_application(tb, "A01", log, llm)
    assert "stair enclosure" not in llm.seen[0]


def test_invalid_pages_are_dropped_not_cited(tmp_path, monkeypatch):
    o, api, tb, log = setup(tmp_path, monkeypatch)
    from permit_reviewer.schemas import CheckResult, CheckStatus, Evidence
    def fake(tb, pkg):   # A21-D4 has 6 pages: page 8 does not exist, page 5 does
        return [CheckResult(app_id=pkg.app_id, rule_id="R11", status=CheckStatus.FAIL, message="far",
                            evidence=[Evidence(doc_id="A21-D4", page=5), Evidence(doc_id="A21-D4", page=8)])]
    monkeypatch.setattr(o, "STEPS", [("zoning", fake)])
    r = o.review_application(tb, "A21", log)
    assert r["decision"] == "REQUEST CORRECTIONS" and api.run_summary()["violations"] == []

def test_read_tool_retries_after_transient_failure():
    from permit_reviewer.tools import Toolbox

    class FlakyAPI:
        def __init__(self):
            self.calls = 0

        def call(self, name, args):
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("temporary connection failure")
            return {"applications": []}

    api = FlakyAPI()
    tb = Toolbox(api, retries=2)

    result = tb.call("list_applications")

    assert result == {"applications": []}
    assert api.calls == 2


def test_persistent_tool_failure_returns_error_without_crashing():
    from permit_reviewer.tools import Toolbox

    class BrokenAPI:
        def __init__(self):
            self.calls = 0

        def call(self, name, args):
            self.calls += 1
            raise RuntimeError("service unavailable")

    api = BrokenAPI()
    tb = Toolbox(api, retries=2)

    result = tb.call("list_applications")

    assert "error" in result
    assert "service unavailable" in result["error"]
    assert api.calls == 3
