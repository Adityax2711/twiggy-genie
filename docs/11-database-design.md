# 11 — Database Design

Twiggy Genie uses **PostgreSQL** (Neon managed PostgreSQL in production) modeled through SQLAlchemy 2 and versioned via **Alembic** migrations.

---

## Entity-Relationship Overview

```mermaid
erDiagram
    USERS ||--|| USER_PROFILES : "has"
    USERS ||--o| CARTS : "owns"
    USERS ||--o{ ORDERS : "places"
    USERS ||--o{ ORDER_CONFIRMATIONS : "generates"
    USERS ||--o{ CONVERSATIONS : "owns"

    RESTAURANTS ||--o{ DISHES : "offers"
    RESTAURANTS ||--o{ CART_ITEMS : "referenced by"
    RESTAURANTS ||--o{ ORDER_ITEMS : "snapshotted by"

    CARTS ||--o{ CART_ITEMS : "contains"
    DISHES ||--o{ CART_ITEMS : "added to"

    ORDERS ||--o{ ORDER_ITEMS : "contains"
    ORDERS ||--o{ ORDER_STATUS_HISTORY : "tracks"
    ORDER_CONFIRMATIONS ||--o| ORDERS : "consumes into"

    CONVERSATIONS ||--o{ CONVERSATION_MESSAGES : "stores"
```

---

## Core Tables and Responsibilities

| Table | Purpose | Key Relationships & Constraints |
| --- | --- | --- |
| `users` | Account identity and active flag | Unique normalized email; Argon2id password hash; UUID primary key |
| `user_profiles` | Dining preferences and delivery defaults | One-to-one with `users`; stores diet, allergens, preferred cuisines, spice preference, budget, city, address, optional coordinates |
| `restaurants` | Seeded kitchen catalog (120 rows) | String ID (`R001`–`R120`), name, city, cuisine, description, coordinates, rating, open hours, open flag, price band |
| `dishes` | Seeded menu catalog (3,000 rows) | Foreign key to `restaurants`; name, category, veg type, Jain flag, spice level, allergens list, price, prep minutes, rating, availability |
| `carts` | One active basket per user | Unique foreign key to `users`; nullable primary `restaurant_id` retained for compatibility |
| `cart_items` | Individual items in a user's cart | Unique `(cart_id, dish_id)`, positive quantity check, nullable `restaurant_id` FK supporting multi-restaurant carts |
| `orders` | Immutable placed orders | Foreign key to `users` and primary `restaurant_id`; status enum, subtotal, delivery fee, tax, discount, total, ETA, address/city, promo, notes, timestamps |
| `order_items` | Immutable line-item snapshots | Foreign key to `orders` and `dishes`; snapshotted `restaurant_id`, `restaurant_name`, `dish_name`, `unit_price`, `quantity`, `line_total` |
| `order_status_history` | Append-only lifecycle audit log | Foreign key to `orders`; `from_status`, `to_status`, note, timestamp |
| `order_confirmations` | Single-use checkout confirmation tokens | String primary key (`cnf_...`), `user_id`, `restaurant_id`, JSONB canonical `cart_snapshot`, `calculated_total`, expiry, used flag, linked `order_id` |
| `conversations` | Persistent AI chat threads | Foreign key to `users`; title and timestamps |
| `conversation_messages` | Turn-by-turn messages & tool traces | Foreign key to `conversations`; role, content, stored tool-call payloads for recommendation-card restoration |

---

## Migration History (Alembic)

| Revision | Purpose |
| --- | --- |
| `0001_initial_users_and_profiles` | Creates `users` and `user_profiles` with diet enum |
| `0002_commerce_tables` | Creates `restaurants`, `dishes`, `carts`, `cart_items`, `orders`, `order_items`, `order_status_history` |
| `0003_order_confirmations` | Adds `order_confirmations` table for atomic two-phase checkout |
| `0004_conversations` | Adds `conversations` and `conversation_messages` for multi-turn memory |
| `0005_phone_otp_auth` | Historical schema revision retained for migration chain continuity (OTP/MSG91 auth subsequently removed) |
| `0006_user_food_preferences` | Adds `preferred_cuisines` (JSONB) and nullable `spice_preference` to `user_profiles` |
| `0007_multi_restaurant_cart` | Adds nullable `restaurant_id` to `cart_items` and nullable `restaurant_id`/`restaurant_name` to `order_items` with indexes, foreign keys, and non-destructive backfill |

---

## Data Integrity & Serverless Compatibility

- **Non-destructive evolution:** All recent migrations are additive only; existing rows are preserved and backfilled safely.
- **Idempotent serverless guard:** On Vercel cold starts, a locked bootstrap routine ensures missing additive columns from migrations `0006` and `0007` exist and backfills null restaurant snapshots automatically.
- **Original dataset untouched:** The 120 restaurants and 3,000 dishes are loaded by an idempotent seed process and never altered at runtime.
- **Performance indexing:** Foreign keys, user ownership columns, order statuses, and confirmation expiry/used flags are indexed to keep lookups fast under load.
