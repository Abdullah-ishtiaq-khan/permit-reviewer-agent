
import pytest

from permit_reviewer.schemas import (
    Package,
    ExtractedField,
    CheckStatus,
    Evidence,
)

from permit_reviewer.rules_engine import (
    _parking,
    _fire_exits,
    _coverage,
    _plot_area,
    _far,
    _zone_limit,
    check_technical,
    check_zoning,
    Unreadable,
)


# --------------------------------------------------
# Test helpers
# --------------------------------------------------

def make_package(
    zone="C1",
    project_type="commercial fit-out",
    values=None,
):
    """Build a synthetic package with document evidence."""
    values = values or {}

    fields = [
        ExtractedField(
            doc_id="TEST-DRAW",
            document_type="architectural drawings",
            page=1,
            field=name,
            value=value,
        )
        for name, value in values.items()
    ]

    return Package(
        app_id="TEST-001",
        form={"project_type": project_type},
        documents=[
            {
                "doc_id": "TEST-DRAW",
                "document_type": "architectural drawings",
            }
        ],
        fields=fields,
        zoning={
            "zone": zone,
            "min_fire_exit_width_m": (
                1.2 if zone in ("C1", "I1") else 1.0
            ),
        },
        required_documents=[],
    )


class FakeToolbox:
    """Test-only calculator for trusted arithmetic expressions."""

    def call(self, name, **kwargs):
        assert name == "calculate"

        return {
            "result": eval(
                kwargs["expression"],
                {"__builtins__": {}},
            )
        }


# --------------------------------------------------
# R13 - Parking tests
# --------------------------------------------------

@pytest.mark.parametrize(
    "gfa,spaces,expected",
    [
        (150, 3, CheckStatus.PASS),
        (150.001, 3, CheckStatus.FAIL),
        (150.001, 4, CheckStatus.PASS),
        (200, 4, CheckStatus.PASS),
        (200.001, 4, CheckStatus.FAIL),
    ],
)
def test_commercial_parking_rounding(
    gfa, spaces, expected
):
    pkg = make_package(
        zone="C1",
        values={
            "parking spaces shown": spaces,
            "floor area - ground floor GFA (m2)": gfa,
        },
    )

    result = _parking(pkg)

    assert result.status == expected
    assert result.rule_id == "R13"
    assert result.evidence


# --------------------------------------------------
# R14 - Fire exit tests
# --------------------------------------------------

@pytest.mark.parametrize(
    "load,exits,expected",
    [
        (50, 1, CheckStatus.PASS),
        (51, 1, CheckStatus.FAIL),
        (51, 2, CheckStatus.PASS),
        (100, 2, CheckStatus.PASS),
    ],
)
def test_fire_exit_occupant_boundary(
    load, exits, expected
):
    pkg = make_package(
        zone="C1",
        values={
            "narrowest fire exit width (m)": "1.2 m",
            "fire exits": exits,
            "design occupant load": load,
        },
    )

    result = _fire_exits(pkg)

    assert result.status == expected
    assert result.rule_id == "R14"
    assert len(result.evidence) == 3


@pytest.mark.parametrize(
    "width,expected",
    [
        ("1.2 m", CheckStatus.PASS),
        ("1.199 m", CheckStatus.FAIL),
    ],
)
def test_fire_exit_width_boundary(width, expected):
    pkg = make_package(
        zone="C1",
        values={
            "narrowest fire exit width (m)": width,
            "fire exits": 2,
            "design occupant load": 51,
        },
    )

    assert _fire_exits(pkg).status == expected


# --------------------------------------------------
# Unknown zone tests
# --------------------------------------------------

def test_unknown_zone_escalates_parking():
    pkg = make_package(
        zone="UNKNOWN",
        values={"parking spaces shown": 4},
    )

    results = check_technical(None, pkg)

    parking = next(
        r for r in results if r.rule_id == "R13"
    )

    assert parking.status == CheckStatus.ESCALATE
    assert parking.evidence


# --------------------------------------------------
# R17 - Extension tests
# --------------------------------------------------

def test_missing_existing_extension_footprint():
    pkg = make_package(
        zone="R1",
        project_type="villa extension",
        values={
            "ground-floor footprint (m2)": 100,
            "plot area (m2)": 500,
        },
    )

    pkg.fields.append(
        ExtractedField(
            doc_id="TEST-DEED",
            document_type="title deed",
            page=1,
            field="plot area (m2)",
            value=500,
        )
    )

    with pytest.raises(Unreadable):
        _coverage(None, pkg)


# --------------------------------------------------
# R10 / R11 - Invalid plot area tests
# --------------------------------------------------

@pytest.mark.parametrize("area", [0, -100, "N/A"])
def test_invalid_plot_area_escalates(area):
    pkg = make_package(
        zone="R1",
        project_type="new villa",
        values={
            "ground-floor footprint (m2)": 100,
        },
    )

    pkg.fields.append(
        ExtractedField(
            doc_id="TEST-DEED",
            document_type="title deed",
            page=1,
            field="plot area (m2)",
            value=area,
        )
    )

    with pytest.raises(Unreadable):
        _plot_area(pkg)


def test_zero_plot_area_does_not_divide():
    pkg = make_package(
        zone="R1",
        project_type="new villa",
        values={
            "ground-floor footprint (m2)": 100,
            "floor area - ground floor (m2)": 150,
        },
    )

    pkg.fields.append(
        ExtractedField(
            doc_id="TEST-DEED",
            document_type="title deed",
            page=1,
            field="plot area (m2)",
            value=0,
        )
    )

    with pytest.raises(Unreadable):
        _far(None, pkg)


# --------------------------------------------------
# Invalid zoning limit tests
# --------------------------------------------------

@pytest.mark.parametrize(
    "raw",
    [
        None,
        "",
        "N/A",
        "unknown",
        -1,
        0,
        float("inf"),
    ],
)
def test_invalid_zoning_limits_escalate(raw):
    pkg = make_package(zone="R1")
    pkg.zoning["max_height_m"] = raw

    with pytest.raises(Unreadable):
        _zone_limit(
            pkg,
            "max_height_m",
            Evidence(doc_id="TEST-ZONE", page=1),
        )


def test_valid_zoning_limit():
    pkg = make_package(zone="R1")
    pkg.zoning["max_height_m"] = "12.0"

    assert _zone_limit(
        pkg,
        "max_height_m",
        Evidence(doc_id="TEST-ZONE", page=1),
    ) == 12.0


# --------------------------------------------------
# R05-R11 - Full zoning escalation tests
# --------------------------------------------------

@pytest.mark.parametrize(
    "key,rule",
    [
        ("min_front_setback_m", "R05"),
        ("min_side_setback_m", "R06"),
        ("min_rear_setback_m", "R07"),
        ("max_height_m", "R08"),
        ("max_floors", "R09"),
        ("max_coverage", "R10"),
        ("max_far", "R11"),
    ],
)
def test_missing_zoning_limit_escalates(key, rule):
    pkg = make_package(
        zone="R1",
        project_type="new villa",
        values={
            "front setback (m)": 4,
            "side setback (m) - minimum": 3,
            "rear setback (m)": 3,
            "building height to roof slab (m)": 12,
            "ground-floor footprint (m2)": 100,
            "floor area - ground floor (m2)": 150,
        },
    )

    pkg.form["floors_above_ground"] = 2

    pkg.fields.append(
        ExtractedField(
            doc_id="TEST-SITE",
            document_type="site plan",
            page=1,
            field="plot area (m2)",
            value=500,
        )
    )

    pkg.zoning.update({
        "min_front_setback_m": 4,
        "min_side_setback_m": 3,
        "min_rear_setback_m": 3,
        "max_height_m": 12,
        "max_floors": 2,
        "max_coverage": 0.55,
        "max_far": 1.1,
    })

    # Remove one zoning limit to test escalation.
    del pkg.zoning[key]

    results = check_zoning(FakeToolbox(), pkg)

    result = next(
        r for r in results if r.rule_id == rule
    )

    assert result.status == CheckStatus.ESCALATE
    assert result.evidence


@pytest.mark.parametrize(
    "existing,new,expected",
    [
        (150, 100, CheckStatus.PASS),
        (175, 100, CheckStatus.PASS),
        (200, 100, CheckStatus.FAIL),
    ],
)
def test_extension_combined_coverage(existing, new, expected):
    pkg = make_package(
        zone="R1",
        project_type="villa extension",
        values={
            "ground-floor footprint (m2)": new,
            "existing footprint (m2)": existing,
        },
    )

    pkg.fields.append(
        ExtractedField(
            doc_id="TEST-DEED",
            document_type="title deed",
            page=1,
            field="plot area (m2)",
            value=500,
        )
    )

    pkg.zoning["max_coverage"] = 0.55

    result = _coverage(FakeToolbox(), pkg)

    assert result.status == expected
    assert result.rule_id == "R10"
    assert len(result.evidence) == 3


def test_extension_combined_far_fails():
    pkg = make_package(
        zone="R1",
        project_type="villa extension",
        values={
            "floor area - ground floor (m2)": 200,
            "existing building GFA (m2)": 400,
        },
    )

    pkg.fields.append(
        ExtractedField(
            doc_id="TEST-DEED",
            document_type="title deed",
            page=1,
            field="plot area (m2)",
            value=500,
        )
    )

    pkg.zoning["max_far"] = 1.1

    result = _far(FakeToolbox(), pkg)

    assert result.status == CheckStatus.FAIL
    assert result.rule_id == "R11"
    assert len(result.evidence) == 3


@pytest.mark.parametrize(
    "value",
    [None, "", "N/A", "unknown", -10],
)
def test_invalid_existing_extension_footprint(value):
    pkg = make_package(
        zone="R1",
        project_type="villa extension",
        values={
            "ground-floor footprint (m2)": 100,
            "existing footprint (m2)": value,
        },
    )

    pkg.fields.append(
        ExtractedField(
            doc_id="TEST-DEED",
            document_type="title deed",
            page=1,
            field="plot area (m2)",
            value=500,
        )
    )

    pkg.zoning["max_coverage"] = 0.55

    results = check_zoning(FakeToolbox(), pkg)
    result = next(r for r in results if r.rule_id == "R10")

    assert result.status == CheckStatus.ESCALATE
    assert result.evidence


@pytest.mark.parametrize(
    "value",
    [None, "", "N/A", "unknown", -10],
)
def test_invalid_existing_extension_gfa(value):
    pkg = make_package(
        zone="R1",
        project_type="villa extension",
        values={
            "floor area - ground floor (m2)": 150,
            "existing building GFA (m2)": value,
        },
    )

    pkg.fields.append(
        ExtractedField(
            doc_id="TEST-DEED",
            document_type="title deed",
            page=1,
            field="plot area (m2)",
            value=500,
        )
    )

    pkg.zoning["max_far"] = 1.1

    results = check_zoning(FakeToolbox(), pkg)
    result = next(r for r in results if r.rule_id == "R11")

    assert result.status == CheckStatus.ESCALATE
    assert result.evidence


from permit_reviewer.rules_engine import _calc


class BrokenCalculator:
    def __init__(self, response=None, raises=False):
        self.response = response
        self.raises = raises

    def call(self, name, **kwargs):
        assert name == "calculate"
        if self.raises:
            raise RuntimeError("Calculator unavailable")
        return self.response


@pytest.mark.parametrize(
    "response",
    [
        {"result": "invalid"},
        {"result": None},
        {"result": float("nan")},
        {"result": float("inf")},
    ],
)
def test_calc_rejects_invalid_response(response):
    tb = BrokenCalculator(response=response)

    with pytest.raises(Unreadable):
        _calc(tb, "100 / 500", 0.2)


def test_calc_handles_tool_failure():
    tb = BrokenCalculator(raises=True)

    with pytest.raises(Unreadable):
        _calc(tb, "100 / 500", 0.2)


@pytest.mark.parametrize(
    "rule",
    ["R10", "R11"],
)
def test_calculator_failure_cites_real_document(rule):
    pkg = make_package(
        zone="R1",
        project_type="new villa",
        values={
            "ground-floor footprint (m2)": 100,
            "floor area - ground floor (m2)": 150,
        },
    )

    pkg.fields.append(
        ExtractedField(
            doc_id="TEST-DEED",
            document_type="title deed",
            page=2,
            field="plot area (m2)",
            value=500,
        )
    )

    pkg.zoning.update({
        "max_coverage": 0.55,
        "max_far": 1.1,
    })

    results = check_zoning(
        BrokenCalculator(raises=True),
        pkg,
    )

    result = next(
        r for r in results if r.rule_id == rule
    )

    assert result.status == CheckStatus.ESCALATE
    assert result.evidence
    assert result.evidence[0].doc_id == "TEST-DEED"
    assert result.evidence[0].page == 2
