import uuid
from datetime import date, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import ARRAY, Date, DateTime, ForeignKey, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.config import settings
from app.core.database import Base
from app.models.base import SoftDeleteMixin, TimestampMixin, UUIDPKMixin

# Confidence labels are a closed set everywhere in the product — see
# docs/DATABASE_SCHEMA.md and .cursorrules §1. Never widen this ad hoc.
CONFIDENCE_LABELS = ("confirmed", "conditional", "uncertain")


class PolicyDocument(UUIDPKMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "policy_document"

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    original_file_url: Mapped[str] = mapped_column(String)
    file_type: Mapped[str] = mapped_column(String)  # 'pdf' | 'image'
    insurer_name: Mapped[str | None] = mapped_column(String, nullable=True)
    plan_name: Mapped[str | None] = mapped_column(String, nullable=True)
    policy_number: Mapped[str | None] = mapped_column(String, nullable=True)
    policy_type: Mapped[str] = mapped_column(String, default="health")
    policy_start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    policy_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String, default="uploaded")  # uploaded|processing|ready|failed
    extraction_confidence_overall: Mapped[float | None] = mapped_column(Numeric, nullable=True)


class PolicyField(UUIDPKMixin, Base):
    __tablename__ = "policy_field"

    policy_document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("policy_document.id"), index=True
    )
    field_key: Mapped[str] = mapped_column(String)
    field_value: Mapped[str] = mapped_column(Text)
    confidence_label: Mapped[str] = mapped_column(String)
    source_page: Mapped[int | None] = mapped_column(nullable=True)
    source_clause_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PolicyCoverageItem(UUIDPKMixin, Base):
    __tablename__ = "policy_coverage_item"

    policy_document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("policy_document.id"), index=True
    )
    item_type: Mapped[str] = mapped_column(String)  # covered|excluded|waiting_period|sub_limit|claim_condition
    category: Mapped[str] = mapped_column(String)
    description: Mapped[str] = mapped_column(Text)
    # Free-text `category` above is the clause's own wording (varies a
    # lot across insurers — "joint replacement (degenerative)" vs.
    # "knee/hip joint replacement" vs. "Joint Replacement due to
    # Degenerative condition" all mean the same thing). This FK is the
    # normalized link the What-If Simulator (docs/TRD.md §5) actually
    # queries on; populated by the structuring pass choosing from the
    # seeded treatment_category vocabulary, not by string-matching
    # `category` at simulation time.
    treatment_category_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("treatment_category.id"), nullable=True, index=True
    )
    # waiting_period_value/unit are what the LLM actually extracts (raw,
    # as stated in the source clause — never converted by the model).
    # waiting_period_days is derived from them by our own deterministic
    # code (app/services/unit_conversion.py), not trusted from the LLM.
    # See docs/GROUND_TRUTH_DATASET.md for why: asking the model to do
    # the months->days arithmetic itself produced inconsistent day
    # counts for the same real-world duration across different documents.
    waiting_period_value: Mapped[int | None] = mapped_column(nullable=True)
    waiting_period_unit: Mapped[str | None] = mapped_column(String, nullable=True)  # days|months|years
    waiting_period_days: Mapped[int | None] = mapped_column(nullable=True)
    sub_limit_amount: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    confidence_label: Mapped[str] = mapped_column(String)
    source_page: Mapped[int | None] = mapped_column(nullable=True)
    source_clause_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TreatmentCategory(UUIDPKMixin, Base):
    __tablename__ = "treatment_category"

    key: Mapped[str] = mapped_column(String, unique=True)
    display_name: Mapped[str] = mapped_column(String)
    display_name_i18n: Mapped[dict] = mapped_column(JSONB, default=dict)


class PolicyClauseEmbedding(UUIDPKMixin, Base):
    __tablename__ = "policy_clause_embedding"

    policy_document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("policy_document.id"), index=True
    )
    chunk_text: Mapped[str] = mapped_column(Text)
    source_page: Mapped[int | None] = mapped_column(nullable=True)
    embedding: Mapped[list[float]] = mapped_column(Vector(settings.embedding_dimensions))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PolicyComparison(UUIDPKMixin, TimestampMixin, Base):
    __tablename__ = "policy_comparison"

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    policy_document_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)))
    gap_findings: Mapped[dict] = mapped_column(JSONB, default=dict)
