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
