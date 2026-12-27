from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models.enums import DietType


def _normalize_allergens(values: list[str]) -> list[str]:
    seen: set[str] = set()
    normalized: list[str] = []
    for item in values:
        cleaned = item.strip().lower()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            normalized.append(cleaned)
    return normalized


def _normalize_cuisines(values: list[str]) -> list[str]:
    seen: set[str] = set()
    normalized: list[str] = []
    for item in values:
        cleaned = item.strip()
        key = cleaned.lower()
        if cleaned and key not in seen:
            seen.add(key)
            normalized.append(cleaned)
    return normalized


class ProfileBase(BaseModel):
    full_name: str | None = Field(default=None, max_length=255)
    city: str = Field(..., min_length=1, max_length=120)
    address: str | None = Field(default=None, max_length=1000)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    diet: DietType
    allergens: list[str] = Field(default_factory=list)
    preferred_cuisines: list[str] = Field(default_factory=list)
    spice_preference: int | None = Field(default=None, ge=1, le=5)
    default_budget: int = Field(..., gt=0)

    @field_validator("city")
    @classmethod
    def validate_city(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("city must not be empty")
        return cleaned

    @field_validator("full_name", "address")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("allergens")
    @classmethod
    def validate_allergens(cls, value: list[str]) -> list[str]:
        return _normalize_allergens(value)

    @field_validator("preferred_cuisines")
    @classmethod
    def validate_cuisines(cls, value: list[str]) -> list[str]:
        return _normalize_cuisines(value)


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, max_length=255)
    city: str | None = Field(default=None, min_length=1, max_length=120)
    address: str | None = Field(default=None, max_length=1000)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    diet: DietType | None = None
    allergens: list[str] | None = None
    preferred_cuisines: list[str] | None = None
    spice_preference: int | None = Field(default=None, ge=1, le=5)
    default_budget: int | None = Field(default=None, gt=0)

    @field_validator("city")
    @classmethod
    def validate_city(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("city must not be empty")
        return cleaned

    @field_validator("full_name", "address")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("allergens")
    @classmethod
    def validate_allergens(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return _normalize_allergens(value)

    @field_validator("preferred_cuisines")
    @classmethod
    def validate_cuisines(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return _normalize_cuisines(value)


class ProfileCompleteRequest(ProfileBase):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr | None = None


class ProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    full_name: str | None
    city: str
    address: str | None
    latitude: float | None
    longitude: float | None
    diet: DietType
    allergens: list[str]
    preferred_cuisines: list[str] = Field(default_factory=list)
    spice_preference: int | None = None
    default_budget: int
    created_at: datetime
    updated_at: datetime
