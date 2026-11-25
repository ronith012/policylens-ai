import logging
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
from app.services.email import EmailDeliveryError, get_email_client

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])

# Per-email: a real user re-requesting a lost code a few times.
# Per-IP: much higher, since one household/office NATs to one IP, but still
# caps the cost of a script spamming OTPs to arbitrary addresses from one place.
OTP_REQUEST_LIMIT_PER_EMAIL = 5
OTP_REQUEST_LIMIT_PER_IP = 20
OTP_REQUEST_WINDOW_SECONDS = 60 * 60

# Generous enough for a real user mistyping a 6-digit code a few times,
# nowhere near enough to brute-force 1,000,000 combinations before the
# code's own 5-minute expiry.
OTP_VERIFY_LIMIT_PER_EMAIL = 10
OTP_VERIFY_WINDOW_SECONDS = 15 * 60


@router.post("/otp/request", response_model=OTPRequestOut)
def request_otp(payload: OTPRequestIn, request: Request, db: Session = Depends(get_db)) -> OTPRequestOut:
    enforce_rate_limit(
        f"ratelimit:otp-request:email:{payload.email}", OTP_REQUEST_LIMIT_PER_EMAIL, OTP_REQUEST_WINDOW_SECONDS
    )
    client_ip = request.client.host if request.client else "unknown"
    enforce_rate_limit(
        f"ratelimit:otp-request:ip:{client_ip}", OTP_REQUEST_LIMIT_PER_IP, OTP_REQUEST_WINDOW_SECONDS
    )

    # Invalidate any still-active codes for this address so only the latest
    # one is valid — prevents a stale earlier code from also working.
    db.query(OTPChallenge).filter(
        OTPChallenge.email == payload.email,
        OTPChallenge.consumed_at.is_(None),
    ).update({"consumed_at": datetime.now(timezone.utc)})

    code = generate_otp_code()
    challenge = OTPChallenge(
        email=payload.email,
        code_hash=hash_otp_code(code, payload.email),
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=settings.otp_expires_minutes),
    )
    db.add(challenge)
    db.commit()

    if settings.email_provider == "unset":
        # No email provider configured — dev/test only. Return the code
        # directly so the flow is testable end to end; never do this once
        # EMAIL_PROVIDER is set, regardless of environment.
        debug_code = code if settings.environment == "development" else None
        return OTPRequestOut(message="OTP sent", debug_code=debug_code)

    try:
        get_email_client().send_otp(payload.email, code)
    except (EmailDeliveryError, RuntimeError) as exc:
        logger.error("OTP email delivery failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail="Couldn't send the code. Please try again."
        )
    return OTPRequestOut(message="OTP sent", debug_code=None)


@router.post("/otp/verify", response_model=TokenOut)
def verify_otp(payload: OTPVerifyIn, db: Session = Depends(get_db)) -> TokenOut:
    enforce_rate_limit(
        f"ratelimit:otp-verify:email:{payload.email}", OTP_VERIFY_LIMIT_PER_EMAIL, OTP_VERIFY_WINDOW_SECONDS
    )

    code_hash = hash_otp_code(payload.code, payload.email)
    challenge = (
        db.execute(
            select(OTPChallenge)
            .where(
                OTPChallenge.email == payload.email,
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

    user = db.execute(select(User).where(User.email == payload.email)).scalars().first()
    if user is None:
        user = User(email=payload.email)
        db.add(user)
        db.flush()  # assign user.id before issuing the token

    db.commit()

    return TokenOut(access_token=create_access_token(user.id))
