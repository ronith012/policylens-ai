from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDPKMixin


class OTPChallenge(UUIDPKMixin, TimestampMixin, Base):
    """Short-lived OTP codes for email-based login (docs/BUILD_ORDER.md
    Milestone 4 — email OTP via Gmail SMTP, in place of the phone-based
    flow docs/TRD.md §2 originally specified, until SMS's India DLT
    registration is worth pursuing).

    Not a `users` field: an email address can have several challenges over
    time, and keeping them here lets us invalidate old ones on a new
    request without touching the user row.
    """

    __tablename__ = "otp_challenge"

    email: Mapped[str] = mapped_column(String, index=True)
    code_hash: Mapped[str] = mapped_column(String)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
