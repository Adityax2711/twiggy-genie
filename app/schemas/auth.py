from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.schemas.profile import ProfileBase, ProfileResponse


class SignupRequest(ProfileBase):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr | None = None
    phone_number: str | None = None
    is_phone_verified: bool = False
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class SignupResponse(BaseModel):
    user: UserResponse
    profile: ProfileResponse
    access_token: str
    token_type: str = "bearer"


class OTPRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phone_number: str = Field(..., min_length=10, max_length=20)


class OTPRequestResponse(BaseModel):
    phone_number: str
    message: str
    expires_in_seconds: int
    resend_cooldown_seconds: int
    dev_otp: str | None = None


class OTPVerifySchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phone_number: str = Field(..., min_length=10, max_length=20)
    otp: str = Field(..., min_length=6, max_length=6)


class OTPVerifyResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse
    is_new_user: bool
    profile_completed: bool


class MSG91WidgetVerifySchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phone_number: str = Field(..., min_length=10, max_length=20)
    access_token: str = Field(..., min_length=10, max_length=4096)
