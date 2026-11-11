import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict


class PolicyDocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    file_type: str
    insurer_name: str | None
    plan_name: str | None
    policy_number: str | None
    policy_type: str
    policy_start_date: date | None
    policy_end_date: date | None
    status: str
    extraction_confidence_overall: float | None
    created_at: datetime


class SourceRefOut(BaseModel):
    """The API-level composite defined in docs/DATABASE_SCHEMA.md's
    terminology note — not a literal column on any one table."""

    source_page: int | None
    source_clause_excerpt: str | None


class PolicyFieldOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    field_key: str
    field_value: str
    confidence_label: str
    source_page: int | None
    source_clause_excerpt: str | None


class PolicyCoverageItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    item_type: str
    category: str
    description: str
    waiting_period_value: int | None
    waiting_period_unit: str | None
    waiting_period_days: int | None
    sub_limit_amount: float | None
    confidence_label: str
    source_page: int | None
    source_clause_excerpt: str | None


class PolicyDecodedOut(BaseModel):
    fields: list[PolicyFieldOut]
    coverage_items: list[PolicyCoverageItemOut]
