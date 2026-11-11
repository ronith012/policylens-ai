from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDPKMixin


class OTPChallenge(UUIDPKMixin, TimestampMixin, Base):
    """Short-lived OTP codes for phone-based login (docs/TRD.md §2).

    Not a `users` field: a phone number can have several challenges over
    time, and keeping them here lets us invalidate old ones on a new
    request without touching the user row.
    """

    __tablename__ = "otp_challenge"

    phone_number: Mapped[str] = mapped_column(String, index=True)
    code_hash: Mapped[str] = mapped_column(String)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
