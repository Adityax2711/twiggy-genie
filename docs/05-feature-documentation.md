# 05 — Feature Documentation

All 17 platform capabilities are documented below with their actual implementation status verified against the repository at commit `5d994f5`.

---

## Feature Coverage Matrix

| # | Feature | Status | Primary Surface |
| --- | --- | --- | --- |
| 1 | Authentication & Guest Access | Implemented & Live | Auth screen, REST auth API |
| 2 | Restaurant Discovery | Implemented & Live | Discover & Kitchens tabs |
| 3 | Menu Browsing | Implemented & Live | Kitchens menu view, MCP |
| 4 | AI Food Assistant | Implemented & Live | Genie AI page & floating drawer |
| 5 | Contextual Recommendations | Implemented & Live | SSE chat cards & For You tab |
| 6 | Cart Operations (Multi-Restaurant) | Implemented & Live | Persistent rail / mobile sheet, MCP |
| 7 | Pricing & Bill Calculation | Implemented & Live | Backend cart & order services |
| 8 | Order Preview & Confirmation | Implemented & Live | Checkout review modal, MCP |
| 9 | Order Placement | Implemented & Live | Confirmation endpoint, MCP |
| 10 | Order History & Details | Implemented & Live | Orders tab with expandable breakdown |
| 11 | Order Tracking | Implemented & Live | Five-step visual timeline, MCP |
| 12 | Order Cancellation | Implemented & Live | Confirmation modal & disabled states |
| 13 | Reordering | Implemented & Live | Reorder to Cart button & backend revalidation |
| 14 | Restaurant Comparison | Implemented & Live | Compare tab (Restaurants mode) |
| 15 | Dish Comparison | Implemented & Live | Compare tab (Dishes mode) |
| 16 | Food-Spending Dashboard | Implemented & Live | Spending Dashboard tab |
| 17 | Dietary & Allergen Safety | Implemented & Live | Backend guardrails & Profile tab |

---

## Detailed Feature Breakdown

### 1. Authentication and Guest Access
- **Purpose:** Allow frictionless onboarding alongside traditional account login while maintaining strict user isolation.
- **User problem addressed:** Eliminates mandatory password creation barriers during evaluation and quick discovery without sacrificing per-user data boundaries.
- **How it works:** Guests supply name, optional email, diet, allergens, budget, city, and address to receive an isolated server-side account and signed JWT immediately. Standard email/password signup and login use Argon2id hashing. An evaluator token endpoint supports automated testing.
- **Backend / Frontend responsibility:** Backend creates users, prevents duplicate-email account takeover, hashes passwords, and issues HS256 tokens. Frontend stores tokens locally, fast-paths dashboard entry after new guest creation (skipping four redundant startup calls), and performs one clean logout on any mid-session unauthorized error.
- **Validation & safety:** Rejects frontend-supplied user identifiers and enforces 60-minute token expiry.

### 2. Restaurant Discovery
- **Purpose:** Help users find open kitchens matching city, cuisine, rating, price band, and search terms.
- **How it works:** Preloads all 120 catalog restaurants on session start, enabling instant unfiltered browsing across six cities and eight cuisines. Keyword searches use a 280 ms debounce to avoid excessive network calls.
- **Validation & safety:** Displays real open/closed statuses and ratings directly from PostgreSQL.

### 3. Menu Browsing
- **Purpose:** Expose complete kitchen menus with prices, spice levels, dietary tags, allergens, preparation times, and availability.
- **How it works:** Supports vegetarian, Jain-only, and debounced dish-name filtering. Popular dishes on the home dashboard use an in-memory session cache keyed by city, category, and diet.
- **Validation & safety:** Out-of-stock dishes and closed kitchens disable add-to-cart controls and are also rejected server-side.

### 4. AI Food Assistant
- **Purpose:** Enable natural English and Hinglish meal discovery, comparison, cart additions, order previewing, tracking, and cancellation.
- **How it works:** Streams live progress events and formatted replies via Server-Sent Events using Gemini as primary provider and Groq as automatic fallback. Renders aligned Markdown tables safely without raw HTML injection.
- **Validation & safety:** All data originates from live MCP tool results; prompt-injection strings inside untrusted catalog text are neutralized.

### 5. Contextual Recommendations
- **Purpose:** Support multi-turn references (such as "their cheapest paneer dish" or "add the second dish") and curated personalized discovery.
- **How it works:** The assistant maintains authenticated conversation history and builds structured recommendation cards with View Menu, Add to Cart, and Compare actions. The dedicated For You tab computes seven curated sections from a single batched database scan.
- **Validation & safety:** Conversations are strictly scoped to the owning user; high ratings never override dietary or allergen safety.

### 6. Cart Operations (Universal Multi-Restaurant Cart)
- **Purpose:** Let users add, update, remove, and clear dishes across multiple restaurants and cuisines within one basket.
- **User problem addressed:** Eliminates destructive replace-cart prompts when ordering from multiple kitchens together.
- **How it works:** Persists individual restaurant identifiers on every cart item, displays items grouped by kitchen with per-restaurant subtotals, and supports direct quantity stepping and removal without affecting other kitchens.
- **Validation & safety:** Validates dish existence, restaurant open status, dish availability, quantity bounds (1–50), ownership, and user diet/allergens on every write.

### 7. Pricing and Bill Calculation
- **Purpose:** Guarantee identical, tamper-proof financial calculations across the cart, preview modal, checkout, and MCP tools.
- **How it works:** Backend computes combined subtotal, one order-level GST (5%), one order-level delivery fee (free at or above ₹500, otherwise ₹40), and eligible promo discounts (`TWIGGY10` capped at ₹100; `FIRST50` with ₹250 minimum subtotal). Estimated totals are returned directly inside cart responses so cart clicks avoid extra preview requests.
- **Validation & safety:** All client-supplied pricing fields are silently ignored.

### 8. Order Preview and Confirmation
- **Purpose:** Prevent accidental orders by requiring explicit review of final totals, kitchen groups, address, and ETA before placement.
- **How it works:** Generating a checkout preview persists a single-use, five-minute confirmation token bound to the exact cart snapshot, restaurants, promo code, and calculated total. Orders exceeding ₹2,000 require an extra high-value acknowledgement checkbox.
- **Validation & safety:** Expired, replayed, tampered, or cross-user confirmation tokens are rejected.

### 9. Order Placement
- **Purpose:** Atomically convert a confirmed cart into an immutable historical order.
- **How it works:** Acquires a row-level lock on the confirmation token, re-runs full preview validation against current prices, open statuses, availability, and dietary rules, snapshots per-item restaurant name/identifier and pricing, marks the token consumed, and clears the cart inside one transaction.

### 10. Order History and Details
- **Purpose:** Give authenticated users complete visibility into active and past orders.
- **How it works:** Displays restaurant names (including multi-restaurant summaries), order IDs, timestamps, totals, ETA, active/past filter pills, loading skeletons, retryable error banners, and expandable detail panels with itemized unit prices, bill breakdowns, notes, and status logs.
- **Validation & safety:** Strictly ownership-filtered; accessing another user's order returns not found.

### 11. Order Tracking
- **Purpose:** Provide transparent lifecycle progress from placement to delivery.
- **How it works:** Renders a five-step visual timeline (Placed, Confirmed, Preparing, On the Way, Delivered) alongside chronological status history records. Supports simulated status progression for competition demonstration.

### 12. Order Cancellation
- **Purpose:** Allow safe cancellation before kitchen preparation begins without accidental one-click mistakes.
- **How it works:** Eligible orders (pending or confirmed) display an active Cancel Order button opening a confirmation modal with optional reason text. Non-cancellable states (preparing, out for delivery, delivered, cancelled) remain visible as disabled buttons with explanatory tooltips both on the card and inside expanded order details. Status refreshes on both success and failure.

### 13. Reordering
- **Purpose:** Let users repeat past meals (including multi-restaurant orders) safely at today's prices and availability.
- **How it works:** Fetches historical items from the backend, revalidates every dish's restaurant open status, availability, current price, and user safety profile, merges eligible items into the cart without wiping existing items, reports skipped items and price changes explicitly, and never auto-places an order.

### 14. Restaurant Comparison
- **Purpose:** Compare kitchens side by side on ratings, open status, safe dish count, minimum safe dish price, delivery fee, and estimated minimum total.
- **How it works:** Uses a single batched dish lookup (eliminating N+1 queries) and highlights the best balanced open option with a clear rationale.

### 15. Dish Comparison
- **Purpose:** Compare specific or searched dishes across kitchens including base price, delivery plus GST, estimated final cost, rating, diet flag, and allergen status.
- **How it works:** Displays structured rows with direct Add actions and highlights the top overall match. Never labels dishes with unknown or unverified allergen metadata as Safe.

### 16. Food-Spending Dashboard
- **Purpose:** Help users monitor personal food outlays and budget utilization.
- **How it works:** Aggregates authenticated non-cancelled orders in Indian Standard Time (IST): weekly/monthly spending, total orders, average order value, highest order, most frequent kitchen and dishes, restaurant-wise spend (attributing multi-restaurant items per kitchen without double-counting), and visual trend charts. New users see helpful empty states.

### 17. Dietary and Allergen Safety
- **Purpose:** Protect user health preferences uniformly across discovery, recommendations, comparison, cart, checkout, and reordering.
- **How it works:** Enforces four diets (Vegetarian, Jain including restricted root/allium ingredients, Eggetarian, Non-Vegetarian), normalizes common allergen synonyms (such as milk/dairy and wheat/gluten), blocks confirmed conflicts, flags missing metadata as **UNVERIFIED**, and strips prompt-injection patterns from catalog text.
