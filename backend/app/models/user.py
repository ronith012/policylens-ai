from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import SoftDeleteMixin, TimestampMixin, UUIDPKMixin


class User(UUIDPKMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "users"

    # Email is the login identifier for the beta cohort (see
    # docs/BUILD_ORDER.md Milestone 4) — SMS OTP needs India DLT
    # registration (a multi-day regulatory approval, not something
    # this project can unblock on its own timeline), so email OTP via
    # Gmail SMTP (app/services/email.py) replaces it for now.
    # phone_number is kept, nullable, for the original phone-based flow
    # this was designed around (docs/TRD.md §2) if it's revived later.
    email: Mapped[str] = mapped_column(String, unique=True, index=True)
    phone_number: Mapped[str | None] = mapped_column(String, unique=True, nullable=True)
    full_name: Mapped[str | None] = mapped_column(String, nullable=True)
    preferred_language: Mapped[str] = mapped_column(String, default="en")
    subscription_tier: Mapped[str] = mapped_column(String, default="free")
