# 14 — Performance and Optimization

## Root Cause Analysis

Before optimizing, every endpoint on the live Vercel + Neon production deployment (`https://twiggy-genie-k535.vercel.app`) was measured end to end. The audit revealed two compounding multipliers:

1. **Serverless database round-trip baseline:** A single trivial health check query took ~1.14–1.32 seconds warm over Vercel-to-Neon connections. Endpoints executing 5–16 sequential SQL queries (such as cascading `selectinload` chains, post-commit cart re-reads, N+1 loops, and 6× repeated catalog scans) suffered 2.5–5.5 second responses.
2. **Frontend request waterfalls:** Creating a guest profile triggered five follow-up startup API calls even though user and profile were already returned; every cart click triggered an extra passive order-preview call (+2.6 seconds); search boxes lacked debouncing; tab switches re-fetched the 120-restaurant catalog and dashboard menus.

---

## Optimizations Implemented (Commit `5d994f5`)

### Backend Optimizations
- **Embedded backend estimates in cart responses:** Calculated `estimated_delivery_fee`, `estimated_tax`, and `estimated_total` directly inside cart serialization using the exact canonical pricing rules, eliminating extra automatic order-preview calls.
- **Flattened cart queries:** Replaced five-level cascading `selectinload` loading with at most two flat SQL queries (`carts` + `cart_items` joined with `dishes` and `restaurants`).
- **Removed redundant post-commit reads:** Serialized cart mutations directly from already-loaded in-memory objects while keeping `cart.items` strictly synchronized, and removed redundant post-commit `refresh` calls on auth signup/guest onboarding and order confirmation creation.
- **Fixed restaurant comparison N+1:** Replaced per-restaurant dish queries with one batched dish query across all compared kitchens.
- **Consolidated recommendations:** Replaced six sequential discovery scans with one profile load, one order-history affinity load, and one candidate dish scan partitioned across all seven sections in memory.

### Frontend Optimizations
- **Instant guest onboarding path:** Reused the user and profile returned by guest creation with known empty cart/orders, skipping four blocking API calls while loading restaurants in the background.
- **Eliminated passive preview waterfall:** Removed the automatic order-preview effect after cart mutations; preview now runs strictly on promo application and Checkout Review.
- **Debounced search:** Added 280 ms debouncing on both restaurant search and menu dish search.
- **Catalog & menu reuse:** Passed preloaded restaurants into the Kitchens tab for instant unfiltered rendering and added an in-memory dashboard menu cache keyed by city, category, and diet.
- **Route-level code splitting:** Lazy-loaded six secondary tabs (Chat, Comparison, Orders, Profile, Recommendations, Spending Dashboard).
- **Clean session expiry:** Added a global `401` handler so expired tokens log out once instead of stacking failed requests and error toasts.

---

## Live Production Before vs. After Benchmarks

*(Measured directly against `https://twiggy-genie-k535.vercel.app`, comparing warm runs on `e7cc5a5` vs. `5d994f5`.)*

| Endpoint / Metric | Before (`e7cc5a5`) | After (`5d994f5`) | Improvement |
| --- | ---: | ---: | --- |
| Guest profile creation (`POST /api/auth/guest-profile`) | 2,697 ms | **1,888 ms** | **−30%** *(plus 4 startup calls skipped)* |
| Empty cart (`GET /api/cart`, warm) | 2,442 ms | **1,380 ms** | **−43%** |
| Add to cart — 1st item (`POST /api/cart/items`) | 4,681 ms | **2,773 ms** | **−41% API** *(felt ~7.3 s → ~2.8 s, **−62%**)* |
| Add to cart — 2nd kitchen (`POST /api/cart/items`) | 5,350 ms | **2,765 ms** | **−48% API** *(felt ~8.0 s → ~2.8 s, **−65%**)* |
| Update quantity (`PUT /api/cart/items/{id}`) | 4,917 ms | **2,426 ms** | **−51% API** *(felt ~7.6 s → ~2.4 s, **−68%**)* |
| Remove cart item (`DELETE /api/cart/items/{id}`) | 4,913 ms | **3,106 ms** | **−37% API** *(felt ~7.6 s → ~3.1 s, **−59%**)* |
| Clear cart (`DELETE /api/cart`) | 4,009 ms | **3,111 ms** | **−22%** |
| Recommendations (`GET /api/recommendations`, warm) | 4,610 ms | **2,187 ms** | **−53%** |
| Restaurant comparison (`GET /api/compare/restaurants`, warm) | 2,484 ms | **2,163 ms** | **−13%** |
| Spending dashboard (`GET /api/analytics/spending`, warm) | 1,582 ms | **1,536 ms** | **−3%** |
| Current user (`GET /api/auth/me`, warm) | 1,300 ms | **1,221 ms** | **−6%** |
| Initial JS bundle (Vite production build) | 383.74 kB (108.09 kB gz) | **324.17 kB (95.23 kB gz)** | **−60 kB** + 6 lazy chunks |

*Measurement transparency:* During the post-deploy benchmark script, the local Windows network briefly experienced transient DNS/SSL interruptions affecting a few isolated probes (`GET /api/profile` run 2 timeout, `GET /api/discover/dishes`, and `GET /api/compare/dishes`). Unchanged `discover_dishes` had previously measured 1,772 ms warm; those transient client-network spikes are not attributed to server regressions.

---

## Remaining Latency Floor

Every endpoint shares a ~1.2–1.3 second baseline floor (`GET /health` measured 1,318 ms warm). That floor reflects the **Vercel `iad1` to Neon PostgreSQL** serverless network/connection round-trip time. Ensuring the Neon connection uses its pooled endpoint (`-pooler`) in the matching AWS region (`us-east-1` / `iad1`) is the primary infrastructure lever to reduce latency further without code changes.
