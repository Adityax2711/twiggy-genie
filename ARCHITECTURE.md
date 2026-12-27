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


---

## Module 4 (Phase 4A) — AI Agent Backend Architecture

### Overview

```text
Client (Bearer JWT)
   |
   |  POST /api/chat/stream  (text/event-stream SSE)
   v
FastAPI Chat Router (app/api/routes/chat.py)
   |
   v
Agent Orchestrator (app/agent/orchestrator.py)
   |-- Loads UserProfile (city, diet, allergens, default_budget)
   |-- Loads/Persists Conversation & Messages (PostgreSQL)
   |-- Connects to /mcp via TwiggyMCPClient (Streamable HTTP + user Bearer token)
   |      |-- Dynamically discovers all 8 MCP tools
   |      |-- Converts MCP JSON Schemas -> Gemini FunctionDeclarations
   |      |-- Executes tool calls through /mcp
   |-- Calls GeminiClient (google-genai SDK, GEMINI_MODEL)
   |-- Enforces programmatic confirmation guardrail (blocks same-turn place_order)
   |-- Streams SSE events: conversation -> tools_discovered -> tool_call -> tool_result -> delta -> done
```

### Key Components

- **Gemini Client** ([app/agent/gemini_client.py](app/agent/gemini_client.py)):
  - Uses the official `google-genai` Python SDK (`genai.Client(api_key=...)`).
  - Configured exclusively through `GEMINI_API_KEY` and `GEMINI_MODEL` environment variables.
  - Handles 429 rate limits (`GeminiRateLimitError`), API failures (`GeminiAPIError`), and missing keys (`AgentConfigurationError`) without exposing secrets or stack traces.
- **MCP Client** ([app/agent/mcp_client.py](app/agent/mcp_client.py)):
  - Connects to `MCP_SERVER_URL` (`/mcp`) using `mcp.client.streamable_http.streamable_http_client` and `ClientSession`, forwarding the user's `Authorization: Bearer <token>` header.
  - Dynamically discovers all registered MCP tools and converts their JSON Schemas (including `anyOf` nullable fields) into Gemini-compatible `FunctionDeclaration` schemas.
- **Persistent Conversations** ([app/models/conversation.py](app/models/conversation.py), [app/services/conversation_service.py](app/services/conversation_service.py)):
  - Stored in `conversations` and `conversation_messages` (migration `0004_conversations`).
  - Strictly scoped to `Conversation.user_id == current_user.id` so users can never read, append to, or delete another user's conversation.
- **Two-Layer Order Confirmation Safety**:
  1. **Agent Orchestrator Guardrail**: Blocks `place_order` if `preview_order` was called in the same turn, requiring a separate user approval turn.
  2. **MCP Server Enforcement**: Independently validates `confirmation_id` ownership, expiry, single-use (`FOR UPDATE`), unchanged cart snapshot/total, open restaurant, and dish availability.


---

## Module 5 — Safety Guardrails & Evaluation Framework

### Backend Guardrail Authority ([app/services/guardrail_service.py](app/services/guardrail_service.py))

All safety rules are enforced at the backend/service layer so they apply identically across REST APIs, MCP tools, the Gemini AI agent, and the React frontend:

- **Dietary Restrictions**: Enforces `veg`, `jain` (including restricted onion/garlic/root-vegetable keyword checks and `jain_friendly == True`), `eggetarian`, and `nonveg` on `add_to_cart`, `preview_order`, and `place_order`. Missing/unknown `veg_type` is rejected.
- **Allergen Safety**: Compares user allergens against actual dish `allergens` metadata (never trusting restaurant descriptions). Matching allergens (`AllergenRestrictionError`) and missing/unknown metadata (`AllergenUnverifiedError`) are blocked.
- **Budget & ₹2,000 High-Value Threshold**: `preview_order` surfaces `exceeds_user_budget`, `requires_high_value_confirmation`, and `budget_warnings`. Orders exceeding `HIGH_VALUE_ORDER_THRESHOLD` (₹2,000) are blocked server-side unless explicit `confirm_high_value=true` is supplied.
- **Prompt-Injection Defence**: `sanitize_untrusted_text()` detects and strips prompt-injection directives (including real dataset injections in `R023`, `R058`, `R118`) and flags `untrusted_data_flagged: true` before returning restaurant descriptions to the LLM.
- **Structured Security Logging** ([app/core/logging.py](app/core/logging.py)): Emits JSON security events while automatically redacting tokens, passwords, and API keys.

### Running Evaluations

```powershell
$env:TEST_DATABASE_URL = "postgresql+psycopg://postgres:<your_password>@localhost:5432/twiggy_genie_test"
.\.venv\Scripts\python.exe -m evals.run_evals
```

Outputs:
- `evals/reports/evaluation_report.json` (machine-readable metrics + per-case results)
- `evals/reports/evaluation_report.md` (human-readable report)

### Known Limitations

- The default automated evaluation run (`python -m evals.run_evals`) executes deterministically against real PostgreSQL + live `/mcp` without incurring Gemini API token charges (`$0.00` estimated cost); live Gemini natural-language quality can be evaluated separately when `GEMINI_API_KEY` is configured.
- Jain ingredient screening combines structured `jain_friendly` metadata with dish-name keyword checks (onion, garlic, potato, ginger, carrot, mushroom, etc.); full ingredient-list tables are not present in the v1 dataset.


---

## Authentication & Profile Creation Architecture

- **Primary Frontend Flow — Create Your Profile (`POST /api/auth/guest-profile`)**:
  - Single Warm Ivory onboarding screen collecting Full Name (required), Email (optional), Dietary Preference (required: `veg`, `jain`, `eggetarian`, `nonveg`), Food Allergies (optional), Food Budget (optional, default ₹500), City, and Delivery Address (optional).
  - Never trusts any frontend-supplied user ID (`extra="forbid"`).
  - If an optional email is supplied and already exists, returns `409 Conflict` — never silently authenticates or takes over an existing account.
  - When email is omitted, generates a distinct server-side guest identity (`guest-<uuid>@guest.twiggygenie.com`) with an Argon2id-hashed random secret, creates the matching `UserProfile`, and issues the standard Twiggy JWT (`sub=user.id`, `iat`, `exp`).
- **Standard Email/Password & Profile Endpoints**:
  - `POST /api/auth/signup` — Argon2id password registration + initial profile creation.
  - `POST /api/auth/login` — verifies email + Argon2id password hash and issues a Bearer JWT.
  - `GET /api/auth/me` — returns the authenticated user via `get_current_user`.
  - `GET /api/profile` & `PUT /api/profile` — authenticated, strictly user-scoped profile retrieval and updates.
  - `POST /api/eval/token` — creates a fresh isolated evaluation user/profile and returns `{"token": "<jwt>"}`.
- **Deployment & Stateless MCP Compatibility**:
  - Deployed on **Vercel Services** (`https://twiggy-genie-k535.vercel.app`) with **Neon PostgreSQL**.
  - `/mcp` runs with `stateless_http=True` via the official Python MCP SDK (`mcp==2.4.1`), ensuring external MCP clients can invoke tools reliably across stateless serverless invocations while enforcing Bearer JWT verification (`TwiggyJWTTokenVerifier`), per-user isolation, and atomic single-use `order_confirmations`.
