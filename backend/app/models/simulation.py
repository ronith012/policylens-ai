import uuid

from sqlalchemy import ForeignKey, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDPKMixin


class ClaimSimulation(UUIDPKMixin, TimestampMixin, Base):
    """Result of the deterministic What-If Claim Simulator rules engine.

    `calculation_trace` holds the ordered step-by-step trace the UI renders
    via ClauseCitation (see docs/TRD.md §5, docs/DESIGN_SYSTEM.md §4.4).
    The number itself is never produced by an LLM — see .cursorrules §2.
    """

    __tablename__ = "claim_simulation"

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    policy_document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("policy_document.id"), index=True
    )
    treatment_category_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("treatment_category.id")
    )
    estimated_bill_amount: Mapped[float] = mapped_column(Numeric)
    room_type: Mapped[str | None] = mapped_column(String, nullable=True)
    estimated_payable_amount: Mapped[float] = mapped_column(Numeric)
    estimated_out_of_pocket: Mapped[float] = mapped_column(Numeric)
    calculation_trace: Mapped[list] = mapped_column(JSONB, default=list)
