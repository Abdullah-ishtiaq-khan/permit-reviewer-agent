"""Needs data/ files. Run: pytest -q"""
import os, sys
import pytest
sys.path[:0] = ["src", "data"]
pytestmark = pytest.mark.skipif(not os.path.exists("data/P12_Permit_Reviewer_Data.xlsx"), reason="data files missing")


@pytest.fixture(scope="module")
def run():
    from p12_permit_review_api import PermitReviewAPI
    from permit_reviewer import intake, rules_engine
    from permit_reviewer.tools import Toolbox
    tb = Toolbox(PermitReviewAPI("practice", data_xlsx="data/P12_Permit_Reviewer_Data.xlsx"))
    def go(app_id):
        return {r.rule_id: r for r in rules_engine.check_zoning(tb, intake.load_package(tb, app_id))}
    return go


def test_height_breach(run):
    assert run("A01")["R08"].status.value == "fail"

def test_illegible_value_escalates_not_guessed(run):
    r = run("A25")["R07"]
    assert r.status.value == "escalate" and "ILLEGIBLE" in r.message

def test_extension_uses_existing_plus_new(run):
    assert run("A39")["R10"].status.value == "fail"

def test_fitout_not_applicable(run):
    assert run("A05")["R10"].status.value == "n/a"

def test_every_checked_rule_cites_evidence(run):
    for r in run("A02").values():
        assert r.status.value == "n/a" or r.evidence


def test_roof_room_counts_in_extension_far(run):
    # A21: roof room 973.4 m2 is in the area schedule and in the declared GFA
    assert run("A21")["R11"].status.value == "fail"
