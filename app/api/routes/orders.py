from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.enums import OrderStatus
from app.models.user import User
from app.schemas.order import (
    OrderCancelRequest,
    OrderConfirmRequest,
    OrderCreateRequest,
    OrderListResponse,
    OrderPreviewRequest,
    OrderPreviewResponse,
    OrderResponse,
    OrderStatusUpdateRequest,
    ReorderRequest,
)
from app.services.cart_service import (
    DifferentRestaurantCartError,
    DishUnavailableError,
    RestaurantClosedError,
)
from app.services.confirmation_service import (
    ConfirmationAlreadyUsedError,
    ConfirmationCartChangedError,
    ConfirmationExpiredError,
    ConfirmationNotFoundError,
    consume_confirmation_and_place_order,
    create_order_confirmation,
)
from app.services.guardrail_service import (
    GuardrailViolationError,
    HighValueOrderConfirmationRequiredError,
)
from app.services.order_service import (
    EmptyCartError,
    InvalidPromoCodeError,
    InvalidStatusTransitionError,
    OrderNotFoundError,
    create_order_from_cart,
    get_user_order,
    list_user_orders,
    preview_order,
    reorder_previous_order_to_cart,
    transition_order_status,
)

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.post(
    "/preview",
    response_model=OrderPreviewResponse,
    status_code=status.HTTP_200_OK,
)
def preview_user_order(
    payload: OrderPreviewRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderPreviewResponse:
    request_data = payload if payload is not None else OrderPreviewRequest()
    try:
        if not request_data.issue_confirmation:
            return preview_order(db, current_user.id, request_data)
        preview, confirmation = create_order_confirmation(
            db, current_user.id, request_data
        )
        preview.confirmation_id = confirmation.id
        preview.expires_at = confirmation.expires_at
        return preview
    except (EmptyCartError, InvalidPromoCodeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except (RestaurantClosedError, DishUnavailableError) as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except GuardrailViolationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.post(
    "/confirm",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
)
def confirm_order(
    payload: OrderConfirmRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderResponse:
    """Strictly require and atomically consume a server-issued confirmation_id."""
    try:
        order = consume_confirmation_and_place_order(
            db,
            current_user.id,
            payload.confirmation_id,
            confirm_high_value=payload.confirm_high_value,
            notes=payload.notes,
        )
    except ConfirmationNotFoundError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except (
        ConfirmationExpiredError,
        ConfirmationAlreadyUsedError,
        ConfirmationCartChangedError,
        RestaurantClosedError,
        DishUnavailableError,
        HighValueOrderConfirmationRequiredError,
    ) as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except (EmptyCartError, InvalidPromoCodeError) as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except GuardrailViolationError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    return OrderResponse.model_validate(order)


@router.post(
    "",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
)
def place_order(
    payload: OrderCreateRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderResponse:
    request_data = payload if payload is not None else OrderCreateRequest()
    try:
        if request_data.confirmation_id:
            order = consume_confirmation_and_place_order(
                db,
                current_user.id,
                request_data.confirmation_id,
                confirm_high_value=request_data.confirm_high_value,
                notes=request_data.notes,
            )
        else:
            order = create_order_from_cart(db, current_user.id, request_data)
    except ConfirmationNotFoundError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except (EmptyCartError, InvalidPromoCodeError) as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except (
        ConfirmationExpiredError,
        ConfirmationAlreadyUsedError,
        ConfirmationCartChangedError,
        RestaurantClosedError,
        DishUnavailableError,
        HighValueOrderConfirmationRequiredError,
    ) as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except GuardrailViolationError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    return OrderResponse.model_validate(order)


@router.get(
    "",
    response_model=OrderListResponse,
    status_code=status.HTTP_200_OK,
)
def list_orders(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderListResponse:
    total, orders = list_user_orders(
        db,
        current_user.id,
        limit=limit,
        offset=offset,
    )
    return OrderListResponse(
        total=total,
        items=[OrderResponse.model_validate(o) for o in orders],
    )


@router.get(
    "/{order_id}",
    response_model=OrderResponse,
    status_code=status.HTTP_200_OK,
)
def read_order(
    order_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderResponse:
    try:
        order = get_user_order(db, current_user.id, order_id)
    except OrderNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return OrderResponse.model_validate(order)


@router.post(
    "/{order_id}/reorder",
    status_code=status.HTTP_200_OK,
)
def reorder_order(
    order_id: UUID,
    payload: ReorderRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    request_data = payload if payload is not None else ReorderRequest()
    try:
        return reorder_previous_order_to_cart(
            db,
            current_user.id,
            order_id,
            replace_existing_cart=request_data.replace_existing_cart,
        )
    except OrderNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except (RestaurantClosedError, DifferentRestaurantCartError) as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.post(
    "/{order_id}/status",
    response_model=OrderResponse,
    status_code=status.HTTP_200_OK,
)
def update_order_status(
    order_id: UUID,
    payload: OrderStatusUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderResponse:
    try:
        order = transition_order_status(
            db,
            current_user.id,
            order_id,
            payload.status,
            note=payload.note,
        )
    except OrderNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except InvalidStatusTransitionError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    return OrderResponse.model_validate(order)


@router.post(
    "/{order_id}/cancel",
    response_model=OrderResponse,
    status_code=status.HTTP_200_OK,
)
def cancel_order(
    order_id: UUID,
    payload: OrderCancelRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderResponse:
    note = payload.note if payload and payload.note else "Cancelled by user"
    try:
        order = transition_order_status(
            db,
            current_user.id,
            order_id,
            OrderStatus.CANCELLED,
            note=note,
        )
    except OrderNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except InvalidStatusTransitionError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    return OrderResponse.model_validate(order)
