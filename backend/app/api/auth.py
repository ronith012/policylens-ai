from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.rate_limit import enforce_rate_limit
from app.core.security import create_access_token, generate_otp_code, hash_otp_code
from app.models.otp import OTPChallenge
from app.models.user import User
from app.schemas.auth import OTPRequestIn, OTPRequestOut, OTPVerifyIn, TokenOut
from app.services.sms import SMSDeliveryError, get_sms_client

router = APIRouter(prefix="/auth", tags=["auth"])

# Per-phone-number: a real user re-requesting a lost code a few times.
# Per-IP: much higher, since one household/office NATs to one IP, but still
# caps the cost of a script spamming OTPs to arbitrary numbers from one place.
OTP_REQUEST_LIMIT_PER_PHONE = 5
OTP_REQUEST_LIMIT_PER_IP = 20
OTP_REQUEST_WINDOW_SECONDS = 60 * 60

# Generous enough for a real user mistyping a 6-digit code a few times,
# nowhere near enough to brute-force 1,000,000 combinations before the
# code's own 5-minute expiry.
OTP_VERIFY_LIMIT_PER_PHONE = 10
OTP_VERIFY_WINDOW_SECONDS = 15 * 60


@router.post("/otp/request", response_model=OTPRequestOut)
def request_otp(payload: OTPRequestIn, request: Request, db: Session = Depends(get_db)) -> OTPRequestOut:
    enforce_rate_limit(
        f"ratelimit:otp-request:phone:{payload.phone_number}", OTP_REQUEST_LIMIT_PER_PHONE, OTP_REQUEST_WINDOW_SECONDS
    )
    client_ip = request.client.host if request.client else "unknown"
    enforce_rate_limit(
        f"ratelimit:otp-request:ip:{client_ip}", OTP_REQUEST_LIMIT_PER_IP, OTP_REQUEST_WINDOW_SECONDS
    )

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

    if settings.sms_provider == "unset":
        # No SMS provider configured — dev/test only. Return the code
        # directly so the flow is testable end to end; never do this once
        # SMS_PROVIDER is set, regardless of environment.
        debug_code = code if settings.environment == "development" else None
        return OTPRequestOut(message="OTP sent", debug_code=debug_code)

    try:
        get_sms_client().send_otp(payload.phone_number, code)
    except SMSDeliveryError:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail="Couldn't send the code. Please try again."
        )
    return OTPRequestOut(message="OTP sent", debug_code=None)


@router.post("/otp/verify", response_model=TokenOut)
def verify_otp(payload: OTPVerifyIn, db: Session = Depends(get_db)) -> TokenOut:
    enforce_rate_limit(
        f"ratelimit:otp-verify:phone:{payload.phone_number}", OTP_VERIFY_LIMIT_PER_PHONE, OTP_VERIFY_WINDOW_SECONDS
    )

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
