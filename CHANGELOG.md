# Changelog

All notable verified milestones for Twiggy Genie are recorded below in reverse chronological order. Entries reflect actual commits on the main branch.

---

## 2026-12-27 — Documentation & Competition Readiness

- **Comprehensive Documentation Suite:** Rewrote root README and added sixteen theory-based technical guides under the docs directory, plus license, contributing guidelines, changelog, and asset directory guidance. Superseded the outdated Modules 1–3 architecture summary with a full-stack architecture document.

## 2026-12-27 — Commit `5d994f5` — Full-Stack Performance Optimization

- **Backend Round-Trip Elimination:** Embedded backend-calculated estimated tax, delivery fee, and total directly inside cart responses; flattened cart loading from five cascading queries to at most two flat SQL queries; removed redundant post-commit cart re-reads and profile/confirmation refreshes.
- **Query Fixes:** Replaced the restaurant comparison N+1 dish lookup with a single batched query and consolidated recommendation generation from six sequential scans into one unified scan.
- **Frontend Responsiveness:** Skipped four redundant startup requests after new guest profile creation, removed automatic passive order-preview calls after every cart click, added 280 ms debouncing for restaurant and menu search, reused preloaded restaurants across tabs, added an in-memory dashboard menu cache, and introduced a global single-logout handler for expired mid-session tokens.
- **Code Splitting:** Lazy-loaded six secondary tabs, reducing the initial JavaScript bundle from 383.74 kB to 324.17 kB.
- **Correctness Fix:** Synchronized the in-memory cart item collection after clearing the cart so sequential reorder replacement writes new items reliably.

## 2026-12-27 — Commit `e7cc5a5` — Universal Multi-Restaurant Cart & Orders

- **Multi-Restaurant Architecture:** Removed single-restaurant restrictions across cart, preview, checkout, confirmation snapshot, reorder, and MCP descriptions while keeping all eight exact MCP tool names and schemas intact.
- **Non-Destructive Migration `0007_multi_restaurant_cart`:** Added nullable restaurant metadata columns to cart items and order items with safe backfill.
- **Single Order-Level Pricing:** Preserved one combined delivery fee (free at or above ₹500, otherwise ₹40) and one combined 5% GST to prevent duplicate charges.
- **Grouped UI & Analytics:** Grouped cart, checkout preview, and order details by restaurant with per-restaurant subtotals, and updated spending analytics to attribute multi-restaurant item totals per kitchen without double-counting.

## 2026-12-27 — Commit `80353e2` — Cancel Order Frontend Hardening

- Added a confirmation modal with optional cancellation reason before cancelling eligible pending or confirmed orders.
- Added clear disabled states and tooltip explanations for preparing, out-for-delivery, delivered, and already-cancelled orders.
- Added cancellation eligibility controls inside expanded order details and refreshed status on both success and failure.
- Added explicit test coverage for pending cancellation, double cancellation, preparing-state rejection, and cross-user prevention.

## 2026-12-27 — Commit `e4ee79b` — Order History, Details & Safe Reorder

- Added eager-loaded restaurant names across order responses and reorder notices.
- Added loading skeletons, retryable error banners, active/past filter tabs, and expandable order details showing full IDs, itemized pricing, bill breakdowns, notes, and status history.
- Added five database-backed tests for empty history, ordering, partial/unavailable reorder, price changes, dietary revalidation, and explicit checkout confirmation.

## 2026-12-27 — Commit `d772eae` — Cross-Restaurant Conflict Modal (Superseded by `e7cc5a5`)

- Introduced a temporary confirmation modal for single-restaurant cart conflicts prior to implementing the Universal Multi-Restaurant Cart.

## 2026-12-27 — Commit `d004f52` — Allergen UNVERIFIED Badge Fix

- Treated both unknown and unverified allergen markers as unverified in comparison services and ensured the comparison interface displays UNVERIFIED instead of Safe whenever allergen verification is false.

## 2026-12-27 — Commits `d4a06c4` & `91422fc` — Safe AI Chat Table Rendering

- Added safe structured Markdown rendering for AI chat responses with aligned tables, bold/italic text, lists, and automatic splitting of merged dish-and-restaurant cells.

## 2026-12-27 — Commits `2121c61` & `2dfa893` — AI Payload Compaction & Fallback Resilience

- Compacted multi-menu payloads returned to language models by approximately 70% while retaining safety and ranking metadata.
- Added resilient Gemini-to-Groq fallback handling and mapped dietary keywords inside menu search queries to structured vegetarian and Jain filters without altering MCP schemas.

## 2026-12-27 — Commit `958c5a9` — Stage 2 Smart AI Food Assistant

- Added natural-language intent understanding, contextual multi-turn reference resolution, recommendation card generation, SSE recommendation payloads, and fifteen dedicated assistant tests.

## 2026-12-27 — Commits `f134c0f` & `24a47c9` — Module 8 Intelligence & Serverless Compatibility

- Added personalized recommendations, dish discovery, restaurant/dish comparison, IST food-spending analytics, safe reordering, confirmation-bound checkout, and additive preference columns (`0006_user_food_preferences`) with idempotent Vercel startup compatibility.

## 2026-12-27 — Commit `15a48c1` — Warm Cream Food-Commerce Frontend Redesign

- Delivered a light, responsive React dashboard with warm cream backgrounds, golden accents, green checkout actions, category discovery, circular dish cards, persistent desktop cart rail / mobile bottom sheet, and floating Genie AI drawer.

## Earlier Foundation Milestones

- **Modules 1–5 (`19fb742`, `3e97c99`, `8edc792`, `649e803`, `a580ad9`):** Passwordless guest profile onboarding, Argon2id email/password authentication, PostgreSQL commerce schema and seed importer (120 kitchens, 3,000 dishes), official Python MCP SDK over stateless Streamable HTTP, Vercel Services routing with Neon auto-discovery, and dietary/allergen/budget/prompt-injection guardrails.
