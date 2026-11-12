from pydantic import BaseModel, EmailStr


class OTPRequestIn(BaseModel):
    email: EmailStr


class OTPRequestOut(BaseModel):
    message: str
    # Only populated when ENVIRONMENT=development and EMAIL_PROVIDER is
    # unset — see app/api/auth.py. Never sent in a real deployment.
    debug_code: str | None = None


class OTPVerifyIn(BaseModel):
    email: EmailStr
    code: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
