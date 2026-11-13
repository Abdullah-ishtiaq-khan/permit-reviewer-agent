import pytest

from permit_reviewer.rules_engine import _num


@pytest.mark.parametrize(
    "raw, unit, expected",
    [
        ("12.5 m", "m", 12.5),
        ("1,130.3", "m2", 1130.3),
        (" 4 ", "", 4.0),
        ("4.0 m2", "m2", 4.0),
        ("4.0 m²", "m2", 4.0),
        ("0 m", "m", 0.0),
    ],
)
def test_valid_numbers(raw, unit, expected):
    assert _num(raw, unit=unit) == expected


@pytest.mark.parametrize(
    "raw, unit",
    [
        ("N/A", "m"),
        ("ILLEGIBLE", "m"),
        ("", "m"),
        ("   ", "m"),
        (None, "m"),
        ("-3 m", "m"),
        ("12..5 m", "m"),
        ("abc12.5m", "m"),
        ("NaN", "m"),
        ("inf", "m"),
        ("12.5 m2", "m"),
        ("4 m", "m2"),
        ("4 m", ""),
        ("1,13.3 m2", "m2"),
    ],
)
def test_invalid_numbers(raw, unit):
    assert _num(raw, unit=unit) is None


def test_zero_disallowed_when_required():
    assert _num("0 m2", unit="m2", allow_zero=False) is None


def test_negative_numeric_value():
    assert _num(-3, unit="m") is None


def test_infinity_numeric_value():
    assert _num(float("inf"), unit="m") is None
