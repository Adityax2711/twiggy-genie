import os

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import (
    LoginRequest,
    MSG91WidgetVerifySchema,
    OTPRequestResponse,
    OTPRequestSchema,
    OTPVerifyResponse,
    OTPVerifySchema,
    SignupRequest,
    SignupResponse,
    TokenResponse,
    UserResponse,
)
from app.schemas.profile import ProfileResponse
from app.services.auth_service import (
    EmailAlreadyExistsError,
    InactiveUserError,
    InvalidCredentialsError,
    authenticate_user,
    signup_user,
)
from app.services.msg91_widget_service import (
    MSG91AccessTokenInvalidError,
    MSG91ProviderUnavailableError,
    MSG91TokenReplayError,
    MSG91WidgetConfigError,
    verify_msg91_widget_login,
)
from app.services.otp_service import (
    InvalidPhoneNumberError,
    OTPCooldownError,
    OTPExpiredError,
    OTPInvalidError,
    OTPMaxAttemptsError,
    OTPRateLimitError,
    request_otp,
    verify_otp,
)
from app.services.sms_provider import SMSProviderError

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post(
    "/signup",
    response_model=SignupResponse,
    status_code=status.HTTP_201_CREATED,
)
def signup(
    payload: SignupRequest,
    db: Session = Depends(get_db),
) -> SignupResponse:
    try:
        user, profile, access_token = signup_user(db, payload)
    except EmailAlreadyExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    return SignupResponse(
        user=UserResponse.model_validate(user),
        profile=ProfileResponse.model_validate(profile),
        access_token=access_token,
        token_type="bearer",
    )


@router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
)
def login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    try:
        access_token = authenticate_user(db, payload)
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except InactiveUserError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc

    return TokenResponse(access_token=access_token, token_type="bearer")


@router.get(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
)
def get_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(current_user)


@router.post(
    "/otp/request",
    response_model=OTPRequestResponse,
    status_code=status.HTTP_200_OK,
)
def request_phone_otp(
    payload: OTPRequestSchema,
    request: Request,
    db: Session = Depends(get_db),
) -> OTPRequestResponse:
    provider_factory = getattr(request.app.state, "sms_provider_factory", None)
    sms_provider = provider_factory() if callable(provider_factory) else None
    try:
        result = request_otp(db, payload.phone_number, sms_provider=sms_provider)
    except InvalidPhoneNumberError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except OTPCooldownError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc
    except OTPRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        ) from exc
    except SMSProviderError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    return OTPRequestResponse(**result)


@router.post(
    "/otp/verify",
    response_model=OTPVerifyResponse,
    status_code=status.HTTP_200_OK,
)
def verify_phone_otp(
    payload: OTPVerifySchema,
    db: Session = Depends(get_db),
) -> OTPVerifyResponse:
    try:
        user, access_token, is_new_user, profile_completed = verify_otp(
            db, payload.phone_number, payload.otp
        )
    except InvalidPhoneNumberError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except (OTPInvalidError, OTPExpiredError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except OTPMaxAttemptsError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        ) from exc
    except InactiveUserError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc

    return OTPVerifyResponse(
        access_token=access_token,
        token_type="bearer",
        user=UserResponse.model_validate(user),
        is_new_user=is_new_user,
        profile_completed=profile_completed,
    )


@router.get("/otp/config", status_code=status.HTTP_200_OK)
def get_msg91_public_config() -> dict[str, str | bool]:
    """Return public MSG91 OTP Widget identifiers for the frontend (never exposes MSG91_AUTH_KEY)."""
    settings = get_settings()
    widget_id = (
        os.environ.get("VITE_MSG91_WIDGET_ID")
        or settings.MSG91_WIDGET_ID
        or ""
    ).strip()
    token_auth = (
        os.environ.get("VITE_MSG91_TOKEN_AUTH")
        or os.environ.get("MSG91_TOKEN_AUTH")
        or ""
    ).strip()
    return {
        "widget_id": widget_id,
        "token_auth": token_auth,
        "configured": bool(widget_id and token_auth),
    }


@router.post(
    "/otp/msg91/verify",
    response_model=OTPVerifyResponse,
    status_code=status.HTTP_200_OK,
)
def verify_msg91_widget_otp(
    payload: MSG91WidgetVerifySchema,
    request: Request,
    db: Session = Depends(get_db),
) -> OTPVerifyResponse:
    verifier_factory = getattr(request.app.state, "msg91_verifier_factory", None)
    verifier = verifier_factory() if callable(verifier_factory) else None
    try:
        user, jwt_token, is_new_user, profile_completed = verify_msg91_widget_login(
            db,
            raw_phone=payload.phone_number,
            access_token=payload.access_token,
            verifier=verifier,
        )
    except InvalidPhoneNumberError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except (MSG91AccessTokenInvalidError, MSG91TokenReplayError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except OTPRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        ) from exc
    except InactiveUserError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except (MSG91WidgetConfigError, MSG91ProviderUnavailableError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    return OTPVerifyResponse(
        access_token=jwt_token,
        token_type="bearer",
        user=UserResponse.model_validate(user),
        is_new_user=is_new_user,
        profile_completed=profile_completed,
    )
