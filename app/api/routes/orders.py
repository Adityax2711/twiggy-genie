from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.enums import OrderStatus
from app.models.user import User
from app.schemas.order import (
    OrderCancelRequest,
    OrderCreateRequest,
    OrderListResponse,
    OrderPreviewRequest,
    OrderPreviewResponse,
    OrderResponse,
    OrderStatusUpdateRequest,
)
from app.services.cart_service import DishUnavailableError, RestaurantClosedError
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
        return preview_order(db, current_user.id, request_data)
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
        order = create_order_from_cart(db, current_user.id, request_data)
    except (EmptyCartError, InvalidPromoCodeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except (
        RestaurantClosedError,
        DishUnavailableError,
        HighValueOrderConfirmationRequiredError,
    ) as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except GuardrailViolationError as exc:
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
