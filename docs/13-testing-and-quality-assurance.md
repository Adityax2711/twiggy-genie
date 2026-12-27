# 13 — Testing and Quality Assurance

All test results recorded below reflect actual executions performed against an isolated local PostgreSQL 16 test database (`twiggy_genie_test`), never touching the production Neon database or the local development database.

---

## Test Suite Inventory (92 Tests Across 18 Files)

| Test File | Coverage Area |
| --- | --- |
| `test_health.py` | Health endpoint and database readiness |
| `test_auth.py` | Signup, duplicate rejection, login, invalid credentials, `/me`, unauthorized access |
| `test_guest_profile.py` | Guest onboarding, isolated users, duplicate-email takeover prevention, user-ID rejection, JWT with AI/MCP |
| `test_eval.py` | Evaluator token creation, isolation, diet enum acceptance and invalid rejection |
| `test_profile.py` | Profile retrieval, update, cross-user isolation |
| `test_seed.py` | Exact 120-restaurant / 3,000-dish counts and idempotency |
| `test_restaurants.py` | Restaurant listing, filtering, details, not-found handling, menu filters |
| `test_cart.py` | Cart CRUD, closed kitchen & unavailable dish rejection, cross-user isolation |
| `test_multi_restaurant_cart.py` | Multi-cuisine carts, Veg + Non-Veg coexistence + Veg guardrail block, 3-kitchen cart, cross-restaurant updates/removals, single GST/delivery math, confirm, multi-kitchen reorder with closed kitchen, unavailable handling |
| `test_orders.py` | Pricing tamper protection, closed/unavailable blocking, full lifecycle, cancellation rules, cross-user isolation |
| `test_order_history_reorder.py` | Empty history, descending order, restaurant names, details, partial/all-unavailable reorder, price changes, dietary revalidation, pending/double/preparing cancellation, cross-user prevention |
| `test_guardrails.py` | All four diets + Jain restrictions, known/unverified allergens, budget & ₹2,000 high-value enforcement, prompt-injection detection |
| `test_mcp.py` | Bearer auth, **exact 8 MCP tool discovery**, restaurant/menu tools, multi-restaurant cart isolation, confirmation safety, tracking, cancellation, concurrent duplicate placement prevention |
| `test_agent.py` | Gemini config, dynamic MCP schema conversion, streaming multi-tool sequence, conversation isolation, expired confirmation, MCP/LLM failure handling |
| `test_module8_unit.py` | Allergen synonyms, unverified blocks, diets, 5 prompt-injection phrases, cost math, transparent scoring, payload compaction |
| `test_module8_intelligence.py` | Strict confirmation token lifecycle, reorder/spending analytics isolation, recommendations, comparison, discovery, preferences |
| `test_stage2_assistant.py` | 15 scenarios covering veg under budget, spicy, Jain, eggetarian, allergen synonyms, unverified, cheapest rated, location honesty, unavailable items, empty results, multi-turn context, ambiguity, prompt injection, isolation, fallback |
| `test_live_eval_and_fallback.py` | Local uncommitted suite covering Gemini-to-Groq fallback, missing keys, secret redaction, and live evaluation scoring |

---

## Verified Milestone Results

| Commit / Stage | Backend Suite | Frontend Build | Key Notes |
| --- | --- | --- | --- |
| `e4ee79b` (Order History & Reorder) | **89 passed, 0 failed** (41.39 s) | Passed (0 errors) | Full suite including live local MCP & agent servers |
| `80353e2` (Cancel Order Modal) | **9/9 targeted passed** (8.27 s) | Passed (0 errors) | Order history, reorder, and cancellation regression checks |
| `e7cc5a5` (Multi-Restaurant Cart) | **91 passed, 1 test-helper issue → fixed & 2/2 passed** (total 92/92) | Passed (0 errors) | Alembic `0007_multi_restaurant_cart` migrated cleanly |
| `5d994f5` (Performance Stages A–C) | **91 passed, 1 real bug caught → fixed & 9/9 targeted passed** (total 92/92) | Passed (0 errors, code-split) | Caught & fixed in-memory `cart.items` sync bug after `clear_cart()` inside `reorder_previous_order_to_cart` |

---

## Production Smoke Verification (Read-Only)

- Live health endpoint returns HTTP `200 OK` confirming both API and database availability.
- Unauthenticated MCP requests return HTTP `401 Unauthorized` with standard Bearer challenge metadata.
- Restaurant catalog endpoint returns `total: 120` over HTTPS.
- Unauthenticated order history requests return HTTP `401 Unauthorized`.
- Deployed HTML bundle hashes match the local production build for commit `5d994f5` (`index-UFqXLHi9.js` / `index-Dbi0mFJY.css`).

*(Note: Real production order placement was intentionally skipped during read-only audits.)*

---

## Evaluation Framework Status

The repository contains deterministic and live evaluation tooling under the `evals/` directory. Local uncommitted evaluation artifacts (`evals/run_evals.py`, report files, live test cases, and `tests/test_live_eval_and_fallback.py`) are preserved untouched locally and are excluded from production commits unless explicitly approved.
