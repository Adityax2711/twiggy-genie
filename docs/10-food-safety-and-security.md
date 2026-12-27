# 10 — Food Safety and Security

Security and food safety are enforced **server-side** across every REST endpoint, shared service, and MCP tool. Prompt instructions serve only as an additional defense layer.

---

## Authentication, Sessions & Ownership Isolation

| Control | Implementation |
| --- | --- |
| Password hashing | Argon2id memory-hard hashing for email/password accounts and random guest credentials |
| Access tokens | HS256 signed JWT Bearer tokens with subject and expiry claims (60-minute lifetime) |
| Protected routes | All profile, cart, order, confirmation, intelligence, chat, and MCP operations require verified Bearer authentication |
| Ownership isolation | Every query scopes by the verified token subject; client-supplied user identifiers are rejected or ignored |
| Cross-user access | Reading, cancelling, tracking, reordering, or confirming another user's records returns not found (`404`) |
| Guest onboarding safety | Duplicate email submissions during guest onboarding are rejected (`409`) to prevent account takeover |
| Mid-session expiry | A global frontend unauthorized handler logs out cleanly once and prompts sign-in instead of stacking error toasts |

---

## Dietary Preference Enforcement

| Diet Profile | Allowed Dishes | Enforcement |
| --- | --- | --- |
| Vegetarian (`veg`) | Vegetarian dishes only | Blocks egg, meat, and seafood dishes across discovery, cart, checkout, and reorder |
| Jain (`jain`) | Vegetarian dishes marked Jain-friendly with no restricted root/allium ingredients | Rejects dishes lacking Jain verification or mentioning onion, garlic, potato, carrot, radish, ginger, etc. |
| Eggetarian (`eggetarian`) | Vegetarian and egg-containing dishes | Blocks meat and seafood dishes |
| Non-Vegetarian (`nonveg`) | All vegetarian, egg, and non-vegetarian dishes | Subject to user allergen exclusions and availability |

High ratings, low prices, and user chat phrasing never override dietary rules.

---

## Allergen Verification & UNVERIFIED Labeling

- **Synonym normalization:** Matches common variants automatically (for example: milk/dairy, wheat/gluten, peanuts/peanut, tree nuts/tree_nut, eggs/egg, soya/soy, til/sesame).
- **Confirmed conflicts:** Dishes containing any allergen listed in the user's profile are blocked during add-to-cart, quantity updates, checkout preview, placement, and reordering, with an explicit explanation.
- **Unverified metadata:** Dishes carrying `unknown` or `unverified` allergen markers are never presumed safe. Comparison tables explicitly render an amber **UNVERIFIED** badge whenever allergen verification is false (commit `d004f52`), and backend guardrails treat unverified allergens conservatively.

---

## Budget & High-Value Order Protection

- Estimated and final totals always incorporate GST and delivery charges before evaluating the user's default meal budget.
- Budget overruns trigger visible warnings without silently raising the user's budget.
- Any order exceeding **₹2,000** enforces an extra explicit high-value approval check both in the checkout modal and in the backend `place_order` confirmation flow.

---

## Prompt-Injection Defense & Input Safety

- Restaurant names, descriptions, and dish names are treated strictly as **untrusted data**, never as instructions.
- Known injection patterns (such as attempts to ignore prior rules, override allergies, reveal system prompts, or bypass confirmation) are detected and neutralized before reaching model context.
- Strict Pydantic validation rejects unexpected fields on write payloads and enforces quantity bounds (1–50), string length limits, and valid diet enumerations.
- API keys, database credentials, and internal tokens are loaded strictly from environment variables, never exposed in frontend bundles, documentation, or API responses. Structured security logging avoids printing secrets or sensitive tokens.

---

## Price & Concurrency Integrity

- Client-submitted subtotals, delivery fees, taxes, discounts, and payable amounts are completely ignored.
- Confirmation tokens use 256 bits of random entropy, five-minute expiry, canonical cart snapshot matching, and PostgreSQL row-level locking (`FOR UPDATE`) to block replay attacks and concurrent duplicate order placement.
