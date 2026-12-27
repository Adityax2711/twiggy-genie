# 09 — Cart and Order Management

## Universal Multi-Restaurant Cart

As of commit `e7cc5a5`, Twiggy Genie supports a **Universal Multi-Restaurant Cart**. Users can add any safe, available dish from any open restaurant into the same basket — combining cuisines such as Chinese, North Indian, South Indian, Desserts, or Biryani, and mixing vegetarian and non-vegetarian dishes (when permitted by the user's dietary profile) — without destructive replace-cart prompts.

| Aspect | Behavior |
| --- | --- |
| Item ownership | Every cart item stores its own restaurant identifier alongside dish ID and quantity |
| Grouping display | Both the live cart rail / bottom sheet and the checkout review modal group items by restaurant with name, cuisine, open/closed badge, and per-restaurant subtotal |
| Quantity controls | Stepper updates (1–50; 0 removes item) revalidate availability, dish restaurant open status, and user diet/allergens |
| Single-item removal | Removes only the targeted dish without disturbing items from other kitchens |
| Clear cart | Removes all items cleanly and resets the cart restaurant reference in memory and PostgreSQL |
| Primary restaurant pointer | The legacy cart-level restaurant field remains populated with the first active restaurant for backward compatibility |

---

## Authoritative Server-Side Pricing Rules

All monetary calculations execute exclusively on the backend using canonical integer INR rules:

| Component | Exact Rule |
| --- | --- |
| Item line total | Current database unit price × quantity |
| Combined subtotal | Sum of all item line totals across every restaurant in the cart |
| Delivery fee | **Single order-level fee:** ₹0 when combined subtotal ≥ ₹500; otherwise ₹40 (prevents duplicate delivery charges on multi-restaurant orders) |
| GST | **Single order-level tax:** rounded 5% of combined subtotal |
| Promo `TWIGGY10` | 10% off subtotal, capped at ₹100 |
| Promo `FIRST50` | Flat ₹50 off when combined subtotal ≥ ₹250 |
| Final payable amount | Combined subtotal − discount + delivery fee + GST (never negative) |
| ETA estimation | Maximum dish preparation time + maximum Haversine delivery travel time across all unique kitchens in the order (bounded between 10 and 60 minutes travel time; 15-minute fallback if coordinates are absent) |

Live cart responses include backend-calculated estimated delivery fee, estimated GST, and estimated total so every add, quantity update, or removal updates the bill accurately in **one** request rather than firing a separate passive preview call.

---

## Two-Phase Order Preview & Explicit Confirmation

1. **Phase 1 — Preview & Token Issuance:** Clicking Review and Checkout (or invoking the MCP `preview_order` tool) revalidates every kitchen's open status, every dish's availability, dietary/allergen guardrails, and promo eligibility. It persists a cryptographically random confirmation token (`cnf_` prefix, 256 bits of entropy) valid for **5 minutes**, bound to the user, sorted item snapshot, per-item restaurant IDs, promo code, and exact total.
2. **Phase 2 — Atomic Placement:** Clicking Confirm Order (or invoking `place_order` after explicit user approval) acquires a PostgreSQL row-level lock on the confirmation record and verifies:
   - Token exists and belongs to the authenticated caller.
   - Token has not been used previously.
   - Token has not expired.
   - Re-computing preview yields the exact same items, restaurant IDs, promo, and total.
   - If final total exceeds **₹2,000**, explicit high-value approval is present.
3. **Commit:** Creates the immutable order and order-item snapshots (including per-item restaurant ID and name), appends the initial pending status history entry, marks the confirmation token consumed, and clears the cart atomically inside one database transaction.

---

## Order Lifecycle & Cancellation

```mermaid
stateDiagram-v2
    [*] --> pending: Explicit Confirm Order
    pending --> confirmed: Advance Status
    pending --> cancelled: Cancel Order (allowed)
    confirmed --> preparing: Advance Status
    confirmed --> cancelled: Cancel Order (allowed)
    preparing --> out_for_delivery: Advance Status
    out_for_delivery --> delivered: Advance Status
    delivered --> [*]
    cancelled --> [*]
```

- **Cancellation eligibility:** Strictly permitted only from `pending` or `confirmed`. Attempts against `preparing`, `out_for_delivery`, `delivered`, or already-`cancelled` orders return HTTP `409 Conflict`.
- **Frontend safeguards:** Eligible orders show an active **Cancel Order** button opening a confirmation modal (restaurant name, short order ID, total, optional reason input, Keep Order / Confirm Cancellation). Non-cancellable states stay visible as disabled buttons with clear tooltips both on the card and inside expanded order details. Status refreshes on both success and failure.

---

## Order History, Details & Safe Reordering

- **History view:** Lists newest orders first with `All Orders`, `Active`, and `Past` filter tabs, loading skeletons, retryable error banners, and restaurant names (showing joined names and kitchen count badges for multi-restaurant orders).
- **Expandable details:** Fetches fresh server records showing full order ID, restaurant(s), address, notes, per-restaurant itemized bill breakdown, GST, delivery fee, promo discount, and chronological status history.
- **Safe reorder:** Checks each historical item's kitchen open status, dish availability, **current database price** (reporting every price change explicitly), and current dietary/allergen profile. Eligible items merge into the cart without overwriting unrelated items (`replace_existing_cart` defaults to false). If zero items qualify, the existing cart is preserved. Reordering **never** places an order automatically.
