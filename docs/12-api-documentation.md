# 12 — API Documentation

Theory-based reference of every active REST endpoint verified in the repository routers. Interactive OpenAPI documentation is also served by FastAPI at `/docs` during local runs.

All protected endpoints require an `Authorization: Bearer <jwt>` header.

---

## Health & Platform

| Method | Path | Auth | Responsibility |
| --- | --- | --- | --- |
| GET | `/health` | Public | Verifies API liveness and database connectivity |

---

## Authentication (`/api/auth`) & Evaluator Token (`/api/eval`)

| Method | Path | Auth | Responsibility |
| --- | --- | --- | --- |
| POST | `/api/auth/guest-profile` | Public | Creates an isolated guest user and profile (no password), rejects duplicate email, returns user, profile, and JWT |
| POST | `/api/auth/signup` | Public | Registers a standard email + Argon2id password account with initial profile and returns JWT |
| POST | `/api/auth/login` | Public | Verifies email and password hash and returns a JWT access token |
| GET | `/api/auth/me` | Bearer JWT | Returns the authenticated caller's account summary |
| POST | `/api/eval/token` | Public | Issues an isolated evaluator user + profile + JWT for automated testing |

---

## User Profile (`/api/profile`)

| Method | Path | Auth | Responsibility |
| --- | --- | --- | --- |
| GET | `/api/profile` | Bearer JWT | Returns the authenticated user's saved dining preferences and delivery address |
| PUT | `/api/profile` | Bearer JWT | Updates profile fields (name, city, address, diet, allergens, preferred cuisines, spice preference, budget) |
| POST | `/api/profile` | Bearer JWT | Creates or updates the authenticated user's profile record |

---

## Restaurants & Menus (`/api/restaurants`)

| Method | Path | Auth | Responsibility |
| --- | --- | --- | --- |
| GET | `/api/restaurants` | Public | Lists and filters kitchens by city, cuisine, open flag, search text, minimum rating, price band, pagination |
| GET | `/api/restaurants/{restaurant_id}` | Public | Returns details for a single restaurant |
| GET | `/api/restaurants/{restaurant_id}/menu` | Public | Returns a kitchen's menu filtered by category, veg type, Jain flag, allergens, max price, availability, or search |

---

## Cart (`/api/cart`)

| Method | Path | Auth | Responsibility |
| --- | --- | --- | --- |
| GET | `/api/cart` | Bearer JWT | Returns grouped multi-restaurant cart plus backend-calculated estimated delivery fee, GST, and total |
| POST | `/api/cart/items` | Bearer JWT | Validates dish, open kitchen, availability, quantity, and diet/allergens; adds item alongside any existing restaurants |
| PUT | `/api/cart/items/{dish_id}` | Bearer JWT | Updates quantity (0 deletes item) after revalidating dish restaurant open status, availability, and safety |
| DELETE | `/api/cart/items/{dish_id}` | Bearer JWT | Removes a single item without affecting items from other restaurants |
| DELETE | `/api/cart` | Bearer JWT | Clears all items from the authenticated user's cart |

---

## Orders & Confirmation (`/api/orders`)

| Method | Path | Auth | Responsibility |
| --- | --- | --- | --- |
| POST | `/api/orders/preview` | Bearer JWT | Calculates authoritative grouped totals, single delivery fee, 5% GST, promo discount, ETA, budget warnings; optionally issues single-use confirmation token |
| POST | `/api/orders/confirm` | Bearer JWT | Strictly requires and atomically consumes a valid confirmation token (plus high-value approval above ₹2,000) to place an order |
| POST | `/api/orders` | Bearer JWT | Legacy-compatible order placement endpoint; consumes confirmation token when provided and enforces all safety/pricing rules |
| GET | `/api/orders` | Bearer JWT | Lists paginated orders owned by the caller (newest first) with restaurant names and group metadata |
| GET | `/api/orders/{order_id}` | Bearer JWT | Returns complete order details, per-restaurant bill breakdown, and status history (owner-only) |
| POST | `/api/orders/{order_id}/reorder` | Bearer JWT | Revalidates past order items per kitchen open status, availability, current prices, and safety; merges into cart by default without placing an order |
| POST | `/api/orders/{order_id}/status` | Bearer JWT | Advances an order along permitted lifecycle transitions and appends status history |
| POST | `/api/orders/{order_id}/cancel` | Bearer JWT | Cancels an eligible pending or confirmed order with optional note (returns conflict otherwise) |

---

## Intelligence & Analytics (`/api`)

| Method | Path | Auth | Responsibility |
| --- | --- | --- | --- |
| GET | `/api/recommendations` | Bearer JWT | Returns seven safety-filtered personalized sections computed from a single batched catalog scan |
| GET | `/api/discover/dishes` | Bearer JWT | Searches and ranks safe available dishes by city, cuisine, keyword, price cap, rating, spice, and sort mode |
| GET | `/api/compare/restaurants` | Bearer JWT | Compares kitchens side by side using a single batched dish lookup with best-match rationale |
| GET | `/api/compare/dishes` | Bearer JWT | Compares dishes side by side with estimated total cost, safety status, and explicit unverified allergen flags |
| GET | `/api/analytics/spending` | Bearer JWT | Returns IST weekly/monthly spending, averages, highest order, top kitchens/dishes, and budget utilization (excludes cancelled orders) |

---

## AI Chat & Conversations (`/api/chat`)

| Method | Path | Auth | Responsibility |
| --- | --- | --- | --- |
| POST | `/api/chat/stream` | Bearer JWT | Streams SSE events while the AI agent runs live MCP tool calls with Gemini primary and Groq fallback |
| GET | `/api/chat/conversations` | Bearer JWT | Lists saved conversations belonging to the caller |
| GET | `/api/chat/conversations/{conversation_id}` | Bearer JWT | Retrieves a conversation and full message/tool trace for card restoration |
| DELETE | `/api/chat/conversations/{conversation_id}` | Bearer JWT | Deletes an owned conversation |

---

## Common HTTP Status Semantics

| Status | Meaning |
| --- | --- |
| `200` / `201` | Successful query/mutation or resource creation |
| `204` | Successful deletion with empty body |
| `400` | Invalid promo code or empty cart during preview/placement |
| `401` | Missing, invalid, or expired Bearer JWT |
| `403` | Inactive user account |
| `404` | Missing resource or record owned by another user |
| `409` | Closed kitchen, out-of-stock dish, duplicate email, invalid status transition, expired/reused/changed confirmation token, or missing high-value approval |
| `422` | Schema validation error or dietary/allergen guardrail violation |
