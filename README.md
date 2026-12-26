# Twiggy Genie

AI-powered food ordering backend built with **FastAPI**, **PostgreSQL**, **SQLAlchemy 2.x**, **Alembic**, and a remote **Model Context Protocol (MCP)** server using the official Python MCP SDK (`mcp`) over **Streamable HTTP** (`/mcp`).

---

## Modules Implemented

- **Module 1 — Auth (Phone + OTP + Legacy Email), User Profiles & Eval Token**: Primary Indian mobile `+91` Phone OTP login (`POST /api/auth/otp/request`, `POST /api/auth/otp/verify`, `POST /api/profile/complete`) with swappable SMS provider (`dev` / `MSG91`), Argon2id legacy auth, JWT Bearer auth, `/api/profile`, `/api/eval/token`, `/health`.
- **Module 2 — Twiggy Commerce API**: PostgreSQL schema & idempotent seed importer (`120` restaurants, `3,000` dishes from `twiggy dataset/twiggy_genie_v1/`), restaurant/menu search, user-isolated carts, server-side pricing & ETA preview, order placement, and order status lifecycle tracking.
- **Module 3 — Twiggy MCP Server**: Official Python MCP SDK Streamable HTTP server mounted at `/mcp`, per-user JWT Bearer authentication, **8 commerce MCP tools**, and atomic single-use server-side order confirmation IDs (`order_confirmations`).
- **Module 4 (Phase 4A & 4B) — AI Agent Backend & Warm Ivory React Frontend**: Gemini-powered food-ordering agent (`google-genai`) connecting dynamically to `/mcp`, persistent PostgreSQL conversations, SSE streaming (`POST /api/chat/stream`), and a light Warm Ivory React + TypeScript dashboard (`frontend/`).
- **Module 5 — Safety Guardrails & Evaluation Framework**: Backend-enforced dietary (`veg`, `jain` + root/allium ingredient checks, `eggetarian`, `nonveg`), allergen (known + unverified metadata), budget & mandatory ₹2,000 high-value confirmation guardrails, prompt-injection detection/sanitization for untrusted restaurant descriptions, structured security logging, and a 26-scenario evaluation suite (`evals/run_evals.py`).

---

## Local Setup

### 1. Create and activate virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
```

### 2. Configure environment variables

Copy `.env.example` to `.env` (never commit `.env`):

```powershell
Copy-Item .env.example .env
```

Required variables in `.env`:

| Variable | Description | Example |
|---|---|---|
| `DATABASE_URL` | PostgreSQL connection URL (`psycopg` v3) | `postgresql+psycopg://postgres:<password>@localhost:5432/twiggy_genie` |
| `TEST_DATABASE_URL` | Isolated test database URL for `pytest` | `postgresql+psycopg://postgres:<password>@localhost:5432/twiggy_genie_test` |
| `JWT_SECRET_KEY` | Random secret key (≥ 32 chars) | `python -c "import secrets; print(secrets.token_hex(32))"` |
| `JWT_ALGORITHM` | JWT signing algorithm | `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Access token lifetime (minutes) | `60` |
| `ORDER_CONFIRMATION_EXPIRE_MINUTES` | MCP `preview_order` confirmation ID TTL (minutes) | `5` |
| `GEMINI_API_KEY` | Google Gemini API key (keep secret in `.env`) | `<your-gemini-api-key>` |
| `GEMINI_MODEL` | Configurable Gemini model name | `gemini-3.5-flash` |
| `MCP_SERVER_URL` | Streamable HTTP URL for the MCP server | `http://127.0.0.1:8000/mcp` |
| `MCP_REQUEST_TIMEOUT_SECONDS` | Timeout for MCP client calls (seconds) | `15.0` |
| `AGENT_MAX_TOOL_ROUNDS` | Max sequential tool-calling rounds per turn | `8` |

### 3. Create PostgreSQL databases, migrate, and seed

```powershell
createdb -h localhost -p 5432 -U postgres twiggy_genie
createdb -h localhost -p 5432 -U postgres twiggy_genie_test

.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m app.db.seed
```

The seed script is idempotent and verifies exact counts: **120 restaurants** and **3,000 dishes**.

### 4. Run the server

```powershell
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000
```

- Health check: `GET http://127.0.0.1:8000/health`
- REST API docs: `http://127.0.0.1:8000/docs`
- Remote MCP endpoint (Streamable HTTP): `http://127.0.0.1:8000/mcp`

---

## MCP Endpoint & Authentication (`/mcp`)

Every request to `/mcp` must include a valid Module 1 JWT Bearer token:

```http
Authorization: Bearer <jwt_access_token>
```

Tokens can be obtained via `POST /api/auth/login`, `POST /api/auth/signup`, or `POST /api/eval/token`. Missing, invalid, or expired tokens are rejected with `401 Unauthorized`. All cart, confirmation, and order tools scope strictly to the authenticated user from the verified JWT—user IDs are never accepted as tool arguments.

---

## Registered MCP Tools (8)

| # | Tool | Inputs | Description |
|---|---|---|---|
| 1 | `search_restaurants` | `city?`, `cuisine?`, `search_query?`, `open_now?` | Search restaurants in PostgreSQL with location, rating, and availability. |
| 2 | `get_menu` | `restaurant_id`, `category?`, `search_query?` | Retrieve dishes with prices, categories, `veg_type`, `jain_friendly`, `allergens`, and availability. |
| 3 | `add_to_cart` | `restaurant_id`, `dish_id`, `quantity=1` | Validate dish/restaurant match, availability, quantity, and single-restaurant cart rules; compute prices server-side. |
| 4 | `view_cart` | *(none)* | Return authenticated user's cart, items, quantities, and subtotal. |
| 5 | `preview_order` | `promo_code?` | Preview server-calculated totals & ETA and persist a cryptographically secure, time-limited, single-use `confirmation_id`. Never places an order. |
| 6 | `place_order` | `confirmation_id` | Atomically lock & validate `confirmation_id` (owner, expiry, unused, unchanged cart, restaurant open, dishes available), place order, and clear cart. |
| 7 | `track_order` | `order_id` | Return current order status, status history, and estimated delivery minutes (owner-scoped). |
| 8 | `cancel_order` | `order_id`, `reason?` | Cancel order if still eligible (`pending` or `confirmed`) using Module 2 rules. |

---

## Connecting an External MCP Client

1. Obtain a Bearer token:
   ```powershell
   curl -X POST http://127.0.0.1:8000/api/eval/token `
     -H "Content-Type: application/json" `
     -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
   ```
2. Configure any Streamable HTTP MCP client (MCP Inspector, Claude Desktop / Cursor remote MCP, or Python `mcp.client.streamable_http.streamable_http_client`):
   - **Transport**: Streamable HTTP
   - **URL**: `http://127.0.0.1:8000/mcp`
   - **Headers**:
     ```json
     {
       "Authorization": "Bearer <token>"
     }
     ```

---

## Running Tests

```powershell
$env:TEST_DATABASE_URL = "postgresql+psycopg://postgres:<password>@localhost:5432/twiggy_genie_test"
.\.venv\Scripts\pytest.exe
```

---

## AI Agent Streaming Chat API (Phase 4A)

| Method & Path | Auth | Description |
|---|---|---|
| `POST /api/chat/stream` | Bearer JWT | Streams SSE events (`conversation`, `tools_discovered`, `tool_call`, `tool_result`, `delta`, `done`, `error`) while Gemini orchestrates live MCP tool calls |
| `GET /api/chat/conversations` | Bearer JWT | Lists the authenticated user's saved conversations |
| `GET /api/chat/conversations/{conversation_id}` | Bearer JWT | Retrieves a user-scoped conversation with full message history |
| `DELETE /api/chat/conversations/{conversation_id}` | Bearer JWT | Deletes a user-scoped conversation |

See [ARCHITECTURE.md](ARCHITECTURE.md) for detailed architecture, confirmation ID lifecycle, agent workflow, and example MCP tool requests/responses.


---

## MSG91 OTP Widget Integration

Twiggy Genie uses the official **MSG91 OTP Widget Web SDK** (`https://verify.msg91.com/otp-provider.js` with `exposeMethods: true`) on the frontend and verifies the returned MSG91 JWT server-side via `POST https://control.msg91.com/api/v5/widget/verifyAccessToken`.

### Required Environment Variables (never commit `.env` or `frontend/.env`)

**Backend (`.env`)**:
```env
MSG91_AUTH_KEY=<your-msg91-auth-key>
MSG91_WIDGET_ID=<your-msg91-widget-id>
```

**Frontend (`frontend/.env`)**:
```env
VITE_MSG91_WIDGET_ID=<your-msg91-widget-id>
VITE_MSG91_TOKEN_AUTH=<your-msg91-token-auth>
```

### MSG91 Dashboard & Localhost Requirements
- Whitelist `localhost` / `127.0.0.1` (or disable strict domain restriction during local testing) in your MSG91 OTP Widget settings.
- If CAPTCHA is enabled on your MSG91 Widget, disable it for custom-UI localhost testing or attach a CAPTCHA container ID.
- Ensure your MSG91 Auth Key has IP whitelisting disabled (or includes your local public IP) so the backend can reach `https://control.msg91.com/api/v5/widget/verifyAccessToken`.
