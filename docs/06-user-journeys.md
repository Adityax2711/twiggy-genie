# 06 — User Journeys

## End-to-End Platform Journey

```mermaid
flowchart TD
    A["Open Twiggy Genie"] --> B["Create Guest Profile or Sign In"]
    B --> C["Choose Discovery Path"]
    C --> D["Browse Categories & Kitchens"]
    C --> E["Chat with Genie AI"]
    C --> F["Explore For You / Compare"]
    D --> G["Add Dishes (Multi-Restaurant Allowed)"]
    E --> G
    F --> G
    G --> H["Review Grouped Cart & Backend Estimates"]
    H --> I["Request Order Preview (Token Issued)"]
    I --> J{"Explicit User Confirmation?"}
    J -->|Cancel| H
    J -->|Confirm (+ >₹2,000 ack if needed)| K["Atomic Order Placement"]
    K --> L["Track 5-Step Status Timeline"]
    L --> M{"Pending or Confirmed?"}
    M -->|Yes| N["Optional Cancel with Confirmation Modal"]
    M -->|No| O["Completed / Delivered"]
    L --> P["View History, Details & Spending Dashboard"]
    O --> Q["Reorder to Cart (Revalidated at Current Prices)"]
    Q --> H
```

---

## Primary User Journeys

### Journey 1 — First-Time Guest Onboarding to Dashboard
1. User opens the application and fills out the quick profile form (full name, optional email, diet, allergies, meal budget, city, and address).
2. Backend creates an isolated user and profile and returns a signed JWT alongside the created objects.
3. Frontend transitions immediately into the Discover dashboard without redundant profile re-fetches while loading the 120-kitchen catalog in the background.

### Journey 2 — Natural-Language AI Meal Discovery
1. User opens the Genie AI tab or floating drawer and asks a natural question in English or Hinglish (for example: requesting vegetarian food under a specific budget or the cheapest paneer option).
2. Assistant parses intent, loads profile restrictions, calls MCP search and menu tools, filters unsafe or unavailable dishes, ranks safe matches, and streams aligned comparison tables plus interactive cards.
3. User clicks Add to Cart directly from a recommendation card or follows up with contextual references such as asking for a specific restaurant's cheapest option.

### Journey 3 — Multi-Restaurant Ordering & Explicit Checkout
1. User adds dishes from a Chinese kitchen and then adds dishes from a North Indian kitchen without any replace-cart interruption.
2. Live cart displays two grouped kitchen sections with per-kitchen subtotals alongside one combined subtotal, 5% GST, and a single delivery fee (free at or above ₹500).
3. User clicks Review and Checkout; backend issues a five-minute single-use confirmation token and displays the grouped summary.
4. User checks the high-value approval box if total exceeds ₹2,000 and clicks Confirm Order.
5. Backend validates the token atomically, snapshots restaurant details per item, places the order, and clears the cart.

### Journey 4 — Order Tracking, Details & Cancellation
1. User opens Orders and filters between All, Active, and Past orders.
2. Clicking View Details fetches fresh server records showing full order ID, itemized unit prices, GST, delivery fee, discounts, notes, and chronological status history.
3. For pending or confirmed orders, user clicks Cancel Order, optionally enters a reason in the confirmation modal, and confirms. Non-cancellable states clearly show disabled buttons with explanatory tooltips.

### Journey 5 — Safe Reordering
1. User clicks Reorder to Cart on a previous single- or multi-restaurant order.
2. Backend rechecks open status per dish's kitchen, dish availability, current prices, and current dietary/allergen profile.
3. Eligible items merge into the cart at current prices; skipped items and price updates are reported clearly. No order is ever placed automatically.

### Journey 6 — Comparison & Spending Review
1. User compares dishes or restaurants side by side on final estimated total, rating, and verified allergen status (unknown allergens display **UNVERIFIED**).
2. User visits Spending Dashboard to monitor weekly/monthly IST totals, averages, top kitchens, top dishes, and budget utilization.
