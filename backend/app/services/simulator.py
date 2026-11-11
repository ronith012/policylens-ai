"""The What-If Claim Simulator's rules engine (docs/TRD.md §5).

Pure, deterministic functions — no LLM, no database, no I/O. This is
the one place in the product where a wrong number has the most direct
financial consequence for a user, so every step is a plain calculation
over plain data, fully unit-testable without mocking anything.

The one LLM touchpoint for the whole feature (mapping a user's free-
text scenario like "knee surgery" to a `treatment_category`) happens
*before* this module is ever called — see app/api/simulations.py. The
engine never sees free text and never invents a number.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from dateutil.relativedelta import relativedelta

CONFIRMED = "confirmed"
CONDITIONAL = "conditional"
UNCERTAIN = "uncertain"


@dataclass
class CoverageFact:
    """A single policy_coverage_item row relevant to the chosen
    treatment category, exactly as extracted — the engine trusts
    nothing about it beyond what's in these fields."""

    category: str
    description: str
    confidence_label: str
    source_page: int | None
    source_clause_excerpt: str | None
    waiting_period_value: int | None = None
    waiting_period_unit: str | None = None  # 'days' | 'months' | 'years'
    sub_limit_amount: Decimal | None = None


@dataclass
class SimulationInput:
    bill_amount: Decimal
    # The next four are user-provided/confirmed, not auto-pulled from
    # policy_field: docs/GROUND_TRUTH_DATASET.md found these are often
    # a descriptive string of options ("Platinum: 2,3,5... Lakhs"), not
    # a single customer-specific number — only the policyholder's own
    # Schedule has the number that actually applies to them.
    sum_insured: Decimal
    deductible: Decimal = Decimal(0)
    co_pay_pct: Decimal = Decimal(0)
    policy_start_date: date | None = None
    as_of_date: date = field(default_factory=date.today)
    remaining_sum_insured: Decimal | None = None
    room_rent_cap_pct: Decimal | None = None  # e.g. 1 meaning 1% of SI per day
    room_rent_per_day: Decimal | None = None  # what the user is actually being charged
    exclusions: list[CoverageFact] = field(default_factory=list)
    waiting_periods: list[CoverageFact] = field(default_factory=list)
    sub_limits: list[CoverageFact] = field(default_factory=list)


@dataclass
class TraceStep:
    label: str
    detail: str
    # None for a pure-arithmetic step (nothing from the policy document
    # to cite); set when the step is driven by a CoverageFact, so the
    # UI can render it through ClauseCitation like everything else
    # AI-derived in this product (.cursorrules §1).
    confidence_label: str | None = None
    source_page: int | None = None
    source_clause_excerpt: str | None = None


@dataclass
class SimulationResult:
    payable_amount: Decimal
    out_of_pocket: Decimal
    trace: list[TraceStep]
    # True if a conditional/uncertain exclusion or waiting period could
    # zero this out depending on specifics the engine can't evaluate —
    # the UI must surface this as prominently as the number itself.
    has_unresolved_warning: bool


def _add_duration(start: date, value: int, unit: str) -> date:
    if unit == "days":
        return start + relativedelta(days=value)
    if unit == "months":
        return start + relativedelta(months=value)
    if unit == "years":
        return start + relativedelta(years=value)
    raise ValueError(f"Unknown waiting period unit: {unit!r}")


def _zero_result(reason_trace: list[TraceStep], has_unresolved_warning: bool = False) -> SimulationResult:
    return SimulationResult(
        payable_amount=Decimal(0),
        out_of_pocket=Decimal(0),
        trace=reason_trace,
        has_unresolved_warning=has_unresolved_warning,
    )


def simulate_claim(inputs: SimulationInput) -> SimulationResult:
    trace: list[TraceStep] = []
    has_unresolved_warning = False

    # --- 1. Exclusion check ---
    confirmed_exclusion = next((e for e in inputs.exclusions if e.confidence_label == CONFIRMED), None)
    if confirmed_exclusion:
        trace.append(
            TraceStep(
                label="Excluded",
                detail=f"Your policy excludes this: {confirmed_exclusion.description}",
                confidence_label=confirmed_exclusion.confidence_label,
                source_page=confirmed_exclusion.source_page,
                source_clause_excerpt=confirmed_exclusion.source_clause_excerpt,
            )
        )
        return _zero_result(trace)

    for exclusion in inputs.exclusions:
        if exclusion.confidence_label in (CONDITIONAL, UNCERTAIN):
            has_unresolved_warning = True
            trace.append(
                TraceStep(
                    label="Possible exclusion — check the condition",
                    detail=(
                        f"This may be excluded depending on your specific situation: {exclusion.description}"
                    ),
                    confidence_label=exclusion.confidence_label,
                    source_page=exclusion.source_page,
                    source_clause_excerpt=exclusion.source_clause_excerpt,
                )
            )

    if not inputs.exclusions:
        trace.append(TraceStep(label="No matching exclusion found", detail="Nothing in your policy excludes this."))

    # --- 2. Waiting period check ---
    for wp in inputs.waiting_periods:
        if wp.waiting_period_value is None or wp.waiting_period_unit is None:
            continue
        if inputs.policy_start_date is None:
            has_unresolved_warning = True
            trace.append(
                TraceStep(
                    label="Waiting period — can't check without your policy start date",
                    detail=wp.description,
                    confidence_label=wp.confidence_label,
                    source_page=wp.source_page,
                    source_clause_excerpt=wp.source_clause_excerpt,
                )
            )
            continue

        clears_on = _add_duration(inputs.policy_start_date, wp.waiting_period_value, wp.waiting_period_unit)
        still_waiting = inputs.as_of_date < clears_on

        if still_waiting and wp.confidence_label == CONFIRMED:
            trace.append(
                TraceStep(
                    label="Waiting period still active",
                    detail=f"{wp.description} Clears on {clears_on.isoformat()}.",
                    confidence_label=wp.confidence_label,
                    source_page=wp.source_page,
                    source_clause_excerpt=wp.source_clause_excerpt,
                )
            )
            return _zero_result(trace)

        if still_waiting:
            has_unresolved_warning = True
            trace.append(
                TraceStep(
                    label="Waiting period may still apply — check the condition",
                    detail=f"{wp.description} Would clear on {clears_on.isoformat()}, if it applies as stated.",
                    confidence_label=wp.confidence_label,
                    source_page=wp.source_page,
                    source_clause_excerpt=wp.source_clause_excerpt,
                )
            )
        else:
            trace.append(
                TraceStep(
                    label="Waiting period satisfied",
                    detail=f"{wp.description} Cleared on {clears_on.isoformat()}.",
                    confidence_label=wp.confidence_label,
                    source_page=wp.source_page,
                    source_clause_excerpt=wp.source_clause_excerpt,
                )
            )

    # --- 3. Sub-limit cap ---
    # Same asymmetry as exclusions/waiting periods: only a *confirmed*
    # sub-limit is deterministically applied as a hard cap. A
    # conditional one (e.g. "applicable only for Gold/Senior Citizen
    # plans" — exactly UIIC's real cataract sub-limit) can't be
    # resolved without knowing which plan the user has, so it must
    # still surface as a warning rather than being silently dropped —
    # found via dogfooding: the first version of this function ignored
    # conditional sub-limits entirely, which under-informed the user
    # without actually being wrong (never overstated the payout, just
    # underexplained it).
    effective_cap = inputs.sum_insured
    confirmed_sub_limit = next(
        (s for s in inputs.sub_limits if s.confidence_label == CONFIRMED and s.sub_limit_amount is not None), None
    )
    if confirmed_sub_limit:
        effective_cap = min(confirmed_sub_limit.sub_limit_amount, inputs.sum_insured)
        trace.append(
            TraceStep(
                label="Sub-limit applies",
                detail=f"{confirmed_sub_limit.description} (cap: ₹{confirmed_sub_limit.sub_limit_amount:,.0f})",
                confidence_label=confirmed_sub_limit.confidence_label,
                source_page=confirmed_sub_limit.source_page,
                source_clause_excerpt=confirmed_sub_limit.source_clause_excerpt,
            )
        )
    else:
        for sub_limit in inputs.sub_limits:
            if sub_limit.confidence_label in (CONDITIONAL, UNCERTAIN):
                has_unresolved_warning = True
                trace.append(
                    TraceStep(
                        label="Possible sub-limit — check the condition",
                        detail=f"A lower cap may apply depending on your specific situation: {sub_limit.description}",
                        confidence_label=sub_limit.confidence_label,
                        source_page=sub_limit.source_page,
                        source_clause_excerpt=sub_limit.source_clause_excerpt,
                    )
                )

    payable = min(inputs.bill_amount, effective_cap)
    trace.append(
        TraceStep(label="Capped bill", detail=f"min(bill ₹{inputs.bill_amount:,.0f}, cap ₹{effective_cap:,.0f}) = ₹{payable:,.0f}")
    )

    # --- 4. Room rent proportionate deduction ---
    if inputs.room_rent_cap_pct is not None and inputs.room_rent_per_day is not None:
        entitled_per_day = inputs.sum_insured * inputs.room_rent_cap_pct / Decimal(100)
        if inputs.room_rent_per_day > entitled_per_day > 0:
            ratio = entitled_per_day / inputs.room_rent_per_day
            new_payable = payable * ratio
            trace.append(
                TraceStep(
                    label="Room rent proportionate deduction",
                    detail=(
                        f"Your room rent (₹{inputs.room_rent_per_day:,.0f}/day) exceeds the entitled "
                        f"₹{entitled_per_day:,.0f}/day limit. Associated expenses are reduced in the same "
                        f"proportion ({ratio:.2f}x)."
                    ),
                )
            )
            payable = new_payable
        else:
            trace.append(TraceStep(label="Room rent within limit", detail="No proportionate deduction applied."))

    # --- 5. Deductible ---
    if inputs.deductible > 0:
        payable = max(Decimal(0), payable - inputs.deductible)
        trace.append(TraceStep(label="Deductible applied", detail=f"- ₹{inputs.deductible:,.0f}"))

    # --- 6. Co-payment ---
    if inputs.co_pay_pct > 0:
        payable = payable * (Decimal(1) - inputs.co_pay_pct / Decimal(100))
        trace.append(TraceStep(label="Co-payment applied", detail=f"You bear {inputs.co_pay_pct}% of the claim"))

    # --- 7. Remaining sum insured cap ---
    remaining = inputs.remaining_sum_insured if inputs.remaining_sum_insured is not None else inputs.sum_insured
    if payable > remaining:
        payable = remaining
        trace.append(TraceStep(label="Capped at remaining sum insured", detail=f"₹{remaining:,.0f}"))

    payable = payable.quantize(Decimal("1"))
    out_of_pocket = (inputs.bill_amount - payable).quantize(Decimal("1"))

    return SimulationResult(
        payable_amount=payable,
        out_of_pocket=out_of_pocket,
        trace=trace,
        has_unresolved_warning=has_unresolved_warning,
    )
