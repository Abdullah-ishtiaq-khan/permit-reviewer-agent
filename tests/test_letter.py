import sys
sys.path[:0] = ["src"]
from permit_reviewer.schemas import Action, Decision, Evidence, Finding, Recommendation
from permit_reviewer.letter import draft_letter


def test_letter_contains_only_own_findings():
    f1 = Finding(app_id="A16", rule_id="R02", finding="Expired NOC", action=Action.CORRECT, evidence=[Evidence(doc_id="A16-D7", page=1)])
    rec = Recommendation(app_id="A16", decision=Decision.REQUEST_CORRECTIONS, confidence=0.9, rationale="1 finding", findings=[f1])
    txt = draft_letter(rec)
    assert "A16" in txt and "R02" in txt and "A16-D7" in txt and "p.1" in txt
    assert "A01" not in txt and "A23" not in txt
