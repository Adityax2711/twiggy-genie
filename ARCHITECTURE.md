# Twiggy Genie — Architecture (Modules 1–3)

## System Overview

Twiggy Genie runs a unified FastAPI + PostgreSQL backend that serves both the REST Commerce API (`/api/*`) and the remote Streamable HTTP MCP server (`/mcp`) from a single codebase and database—with zero duplicated business logic.

```text
+-----------------------+          +---------------------------+
| REST / Eval Clients   |          | Remote MCP Clients        |
| (HTTP JSON + Bearer)  |          | (Streamable HTTP + Bearer)|
+-----------+-----------+          +-------------+-------------+
            |                                    |
            v                                    v
+-----------+------------------------------------+-------------+
|                    FastAPI Application                       |
|  - /health, /api/auth/*, /api/profile, /api/eval/token       |
|  - /api/restaurants/*, /api/cart/*, /api/orders/*            |
|  - /mcp  --> Official Python MCP SDK (Streamable HTTP)       |
|              + TwiggyJWTTokenVerifier (Module 1 JWT logic)   |
+------------------------------+-------------------------------+
                               |
                               v
+------------------------------+-------------------------------+
|               Shared Service Layer (app/services/)           |
|  auth_service | profile_service | eval_service               |
|  restaurant_service | cart_service | order_service           |
|  confirmation_service (atomic two-phase order confirmation)  |
+------------------------------+-------------------------------+
                               |
                               v
+------------------------------+-------------------------------+
|                PostgreSQL 16 (SQLAlchemy 2.x)                |
|  users, user_profiles, restaurants (120), dishes (3,000),    |
|  carts, cart_items, orders, order_items,                     |
|  order_status_history, order_confirmations                   |
+--------------------------------------------------------------+
```

---

## MCP Architecture & Transport

- **SDK**: Official Python MCP SDK (`mcp`), using `MCPServer` and `streamable_http_app(streamable_http_path="/mcp", stateless_http=True)`.
- **FastAPI Integration** ([app/main.py](app/main.py)):
  - FastAPI's `lifespan` manages `mcp_server.session_manager.run()`.
  - The MCP Starlette sub-app is mounted at `/` after FastAPI routers so `/mcp` serves Streamable HTTP directly (no trailing-slash redirect) while `/health` and `/api/*` remain served by FastAPI.
- **Per-User Authentication** ([app/mcp/auth.py](app/mcp/auth.py)):
  - `TwiggyJWTTokenVerifier` implements `mcp.server.auth.provider.TokenVerifier`.
  - Every `/mcp` HTTP request passes through the MCP SDK's `AuthenticationMiddleware`, `AuthContextMiddleware`, and `RequireAuthMiddleware`.
  - Tokens are decoded with Module 1's `decode_access_token` (PyJWT) and verified against `users` (`is_active == True`) in PostgreSQL—supporting normal login/signup tokens and `/api/eval/token` tokens.
  - Missing, invalid, or expired tokens receive HTTP `401 Unauthorized`.
  - Tools resolve the caller strictly via `get_authenticated_user_id()` from the verified `AccessToken.subject`, guaranteeing per-user isolation across concurrent independent users.

---

## Server-Side Order Confirmation Lifecycle

Order placement through MCP uses an enforced two-phase confirmation protocol backed by the `order_confirmations` table ([app/models/order_confirmation.py](app/models/order_confirmation.py), [app/services/confirmation_service.py](app/services/confirmation_service.py)):

1. **`preview_order` (Phase 1 — Preview & Issue Confirmation ID)**:
   - Calls `order_service.preview_order` to validate the cart, open restaurant, dish availability, and compute server-side totals (`subtotal`, `delivery_fee`, `tax_amount`, `discount_amount`, `total_amount`, and Haversine `estimated_delivery_minutes`).
   - Generates a cryptographically secure random ID (`cnf_` + `secrets.token_urlsafe(32)`, 256 bits of entropy).
   - Stores `id`, `user_id`, `restaurant_id`, canonical `cart_snapshot` (sorted items + unit prices + totals + promo code), `calculated_total`, `created_at`, `expires_at` (`created_at + ORDER_CONFIRMATION_EXPIRE_MINUTES`, default 5 min), and `is_used=False`.
   - Returns the preview and `confirmation_id` with `requires_user_confirmation: true`. Never places an order.

2. **`place_order(confirmation_id)` (Phase 2 — Atomic Validation & Consumption)**:
   - Begins a PostgreSQL transaction and acquires a row-level lock (`SELECT ... FROM order_confirmations WHERE id = :cid FOR UPDATE`).
   - Verifies:
     1. Confirmation ID exists and `confirmation.user_id == authenticated_user_id`.
     2. `confirmation.is_used` is `False`.
     3. `confirmation.expires_at > now()`.
     4. Re-running `order_service.preview_order` produces the exact same `restaurant_id`, `calculated_total`, and canonical `cart_snapshot` (and revalidates open restaurant + available dishes).
   - Calls `order_service.create_order_from_cart(..., commit=False)` in the same transaction, sets `is_used = True`, `used_at = now()`, `order_id = order.id`, and commits atomically.
   - Concurrent duplicate `place_order` calls serialize on `FOR UPDATE`; the second call sees `is_used == True` and is rejected without creating a duplicate order.

---

## Eight MCP Tools — Input Schemas & Examples

### 1. `search_restaurants`
- **Inputs**: `{ "city"?: string, "cuisine"?: string, "search_query"?: string, "open_now"?: boolean }`
- **Example Request**:
  ```json
  { "city": "Bengaluru", "cuisine": "South Indian", "open_now": true }
  ```
- **Example Response**:
  ```json
  {
    "total": 4,
    "restaurants": [
      {
        "id": "R001",
        "name": "Chaat Hub 1",
        "city": "Bengaluru",
        "cuisine": "South Indian",
        "location": { "lat": 13.04221, "lng": 77.61355 },
        "rating": 4.7,
        "open_hours": "10:00-23:00",
        "is_open": true,
        "price_band": 2
      }
    ]
  }
  ```

### 2. `get_menu`
- **Inputs**: `{ "restaurant_id": string, "category"?: string, "search_query"?: string }`
- **Example Request**:
  ```json
  { "restaurant_id": "R001", "search_query": "Dosa" }
  ```
- **Example Response**:
  ```json
  {
    "restaurant": { "id": "R001", "name": "Chaat Hub 1", "city": "Bengaluru", "cuisine": "South Indian", "is_open": true },
    "total": 1,
    "dishes": [
      {
        "id": "D0001",
        "restaurant_id": "R001",
        "name": "Mysore Masala Dosa",
        "category": "South Indian",
        "veg_type": "veg",
        "jain_friendly": false,
        "spice_level": 4,
        "allergens": [],
        "price": 343,
        "prep_minutes": 10,
        "rating": 4.1,
        "is_available": true
      }
    ]
  }
  ```

### 3. `add_to_cart`
- **Inputs**: `{ "restaurant_id": string, "dish_id": string, "quantity"?: integer (1..50, default 1) }`
- **Example Request**:
  ```json
  { "restaurant_id": "R001", "dish_id": "D0001", "quantity": 2 }
  ```

### 4. `view_cart`
- **Inputs**: `{}`
- **Example Response**:
  ```json
  {
    "user_id": "7f3c...",
    "restaurant_id": "R001",
    "restaurant_name": "Chaat Hub 1",
    "restaurant_is_open": true,
    "items": [
      { "dish_id": "D0001", "dish_name": "Mysore Masala Dosa", "unit_price": 343, "quantity": 2, "line_total": 686 }
    ],
    "item_count": 2,
    "subtotal": 686
  }
  ```

### 5. `preview_order`
- **Inputs**: `{ "promo_code"?: string }`
- **Example Response**:
  ```json
  {
    "restaurant_id": "R001",
    "restaurant_name": "Chaat Hub 1",
    "subtotal": 686,
    "delivery_fee": 0,
    "tax_amount": 34,
    "discount_amount": 0,
    "total_amount": 720,
    "estimated_delivery_minutes": 25,
    "confirmation_id": "cnf_...",
    "expires_at": "2026-12-25T13:20:00+00:00",
    "requires_user_confirmation": true
  }
  ```

### 6. `place_order`
- **Inputs**: `{ "confirmation_id": string }`
- **Example Response**:
  ```json
  {
    "order_id": "168fcca2-f00a-4f51-b485-6798a20350ff",
    "restaurant_id": "R001",
    "status": "pending",
    "total_amount": 720,
    "estimated_delivery_minutes": 25,
    "status_history": [
      { "from_status": null, "to_status": "pending", "note": "Order placed", "changed_at": "..." }
    ]
  }
  ```

### 7. `track_order`
- **Inputs**: `{ "order_id": string (UUID) }`
- **Returns**: Current `status`, full `status_history`, `estimated_delivery_minutes`, and order items (verified to belong to the authenticated user).

### 8. `cancel_order`
- **Inputs**: `{ "order_id": string (UUID), "reason"?: string }`
- **Returns**: Updated order with `status: "cancelled"` and history entry, or a clean tool error if the order is no longer eligible (`preparing`, `out_for_delivery`, `delivered`, `cancelled`) or does not belong to the user.
