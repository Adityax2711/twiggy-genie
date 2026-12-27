import secrets
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import User
from app.models.user_profile import UserProfile
from app.schemas.auth import GuestProfileCreateRequest, LoginRequest, SignupRequest


class EmailAlreadyExistsError(Exception):
    """Raised when attempting to register with an already-used email address."""


class InvalidCredentialsError(Exception):
    """Raised when login credentials do not match any user."""


class InactiveUserError(Exception):
    """Raised when an inactive user attempts to authenticate."""


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def get_user_by_id(db: Session, user_id: UUID) -> User | None:
    stmt = select(User).where(User.id == user_id)
    return db.execute(stmt).scalar_one_or_none()


def get_user_by_email(db: Session, email: str) -> User | None:
    normalized = _normalize_email(email)
    stmt = select(User).where(User.email == normalized)
    return db.execute(stmt).scalar_one_or_none()


def signup_user(
    db: Session,
    payload: SignupRequest,
) -> tuple[User, UserProfile, str]:
    normalized_email = _normalize_email(str(payload.email))
    if get_user_by_email(db, normalized_email) is not None:
        raise EmailAlreadyExistsError("A user with this email already exists.")

    user = User(
        email=normalized_email,
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    profile = UserProfile(
        user=user,
        full_name=payload.full_name,
        city=payload.city,
        address=payload.address,
        latitude=payload.latitude,
        longitude=payload.longitude,
        diet=payload.diet,
        allergens=payload.allergens,
        default_budget=payload.default_budget,
    )

    db.add(user)
    db.add(profile)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise EmailAlreadyExistsError("A user with this email already exists.") from exc

    db.refresh(user)
    db.refresh(profile)
    access_token = create_access_token(user.id)
    return user, profile, access_token


def authenticate_user(db: Session, payload: LoginRequest) -> str:
    user = get_user_by_email(db, str(payload.email))
    if (
        user is None
        or not user.password_hash
        or not verify_password(payload.password, user.password_hash)
    ):
        raise InvalidCredentialsError("Invalid email or password.")
    if not user.is_active:
        raise InactiveUserError("User account is inactive.")
    return create_access_token(user.id)


def create_guest_profile_session(
    db: Session,
    payload: GuestProfileCreateRequest,
) -> tuple[User, UserProfile, str]:
    """Create a fresh isolated user + profile without requiring a password.

    Security guarantees:
    - Never trusts a frontend-supplied user ID.
    - Never silently logs into or takes over an existing account if the email is already registered.
    - Generates a unique server-side guest identity when email is omitted.
    """
    if payload.email is not None:
        normalized_email = _normalize_email(str(payload.email))
        if get_user_by_email(db, normalized_email) is not None:
            raise EmailAlreadyExistsError(
                "An account with this email already exists. Please use a different email or leave Email blank."
            )
    else:
        normalized_email = f"guest-{uuid4().hex}@guest.twiggygenie.com"

    user = User(
        email=normalized_email,
        password_hash=hash_password(secrets.token_urlsafe(32)),
        is_active=True,
    )
    profile = UserProfile(
        user=user,
        full_name=payload.full_name,
        city=payload.city,
        address=payload.address,
        latitude=None,
        longitude=None,
        diet=payload.diet,
        allergens=payload.allergens,
        default_budget=payload.default_budget,
    )

    db.add(user)
    db.add(profile)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise EmailAlreadyExistsError(
            "An account with this email already exists. Please use a different email or leave Email blank."
        ) from exc

    db.refresh(user)
    db.refresh(profile)
    access_token = create_access_token(user.id)
    return user, profile, access_token
