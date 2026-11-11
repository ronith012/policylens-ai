"""Deterministic unit conversion for waiting periods.

Found by docs/GROUND_TRUTH_DATASET.md: when the LLM itself was asked to
convert "X months" to a day count, different calls used different
bases (30-day months vs. 365-day years), so two policies both stating
"24 months" could land several days apart. The fix is to never ask the
model to do this arithmetic — it extracts the value and unit exactly as
stated (WAITING_PERIOD_UNITS), and this module converts to a single
canonical day count, deterministically, in one place.

This is a display/sort convenience, not a claim-eligibility
computation: a real "has this person's waiting period elapsed" check
(Milestone 3's simulator) must use calendar-month arithmetic against
the policy's actual start date, not a fixed days-per-month multiplier.
Don't reuse `waiting_period_days` for that; use `waiting_period_value`
+ `waiting_period_unit` instead.
"""

WAITING_PERIOD_UNITS = ("days", "months", "years")

# Months, not days or years, is the canonical intermediate unit: real
# policy wordings overwhelmingly state waiting periods in months (IRDAI
# convention), and a "years" phrasing is always an exact multiple of
# months (e.g. "4 years" == "48 months") in every document seen in
# docs/GROUND_TRUTH_DATASET.md. Converting years through months first
# (rather than treating days/months/years as three independent,
# separately-multiplied units) is what guarantees "36 months" and
# "3 years" land on the identical day count — the whole point of this
# module. A bare day count ("30 days" initial waiting period) is never
# expressed in months in practice, so it passes through unconverted.
DAYS_PER_MONTH = 30
MONTHS_PER_YEAR = 12


def waiting_period_to_days(value: int, unit: str) -> int:
    if unit == "days":
        return value
    if unit == "months":
        return value * DAYS_PER_MONTH
    if unit == "years":
        return value * MONTHS_PER_YEAR * DAYS_PER_MONTH
    raise ValueError(f"Unknown waiting period unit: {unit!r}")
