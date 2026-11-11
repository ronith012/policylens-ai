import pytest

from app.services.unit_conversion import waiting_period_to_days


@pytest.mark.parametrize(
    "value,unit,expected_days",
    [
        (30, "days", 30),
        (24, "months", 720),
        (48, "months", 1440),
        (36, "months", 1080),
        (2, "years", 720),
        (4, "years", 1440),
    ],
)
def test_waiting_period_to_days(value, unit, expected_days):
    assert waiting_period_to_days(value, unit) == expected_days


def test_same_duration_different_unit_now_matches():
    # The bug this fixes: "36 months" and "3 years" previously could
    # produce different day counts depending on which unit the LLM
    # happened to pick during a given call (e.g. two different real
    # documents in docs/GROUND_TRUTH_DATASET.md both meaning "36
    # months" landed on 1080 and 1095 days respectively). Converting
    # years through months first guarantees they now match exactly.
    assert waiting_period_to_days(36, "months") == waiting_period_to_days(3, "years")


def test_unknown_unit_raises():
    with pytest.raises(ValueError):
        waiting_period_to_days(1, "fortnights")
