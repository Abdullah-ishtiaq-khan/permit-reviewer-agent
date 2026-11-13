import sys
sys.path[:0] = ["src", "data"]
from permit_reviewer.schemas import Package, ExtractedField, CheckStatus
from permit_reviewer.consistency import check_consistency, check_ambiguous


class CalcTB:
    def call(self, name, **kw):
        return {"result": eval(kw["expression"])} if name == "calculate" else {}


def _pkg(roof=None, canopy=None, deed_area=1000.0, site_area=1000.0, gfa_decl=300.0, height=10.5):
    docs = [
        {"doc_id": "D1", "document_type": "application form", "pages": 1},
        {"doc_id": "D2", "document_type": "title deed", "pages": 1},
        {"doc_id": "D3", "document_type": "site plan", "pages": 1},
        {"doc_id": "D4", "document_type": "architectural drawings", "pages": 4},
    ]
    fields = [
        ExtractedField(doc_id="D2", document_type="title deed", page=1, field="plot area (m2)", value=deed_area),
        ExtractedField(doc_id="D3", document_type="site plan", page=1, field="plot area (m2)", value=site_area),
        ExtractedField(doc_id="D4", document_type="architectural drawings", page=2, field="ground-floor footprint (m2)", value=480.0),
        ExtractedField(doc_id="D4", document_type="architectural drawings", page=2, field="floor area - Ground (m2)", value=300.0),
        ExtractedField(doc_id="D4", document_type="architectural drawings", page=3, field="building height to roof slab (m)", value=height),
    ]
    if roof is not None:
        fields.append(ExtractedField(doc_id="D4", document_type="architectural drawings", page=3, field="rooftop structure", value=roof))
    if canopy is not None:
        fields.append(ExtractedField(doc_id="D3", document_type="site plan", page=1, field="parking shade canopy", value=canopy))
    return Package(app_id="T02", form={"project_type": "new villa", "declared_total_gfa_m2": gfa_decl},
                   documents=docs, fields=fields, zoning={"max_height_m": 12.0, "max_coverage": 0.50, "max_far": 1.2}, required_documents=[])


def test_r03_and_r12():
    res = {r.rule_id: r for r in check_consistency(CalcTB(), _pkg(deed_area=1000, site_area=1005, gfa_decl=300))}
    assert res["R03"].status == CheckStatus.PASS
    assert res["R12"].status == CheckStatus.PASS
    # Plot diff flips R10 coverage (480/1000=0.48 <= 0.50 vs 480/900=0.533 > 0.50) -> ESCALATE
    assert {r.rule_id: r for r in check_consistency(CalcTB(), _pkg(deed_area=900, site_area=1000))}["R03"].status == CheckStatus.ESCALATE
    # GFA mismatch -> FAIL
    assert {r.rule_id: r for r in check_consistency(CalcTB(), _pkg(gfa_decl=250))}["R12"].status == CheckStatus.FAIL


def test_r18_hidden_wordings():
    assert {r.rule_id: r for r in check_ambiguous(CalcTB(), _pkg(roof="stair enclosure 3.4 m", height=10.5))}["R18"].status == CheckStatus.PASS
    assert {r.rule_id: r for r in check_ambiguous(CalcTB(), _pkg(roof="solarium 2.2 m", height=10.5))}["R18"].status == CheckStatus.ESCALATE
    assert {r.rule_id: r for r in check_ambiguous(CalcTB(), _pkg(roof="pergola 1.2 m", height=10.5))}["R18"].status == CheckStatus.PASS
    assert {r.rule_id: r for r in check_ambiguous(CalcTB(), _pkg(roof="ILLEGIBLE"))}["R18"].status == CheckStatus.ESCALATE


def test_r19_hidden_wordings():
    assert {r.rule_id: r for r in check_ambiguous(CalcTB(), _pkg(canopy="canopy open on two sides 50 m2"))}["R19"].status == CheckStatus.PASS
    assert {r.rule_id: r for r in check_ambiguous(CalcTB(), _pkg(canopy="canopy open on one side 40 m2"))}["R19"].status == CheckStatus.ESCALATE
    assert {r.rule_id: r for r in check_ambiguous(CalcTB(), _pkg(canopy="partially enclosed 10 m2"))}["R19"].status == CheckStatus.PASS
    assert {r.rule_id: r for r in check_ambiguous(CalcTB(), _pkg(canopy="ILLEGIBLE"))}["R19"].status == CheckStatus.ESCALATE


def test_number_and_unit_normalization_preserves_raw_evidence():
    from permit_reviewer.intake import parse_number
    assert parse_number("1,130.3") == 1130.3
    assert parse_number("450 m2") == 450.0
    assert parse_number("3.5 m") == 3.5
    assert parse_number("450 ft2") is None       # unknown unit -> escalate
    p = _pkg(deed_area="1,130.3 m2", site_area="1130.3", gfa_decl="300")
    res = {r.rule_id: r for r in check_consistency(CalcTB(), p)}
    assert res["R03"].status == CheckStatus.PASS
    assert p.get("title deed", "plot area (m2)").value == "1,130.3 m2"
