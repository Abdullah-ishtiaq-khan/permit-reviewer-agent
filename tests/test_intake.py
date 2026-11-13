import sys
sys.path[:0] = ["src", "data"]
from permit_reviewer.schemas import Package, ExtractedField, CheckStatus
from permit_reviewer.intake import check_documents


class FakeTB:
    def __init__(self, eng=None, con=None):
        self.eng, self.con = eng or {}, con or {}
    def call(self, name, **kw):
        if name == "lookup_engineer_licence": return self.eng.get(kw["licence"], {"found": False})
        if name == "lookup_contractor_licence": return self.con.get(kw["licence"], {"found": False})
        return {"error": "unknown"}


def _pkg(**overrides):
    form = {"project_type": "new villa", "plot_id": "P1", "applicant_name": "Ali Al Mansoori", "submission_date": "2026-09-10"}
    docs = [
        {"doc_id": "D1", "document_type": "application form", "pages": 1, "valid_until": None},
        {"doc_id": "D2", "document_type": "title deed", "pages": 1, "valid_until": None},
        {"doc_id": "D3", "document_type": "structural calculations", "pages": 5, "valid_until": None},
        {"doc_id": "D4", "document_type": "civil defence NOC", "pages": 1, "valid_until": "2026-09-10"},
    ]
    fields = [
        ExtractedField(doc_id="D2", document_type="title deed", page=1, field="registered owner", value="Ali Al Mansoori"),
        ExtractedField(doc_id="D3", document_type="structural calculations", page=2, field="signed by engineer licence", value="ENG-1"),
    ]
    req = ["application form", "title deed", "structural calculations", "civil defence NOC"]
    data = dict(app_id="T01", form=form, documents=docs, fields=fields, zoning={}, required_documents=req)
    data.update(overrides)
    return Package(**data)


def test_r01_r02_boundary_and_pass():
    tb = FakeTB(eng={"ENG-1": {"found": True, "discipline": "structural", "valid_until": "2026-09-10"}})
    res = {r.rule_id: r for r in check_documents(tb, _pkg())}
    assert res["R01"].status == CheckStatus.PASS
    assert res["R02"].status == CheckStatus.PASS   # expires ON submission date -> valid
    assert res["R15"].status == CheckStatus.PASS   # expires ON submission date -> valid
def test_r02_expired_by_one_day_and_blank_date():
    tb = FakeTB(eng={"ENG-1": {"found": True, "discipline": "structural", "valid_until": "2026-09-09"}})
    p = _pkg()
    p.documents[3]["valid_until"] = "2026-09-09"
    res = {r.rule_id: r for r in check_documents(tb, p)}
    assert res["R02"].status == CheckStatus.FAIL
    assert res["R15"].status == CheckStatus.FAIL
    p2 = _pkg()
    p2.form["submission_date"] = ""
    assert {r.rule_id: r for r in check_documents(tb, p2)}["R02"].status == CheckStatus.ESCALATE


def test_r04_name_variations_and_missing():
    tb = FakeTB(eng={"ENG-1": {"found": True, "discipline": "structural", "valid_until": "2027-01-01"}})
    p = _pkg()
    p.form["applicant_name"] = "  MR. ALI   AL-MANSOORI "
    assert {r.rule_id: r for r in check_documents(tb, p)}["R04"].status == CheckStatus.PASS
    p.form["applicant_name"] = "ILLEGIBLE"
    assert {r.rule_id: r for r in check_documents(tb, p)}["R04"].status == CheckStatus.ESCALATE


def test_r15_wrong_discipline_and_r16_unregistered():
    tb = FakeTB(eng={"ENG-1": {"found": True, "discipline": "electrical", "valid_until": "2027-01-01"}}, con={})
    p = _pkg()
    p.form["project_type"] = "commercial fit-out"
    p.form["contractor_licence"] = "CON-999"
    res = {r.rule_id: r for r in check_documents(tb, p)}
    assert res["R15"].status == CheckStatus.FAIL
    assert res["R16"].status == CheckStatus.FAIL


def test_date_normalization_reference_and_unambiguous():
    from datetime import date
    from permit_reviewer.intake import parse_date
    assert parse_date("2026/09/11") == date(2026, 9, 11)   # reference YYYY/MM/DD
    assert parse_date("25/09/2026") == date(2026, 9, 25)   # unambiguous DD/MM/YYYY
    assert parse_date("09/25/2026") == date(2026, 9, 25)   # unambiguous MM/DD/YYYY
    assert parse_date("11 Sep 2026") == date(2026, 9, 11)
    assert parse_date("05/06/2026") is None                # ambiguous -> escalate
