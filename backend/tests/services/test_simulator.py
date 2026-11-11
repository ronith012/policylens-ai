from datetime import date
from decimal import Decimal

from app.services.simulator import CoverageFact, SimulationInput, simulate_claim

TODAY = date(2026, 11, 12)


def base_input(**overrides) -> SimulationInput:
    defaults = dict(
        bill_amount=Decimal(100_000),
        sum_insured=Decimal(500_000),
        as_of_date=TODAY,
    )
    defaults.update(overrides)
    return SimulationInput(**defaults)


class TestExclusions:
    def test_confirmed_exclusion_zeroes_payout(self):
        result = simulate_claim(
            base_input(
                exclusions=[
                    CoverageFact(
                        category="cosmetic surgery",
                        description="Cosmetic surgery is excluded.",
                        confidence_label="confirmed",
                        source_page=5,
                        source_clause_excerpt="Cosmetic surgery is excluded.",
                    )
                ]
            )
        )
        assert result.payable_amount == Decimal(0)
        assert result.out_of_pocket == Decimal(0)
        assert not result.has_unresolved_warning
        assert any(step.label == "Excluded" for step in result.trace)

    def test_conditional_exclusion_does_not_auto_zero(self):
        # .cursorrules: the engine can't evaluate a natural-language
        # condition ("unless necessitated by an accident"), so it must
        # not silently decide either way — it flags and proceeds.
        result = simulate_claim(
            base_input(
                exclusions=[
                    CoverageFact(
                        category="cosmetic surgery",
                        description="Excluded unless necessitated by an accident.",
                        confidence_label="conditional",
                        source_page=5,
                        source_clause_excerpt="...",
                    )
                ]
            )
        )
        assert result.payable_amount > 0
        assert result.has_unresolved_warning
        assert any("check the condition" in step.label.lower() for step in result.trace)

    def test_no_exclusion_found(self):
        result = simulate_claim(base_input())
        assert result.payable_amount > 0
        assert not result.has_unresolved_warning


class TestWaitingPeriods:
    def test_confirmed_waiting_period_still_active_zeroes_payout(self):
        result = simulate_claim(
            base_input(
                policy_start_date=date(2026, 1, 1),
                waiting_periods=[
                    CoverageFact(
                        category="cataract",
                        description="24-month waiting period for cataract.",
                        confidence_label="confirmed",
                        source_page=3,
                        source_clause_excerpt="...",
                        waiting_period_value=24,
                        waiting_period_unit="months",
                    )
                ],
            )
        )
        assert result.payable_amount == Decimal(0)
        assert any("still active" in step.label.lower() for step in result.trace)

    def test_confirmed_waiting_period_elapsed_proceeds(self):
        result = simulate_claim(
            base_input(
                policy_start_date=date(2022, 1, 1),  # nearly 5 years before TODAY
                waiting_periods=[
                    CoverageFact(
                        category="cataract",
                        description="24-month waiting period for cataract.",
                        confidence_label="confirmed",
                        source_page=3,
                        source_clause_excerpt="...",
                        waiting_period_value=24,
                        waiting_period_unit="months",
                    )
                ],
            )
        )
        assert result.payable_amount > 0
        assert any("satisfied" in step.label.lower() for step in result.trace)

    def test_waiting_period_in_years_matches_equivalent_months(self):
        # Regression guard for the exact bug docs/GROUND_TRUTH_DATASET.md
        # found: "36 months" and "3 years" must behave identically.
        start = date(2024, 1, 1)
        months_result = simulate_claim(
            base_input(
                policy_start_date=start,
                waiting_periods=[
                    CoverageFact(
                        category="pre-existing disease",
                        description="36-month PED waiting period.",
                        confidence_label="confirmed",
                        source_page=2,
                        source_clause_excerpt="...",
                        waiting_period_value=36,
                        waiting_period_unit="months",
                    )
                ],
            )
        )
        years_result = simulate_claim(
            base_input(
                policy_start_date=start,
                waiting_periods=[
                    CoverageFact(
                        category="pre-existing disease",
                        description="3-year PED waiting period.",
                        confidence_label="confirmed",
                        source_page=2,
                        source_clause_excerpt="...",
                        waiting_period_value=3,
                        waiting_period_unit="years",
                    )
                ],
            )
        )
        assert months_result.payable_amount == years_result.payable_amount

    def test_missing_policy_start_date_flags_warning_not_silent_pass(self):
        result = simulate_claim(
            base_input(
                policy_start_date=None,
                waiting_periods=[
                    CoverageFact(
                        category="cataract",
                        description="24-month waiting period.",
                        confidence_label="confirmed",
                        source_page=3,
                        source_clause_excerpt="...",
                        waiting_period_value=24,
                        waiting_period_unit="months",
                    )
                ],
            )
        )
        assert result.has_unresolved_warning
        assert result.payable_amount > 0  # can't zero it out without a date to check against


class TestSubLimits:
    def test_sub_limit_caps_payout(self):
        result = simulate_claim(
            base_input(
                bill_amount=Decimal(100_000),
                sub_limits=[
                    CoverageFact(
                        category="cataract",
                        description="Cataract capped at ₹40,000 per eye.",
                        confidence_label="confirmed",
                        source_page=4,
                        source_clause_excerpt="...",
                        sub_limit_amount=Decimal(40_000),
                    )
                ],
            )
        )
        assert result.payable_amount == Decimal(40_000)
        assert result.out_of_pocket == Decimal(60_000)

    def test_sub_limit_above_bill_has_no_effect(self):
        result = simulate_claim(
            base_input(
                bill_amount=Decimal(20_000),
                sub_limits=[
                    CoverageFact(
                        category="cataract",
                        description="Capped at ₹40,000.",
                        confidence_label="confirmed",
                        source_page=4,
                        source_clause_excerpt="...",
                        sub_limit_amount=Decimal(40_000),
                    )
                ],
            )
        )
        assert result.payable_amount == Decimal(20_000)

    def test_conditional_sub_limit_warns_but_does_not_cap(self):
        # Regression guard: found via dogfooding against UIIC's real
        # cataract sub-limit, which is conditional ("applicable only
        # for Gold and Senior Citizen plans") — it must not be silently
        # dropped, but also must not be force-applied as a hard cap.
        result = simulate_claim(
            base_input(
                bill_amount=Decimal(60_000),
                sub_limits=[
                    CoverageFact(
                        category="cataract",
                        description="Capped at ₹40,000, Gold/Senior Citizen plans only.",
                        confidence_label="conditional",
                        source_page=3,
                        source_clause_excerpt="...",
                        sub_limit_amount=Decimal(40_000),
                    )
                ],
            )
        )
        assert result.payable_amount == Decimal(60_000)  # not force-capped
        assert result.has_unresolved_warning
        assert any("check the condition" in step.label.lower() for step in result.trace)


class TestRoomRentProportionateDeduction:
    def test_room_rent_within_limit_no_deduction(self):
        result = simulate_claim(
            base_input(
                bill_amount=Decimal(100_000),
                sum_insured=Decimal(500_000),
                room_rent_cap_pct=Decimal(1),  # 1% of 5L = 5,000/day entitled
                room_rent_per_day=Decimal(4_000),
            )
        )
        assert result.payable_amount == Decimal(100_000)

    def test_room_rent_exceeding_limit_applies_proportionate_deduction(self):
        # Entitled: 1% of 5,00,000 = 5,000/day. Actual: 10,000/day -> ratio 0.5.
        result = simulate_claim(
            base_input(
                bill_amount=Decimal(100_000),
                sum_insured=Decimal(500_000),
                room_rent_cap_pct=Decimal(1),
                room_rent_per_day=Decimal(10_000),
            )
        )
        assert result.payable_amount == Decimal(50_000)


class TestDeductibleAndCoPay:
    def test_deductible_subtracted_before_copay(self):
        result = simulate_claim(
            base_input(bill_amount=Decimal(100_000), deductible=Decimal(10_000), co_pay_pct=Decimal(20))
        )
        # (100,000 - 10,000) * 0.8 = 72,000
        assert result.payable_amount == Decimal(72_000)
        assert result.out_of_pocket == Decimal(28_000)

    def test_deductible_cannot_go_negative(self):
        result = simulate_claim(base_input(bill_amount=Decimal(5_000), deductible=Decimal(10_000)))
        assert result.payable_amount == Decimal(0)


class TestSumInsuredCap:
    def test_capped_at_remaining_sum_insured(self):
        result = simulate_claim(
            base_input(
                bill_amount=Decimal(100_000),
                sum_insured=Decimal(500_000),
                remaining_sum_insured=Decimal(30_000),
            )
        )
        assert result.payable_amount == Decimal(30_000)


class TestEndToEndRealisticScenario:
    def test_uiic_style_scenario(self):
        # Modeled on the real UIIC policy from docs/GROUND_TRUTH_DATASET.md:
        # sum insured 5,00,000, no mandatory co-pay, cataract sub-limit
        # ₹40,000, no deductible for the base plan.
        result = simulate_claim(
            base_input(
                bill_amount=Decimal(60_000),
                sum_insured=Decimal(500_000),
                policy_start_date=date(2024, 1, 1),
                waiting_periods=[
                    CoverageFact(
                        category="cataract",
                        description="24-month waiting period for cataract (Table A).",
                        confidence_label="confirmed",
                        source_page=5,
                        source_clause_excerpt="...",
                        waiting_period_value=24,
                        waiting_period_unit="months",
                    )
                ],
                sub_limits=[
                    CoverageFact(
                        category="cataract",
                        description="Cataract capped at 25% of SI or ₹40,000/eye, whichever lower.",
                        confidence_label="confirmed",
                        source_page=3,
                        source_clause_excerpt="...",
                        sub_limit_amount=Decimal(40_000),
                    )
                ],
            )
        )
        assert result.payable_amount == Decimal(40_000)
        assert result.out_of_pocket == Decimal(20_000)
        assert not result.has_unresolved_warning
