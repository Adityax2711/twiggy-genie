from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models.enums import DietType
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


class GuestProfileCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(..., min_length=1, max_length=255)
    email: EmailStr | None = None
    diet: DietType
    allergens: list[str] = Field(default_factory=list)
    default_budget: int = Field(default=500, gt=0, le=100000)
    city: str = Field(default="Bengaluru", min_length=1, max_length=120)
    address: str | None = Field(default=None, max_length=500)

    @field_validator("full_name", mode="before")
    @classmethod
    def validate_full_name(cls, v: object) -> str:
        if not isinstance(v, str) or not v.strip():
            raise ValueError("Full name is required.")
        return v.strip()

    @field_validator("email", mode="before")
    @classmethod
    def normalize_optional_email(cls, v: object) -> object:
        if v is None:
            return None
        if isinstance(v, str) and not v.strip():
            return None
        return v.strip().lower() if isinstance(v, str) else v

    @field_validator("city", mode="before")
    @classmethod
    def normalize_city(cls, v: object) -> str:
        if v is None or (isinstance(v, str) and not v.strip()):
            return "Bengaluru"
        return v.strip() if isinstance(v, str) else str(v)

    @field_validator("address", mode="before")
    @classmethod
    def normalize_address(cls, v: object) -> str | None:
        if v is None:
            return None
        if isinstance(v, str):
            stripped = v.strip()
            return stripped or None
        return str(v)

    @field_validator("allergens", mode="before")
    @classmethod
    def normalize_allergens(cls, v: object) -> list[str]:
        if v is None:
            return []
        if isinstance(v, str):
            items = [part.strip().lower() for part in v.split(",") if part.strip()]
        elif isinstance(v, list):
            items = [str(item).strip().lower() for item in v if str(item).strip()]
        else:
            raise ValueError("Allergens must be a list of strings.")
        return list(dict.fromkeys(items))

    @field_validator("default_budget", mode="before")
    @classmethod
    def normalize_budget(cls, v: object) -> object:
        if v is None or (isinstance(v, str) and not v.strip()):
            return 500
        return v
