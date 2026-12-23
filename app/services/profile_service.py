from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user_profile import UserProfile
from app.schemas.profile import ProfileUpdate


class ProfileNotFoundError(Exception):
    """Raised when an authenticated user's profile cannot be found."""


class InvalidProfileUpdateError(Exception):
    """Raised when a profile update violates non-nullable field constraints."""


_NON_NULLABLE_FIELDS = {"city", "diet", "allergens", "default_budget"}


def get_user_profile(db: Session, user_id: UUID) -> UserProfile:
    stmt = select(UserProfile).where(UserProfile.user_id == user_id)
    profile = db.execute(stmt).scalar_one_or_none()
    if profile is None:
        raise ProfileNotFoundError("User profile not found.")
    return profile


def update_user_profile(
    db: Session,
    user_id: UUID,
    payload: ProfileUpdate,
) -> UserProfile:
    profile = get_user_profile(db, user_id)
    updates = payload.model_dump(exclude_unset=True)

    for field in _NON_NULLABLE_FIELDS:
        if field in updates and updates[field] is None:
            raise InvalidProfileUpdateError(f"Field '{field}' cannot be null.")

    for field, value in updates.items():
        setattr(profile, field, value)

    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile
