import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class SimulationRequestIn(BaseModel):
    scenario_text: str
    bill_amount: Decimal
    sum_insured: Decimal
    deductible: Decimal = Decimal(0)
    co_pay_pct: Decimal = Decimal(0)
    policy_start_date: date | None = None
    as_of_date: date | None = None
    remaining_sum_insured: Decimal | None = None
    room_rent_cap_pct: Decimal | None = None
    room_rent_per_day: Decimal | None = None
    room_type: str | None = None


class TraceStepOut(BaseModel):
    label: str
    detail: str
    confidence_label: str | None
    source_page: int | None
    source_clause_excerpt: str | None


class SimulationResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    scenario_text: str
    matched_category: str | None
    estimated_bill_amount: Decimal
    estimated_payable_amount: Decimal
    estimated_out_of_pocket: Decimal
    has_unresolved_warning: bool
    calculation_trace: list[TraceStepOut]
    created_at: datetime
    feedback_matched_expectation: bool | None = None
    feedback_comment: str | None = None


class SimulationFeedbackIn(BaseModel):
    matched_expectation: bool
    comment: str | None = None
