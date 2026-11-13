
import pytest

from permit_reviewer.rules_engine import _cmp
from permit_reviewer.schemas import (
    Package,
    Evidence,
    CheckStatus,
)


@pytest.fixture
def pkg():
    return Package(
        app_id="TEST-BOUNDARY",
        form={},
        documents=[],
        fields=[],
        zoning={},
        required_documents=[],
    )


@pytest.mark.parametrize(
    "rule,value,limit,op,expected",
    [
        ("R05", 4.000, 4.0, ">=", CheckStatus.PASS),
        ("R05", 3.999, 4.0, ">=", CheckStatus.FAIL),
        ("R08", 12.000, 12.0, "<=", CheckStatus.PASS),
        ("R08", 12.001, 12.0, "<=", CheckStatus.FAIL),
        ("R10", 0.550, 0.55, "<=", CheckStatus.PASS),
        ("R10", 0.551, 0.55, "<=", CheckStatus.FAIL),
        ("R11", 1.100, 1.10, "<=", CheckStatus.PASS),
        ("R11", 1.101, 1.10, "<=", CheckStatus.FAIL),
    ],
)
def test_boundary_comparisons(
    pkg, rule, value, limit, op, expected
):
    result = _cmp(
        pkg=pkg,
        rule=rule,
        label="Boundary test",
        value=value,
        limit=limit,
        unit="",
        ev=[Evidence(doc_id="TEST-DOC", page=1)],
        op=op,
    )

    assert result.status == expected
    assert result.rule_id == rule
    assert result.evidence[0].doc_id == "TEST-DOC"
    assert result.evidence[0].page == 1
