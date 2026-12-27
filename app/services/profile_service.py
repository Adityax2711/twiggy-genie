from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.user import User
from app.models.user_profile import UserProfile
from app.schemas.profile import ProfileCompleteRequest, ProfileUpdate
from app.services.auth_service import EmailAlreadyExistsError


class ProfileNotFoundError(Exception):
    """Raised when an authenticated user's profile cannot be found."""


class InvalidProfileUpdateError(Exception):
    """Raised when a profile update violates non-nullable field constraints."""


_NON_NULLABLE_FIELDS = {"city", "diet", "allergens", "preferred_cuisines", "default_budget"}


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


def complete_user_profile(
    db: Session,
    user: User,
    payload: ProfileCompleteRequest,
) -> UserProfile:
    """Create or complete profile for a verified user without duplicating user records."""
    if payload.email is not None:
        normalized_email = str(payload.email).strip().lower()
        existing_other = db.execute(
            select(User).where(User.email == normalized_email, User.id != user.id)
        ).scalar_one_or_none()
        if existing_other is not None:
            raise EmailAlreadyExistsError("This email address is already in use.")
        user.email = normalized_email
        db.add(user)

    profile = db.execute(
        select(UserProfile).where(UserProfile.user_id == user.id)
    ).scalar_one_or_none()

    if profile is None:
        profile = UserProfile(
            user_id=user.id,
            full_name=payload.full_name,
            city=payload.city,
            address=payload.address,
            latitude=payload.latitude,
            longitude=payload.longitude,
            diet=payload.diet,
            allergens=payload.allergens,
            preferred_cuisines=payload.preferred_cuisines,
            spice_preference=payload.spice_preference,
            default_budget=payload.default_budget,
        )
    else:
        profile.full_name = payload.full_name
        profile.city = payload.city
        profile.address = payload.address
        profile.latitude = payload.latitude
        profile.longitude = payload.longitude
        profile.diet = payload.diet
        profile.allergens = payload.allergens
        profile.preferred_cuisines = payload.preferred_cuisines
        profile.spice_preference = payload.spice_preference
        profile.default_budget = payload.default_budget

    db.add(profile)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise EmailAlreadyExistsError("This email address is already in use.") from exc

    db.refresh(profile)
    return profile
