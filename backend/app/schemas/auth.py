import re

from pydantic import BaseModel, field_validator

PHONE_PATTERN = re.compile(r"^\+?[0-9]{10,15}$")


class OTPRequestIn(BaseModel):
    phone_number: str

    @field_validator("phone_number")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        if not PHONE_PATTERN.match(v):
            raise ValueError("phone_number must be 10-15 digits, optionally prefixed with +")
        return v


class OTPRequestOut(BaseModel):
    message: str
    # Only populated when ENVIRONMENT=development — see app/api/auth.py.
    # Never sent in a real deployment; there is no SMS provider wired up yet.
    debug_code: str | None = None


class OTPVerifyIn(BaseModel):
    phone_number: str
    code: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
