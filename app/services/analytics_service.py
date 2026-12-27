from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.enums import OrderStatus
from app.models.order import Order
from app.models.user_profile import UserProfile

IST = timezone(timedelta(hours=5, minutes=30))
COMPLETED_STATUSES = {
    OrderStatus.CONFIRMED,
    OrderStatus.PREPARING,
    OrderStatus.OUT_FOR_DELIVERY,
    OrderStatus.DELIVERED,
}
ACTIVE_PENDING_STATUSES = {OrderStatus.PENDING}


def _to_ist_date_str(dt: datetime) -> str:
    aware = dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    return aware.astimezone(IST).date().isoformat()


def get_user_spending_dashboard(
    db: Session,
    user_id: UUID,
    *,
    now_override: datetime | None = None,
) -> dict[str, Any]:
    """Compute personal food-spending analytics strictly from the authenticated user's orders.

    - Cancelled orders are strictly EXCLUDED from spending totals and averages.
    - Pending/confirmed/preparing/out_for_delivery/delivered non-cancelled orders are counted
      under active/completed spending with explicit status counts returned for transparency.
    - All date buckets use Asia/Kolkata (IST, UTC+05:30).
    """
    now_utc = now_override or datetime.now(timezone.utc)
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    now_ist = now_utc.astimezone(IST)
    today_ist = now_ist.date()
    week_start_date = today_ist - timedelta(days=6)
    month_start_date = today_ist - timedelta(days=29)

    profile = db.execute(
        select(UserProfile).where(UserProfile.user_id == user_id)
    ).scalar_one_or_none()
    per_order_budget = profile.default_budget if profile else 500

    stmt = (
        select(Order)
        .where(Order.user_id == user_id)
        .options(selectinload(Order.items), selectinload(Order.restaurant))
        .order_by(Order.created_at.asc())
    )
    all_orders = list(db.execute(stmt).scalars().all())

    cancelled_count = 0
    pending_count = 0
    delivered_count = 0
    counted_orders: list[Order] = []

    for order in all_orders:
        if order.status == OrderStatus.CANCELLED:
            cancelled_count += 1
            continue
        if order.status == OrderStatus.PENDING:
            pending_count += 1
        elif order.status == OrderStatus.DELIVERED:
            delivered_count += 1
        counted_orders.append(order)

    total_orders = len(counted_orders)
    total_spent = sum(o.total_amount for o in counted_orders)
    average_order_value = round(total_spent / total_orders) if total_orders > 0 else 0
    highest_order = (
        max(counted_orders, key=lambda o: o.total_amount) if counted_orders else None
    )

    # Time window aggregations (IST)
    week_spend = 0
    week_orders = 0
    month_spend = 0
    month_orders = 0

    daily_map: dict[str, dict[str, int]] = {}
    for offset in range(29, -1, -1):
        d_str = (today_ist - timedelta(days=offset)).isoformat()
        daily_map[d_str] = {"amount": 0, "orders": 0}

    rest_spend: dict[str, dict[str, Any]] = {}
    dish_freq: dict[str, dict[str, Any]] = {}
    orders_over_budget = 0

    for order in counted_orders:
        order_date = (
            order.created_at if order.created_at.tzinfo else order.created_at.replace(tzinfo=timezone.utc)
        ).astimezone(IST).date()
        date_str = order_date.isoformat()

        if order.total_amount > per_order_budget:
            orders_over_budget += 1

        if order_date >= week_start_date:
            week_spend += order.total_amount
            week_orders += 1
        if order_date >= month_start_date:
            month_spend += order.total_amount
            month_orders += 1
        if date_str in daily_map:
            daily_map[date_str]["amount"] += order.total_amount
            daily_map[date_str]["orders"] += 1

        order_restaurants_seen: set[str] = set()
        for item in order.items:
            item_rest_id = item.restaurant_id or order.restaurant_id
            item_rest_name = (
                item.restaurant_name
                or (order.restaurant.name if order.restaurant and item_rest_id == order.restaurant_id else item_rest_id)
            )
            r_entry = rest_spend.setdefault(
                item_rest_id,
                {
                    "restaurant_id": item_rest_id,
                    "restaurant_name": item_rest_name,
                    "order_count": 0,
                    "total_spent": 0,
                },
            )
            if item_rest_id not in order_restaurants_seen:
                r_entry["order_count"] += 1
                order_restaurants_seen.add(item_rest_id)
            # For single-restaurant orders, attribute the full order total (incl. tax/delivery).
            # For multi-restaurant orders, attribute each item's exact line_total to avoid double-counting.
            distinct_rest_count = len(
                {it.restaurant_id or order.restaurant_id for it in order.items}
            )
            if distinct_rest_count == 1:
                r_entry["total_spent"] += item.line_total if len(order.items) > 1 else order.total_amount
            else:
                r_entry["total_spent"] += item.line_total

            d_entry = dish_freq.setdefault(
                item.dish_id,
                {
                    "dish_id": item.dish_id,
                    "dish_name": item.dish_name,
                    "quantity_ordered": 0,
                    "total_spent": 0,
                },
            )
            d_entry["quantity_ordered"] += item.quantity
            d_entry["total_spent"] += item.line_total

        # Ensure single-restaurant multi-item orders include order-level fee/tax delta once
        distinct_rest_ids = {it.restaurant_id or order.restaurant_id for it in order.items}
        if len(distinct_rest_ids) == 1 and len(order.items) > 1:
            sole_rest_id = next(iter(distinct_rest_ids))
            items_sum = sum(it.line_total for it in order.items)
            rest_spend[sole_rest_id]["total_spent"] += order.total_amount - items_sum

    by_restaurant = sorted(
        rest_spend.values(), key=lambda x: (-x["total_spent"], -x["order_count"])
    )
    most_frequent_restaurant = (
        max(rest_spend.values(), key=lambda x: (x["order_count"], x["total_spent"]))
        if rest_spend
        else None
    )
    top_dishes = sorted(
        dish_freq.values(), key=lambda x: (-x["quantity_ordered"], -x["total_spent"])
    )[:8]

    # Build 7-day and 4-week series for clean dashboard charts
    weekly_series = [
        {"date": (today_ist - timedelta(days=i)).isoformat(), **daily_map[(today_ist - timedelta(days=i)).isoformat()]}
        for i in range(6, -1, -1)
    ]

    monthly_buckets: list[dict[str, Any]] = []
    for week_idx in range(3, -1, -1):
        end_d = today_ist - timedelta(days=week_idx * 7)
        start_d = end_d - timedelta(days=6)
        bucket_amount = 0
        bucket_orders = 0
        for offset in range(7):
            key = (start_d + timedelta(days=offset)).isoformat()
            if key in daily_map:
                bucket_amount += daily_map[key]["amount"]
                bucket_orders += daily_map[key]["orders"]
        monthly_buckets.append(
            {
                "label": f"{start_d.strftime('%d %b')}–{end_d.strftime('%d %b')}",
                "amount": bucket_amount,
                "orders": bucket_orders,
            }
        )

    # Budget utilization (compare average order value vs per-order budget, plus implied 30-day cap)
    estimated_monthly_target = per_order_budget * 10
    budget_utilization_pct = (
        round((average_order_value / per_order_budget) * 100, 1)
        if per_order_budget > 0 and total_orders > 0
        else 0.0
    )

    return {
        "timezone": "Asia/Kolkata",
        "methodology": (
            "Cancelled orders are excluded from all spending totals, averages, and charts. "
            "No refunded/failed order states exist in the current order lifecycle; pending orders "
            "are included in active spending and counted separately below."
        ),
        "has_orders": total_orders > 0,
        "summary": {
            "spending_this_week": week_spend,
            "orders_this_week": week_orders,
            "spending_this_month": month_spend,
            "orders_this_month": month_orders,
            "total_spending": total_spent,
            "total_orders": total_orders,
            "average_order_value": average_order_value,
            "highest_order": (
                {
                    "order_id": str(highest_order.id),
                    "total_amount": highest_order.total_amount,
                    "restaurant_id": highest_order.restaurant_id,
                    "restaurant_name": highest_order.restaurant.name
                    if highest_order.restaurant
                    else highest_order.restaurant_id,
                    "created_at": highest_order.created_at.isoformat(),
                }
                if highest_order
                else None
            ),
            "pending_orders_count": pending_count,
            "delivered_orders_count": delivered_count,
            "cancelled_orders_count": cancelled_count,
            "most_frequent_restaurant": most_frequent_restaurant,
        },
        "budget": {
            "per_order_budget": per_order_budget,
            "average_order_utilization_pct": budget_utilization_pct,
            "orders_over_budget": orders_over_budget,
            "monthly_reference_budget": estimated_monthly_target,
            "monthly_utilization_pct": (
                round((month_spend / estimated_monthly_target) * 100, 1)
                if estimated_monthly_target > 0
                else 0.0
            ),
        },
        "spending_by_restaurant": by_restaurant,
        "most_frequent_dishes": top_dishes,
        "charts": {
            "weekly_spending": weekly_series,
            "monthly_spending": monthly_buckets,
            "order_frequency": weekly_series,
        },
    }
