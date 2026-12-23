import secrets
import uuid

from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password
from app.models.user import User
from app.models.user_profile import UserProfile
from app.schemas.eval import EvalTokenRequest


def create_eval_user_and_token(db: Session, payload: EvalTokenRequest) -> str:
    """Create a fresh isolated evaluation user + profile and return a valid JWT."""
    unique_email = f"eval-{uuid.uuid4().hex}@eval.twiggygenie.com"
    random_password = secrets.token_urlsafe(32)

    user = User(
        email=unique_email,
        password_hash=hash_password(random_password),
        is_active=True,
    )
    profile = UserProfile(
        user=user,
        full_name=None,
        city=payload.city,
        address=None,
        latitude=None,
        longitude=None,
        diet=payload.diet,
        allergens=payload.allergens,
        default_budget=payload.budget,
    )

    db.add(user)
    db.add(profile)
    db.commit()
    db.refresh(user)

    return create_access_token(user.id)
