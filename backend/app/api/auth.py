from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.security import create_access_token, generate_otp_code, hash_otp_code
from app.models.otp import OTPChallenge
from app.models.user import User
from app.schemas.auth import OTPRequestIn, OTPRequestOut, OTPVerifyIn, TokenOut

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/otp/request", response_model=OTPRequestOut)
def request_otp(payload: OTPRequestIn, db: Session = Depends(get_db)) -> OTPRequestOut:
    # Invalidate any still-active codes for this number so only the latest
    # one is valid — prevents a stale earlier code from also working.
    db.query(OTPChallenge).filter(
        OTPChallenge.phone_number == payload.phone_number,
        OTPChallenge.consumed_at.is_(None),
    ).update({"consumed_at": datetime.now(timezone.utc)})

    code = generate_otp_code()
    challenge = OTPChallenge(
        phone_number=payload.phone_number,
        code_hash=hash_otp_code(code, payload.phone_number),
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=settings.otp_expires_minutes),
    )
    db.add(challenge)
    db.commit()

    # No SMS provider is wired up yet (see docs/TRD.md stack notes). In
    # development only, return the code directly so the flow is testable
    # end to end; a real deployment must never do this.
    debug_code = code if settings.environment == "development" else None
    return OTPRequestOut(message="OTP sent", debug_code=debug_code)


@router.post("/otp/verify", response_model=TokenOut)
def verify_otp(payload: OTPVerifyIn, db: Session = Depends(get_db)) -> TokenOut:
    code_hash = hash_otp_code(payload.code, payload.phone_number)
    challenge = (
        db.execute(
            select(OTPChallenge)
            .where(
                OTPChallenge.phone_number == payload.phone_number,
                OTPChallenge.code_hash == code_hash,
                OTPChallenge.consumed_at.is_(None),
                OTPChallenge.expires_at > datetime.now(timezone.utc),
            )
            .order_by(OTPChallenge.created_at.desc())
        )
        .scalars()
        .first()
    )
    if challenge is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired OTP")

    challenge.consumed_at = datetime.now(timezone.utc)

    user = db.execute(select(User).where(User.phone_number == payload.phone_number)).scalars().first()
    if user is None:
        user = User(phone_number=payload.phone_number)
        db.add(user)
        db.flush()  # assign user.id before issuing the token

    db.commit()

    return TokenOut(access_token=create_access_token(user.id))
