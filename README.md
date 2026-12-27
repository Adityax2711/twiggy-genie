# Twiggy Genie

**AI-powered, safety-first food discovery, multi-restaurant ordering, and spending-analytics platform.**

Twiggy Genie pairs a modern React and TypeScript food-commerce interface with a FastAPI and PostgreSQL backend, an official Model Context Protocol (MCP) server over stateless Streamable HTTP, and a multi-turn conversational assistant powered by Google Gemini with Groq fallback. Every price, safety check, dietary filter, allergen warning, and order confirmation is enforced on the server.

- **Live Application:** https://twiggy-genie-k535.vercel.app
- **GitHub Repository:** https://github.com/Adityax2711/twiggy-genie
- **Health Endpoint:** https://twiggy-genie-k535.vercel.app/health
- **Remote MCP Endpoint:** https://twiggy-genie-k535.vercel.app/mcp

---

## Project Overview

Twiggy Genie transforms food ordering from static menu scrolling into a guided, trustworthy, AI-assisted commerce experience. Users set up a personal dining profile with dietary rules, allergens, budget, city, and address. They can browse 120 real partner kitchens and 3,000 dishes across six Indian cities directly or ask the Genie AI assistant in natural English or Hinglish to discover dishes, compare options, explain safety trade-offs, manage a multi-restaurant cart, preview server-verified bills, explicitly confirm orders, track deliveries, cancel eligible orders, reorder past meals, and analyze food spending.

---

## Problem Statement

Conventional food-ordering workflows suffer from four recurring gaps:

1. **Fragmented discovery:** Users must manually search dozens of restaurants and mentally cross-check price, rating, spice preference, and delivery fees.
2. **Weak dietary and allergen trust:** Labels are often inconsistent, and naive AI assistants can hallucinate menu items, prices, or allergen safety.
3. **Rigid single-restaurant carts:** Households or groups wanting items from multiple cuisines in one order are forced into separate checkouts or destructive cart replacements.
4. **Unsafe automated ordering:** Without server-bound confirmation protocols, conversational agents risk placing unintended orders or trusting stale client-side pricing.

---

## Proposed Solution

Twiggy Genie solves these problems through a single unified platform where conversational intelligence is strictly separated from transactional authority:

- The **AI assistant** understands user intent, remembers conversation context, ranks real dishes transparently, and invokes live MCP tools rather than inventing data.
- The **MCP server** exposes exactly eight authenticated, user-scoped tools over Streamable HTTP so both the built-in assistant and external MCP clients share the same commerce contracts.
- The **backend service layer** remains the sole authority for dietary rules, allergen verification, pricing, single combined delivery fees, GST, confirmation tokens, ownership checks, and order state transitions.

---

## Key Capabilities

| Capability | Summary | Status |
| --- | --- | --- |
| Guest onboarding & JWT auth | Passwordless profile creation and standard Argon2id email/password sign-in | Implemented & Live |
| Restaurant & menu discovery | 120 kitchens, 3,000 dishes, 6 cities, 8 cuisines, debounced search, instant preloaded view | Implemented & Live |
| Contextual AI Genie assistant | SSE streaming chat, multi-turn context, aligned tables, interactive recommendation cards | Implemented & Live |
| Universal multi-restaurant cart | Mix dishes from multiple restaurants and cuisines in one cart, grouped by kitchen | Implemented & Live |
| Server-side pricing & promos | Combined subtotal, 5% GST, single delivery fee (free at or above ₹500, else ₹40), promo validation | Implemented & Live |
| Two-phase order confirmation | Time-limited, single-use confirmation token plus mandatory approval above ₹2,000 | Implemented & Live |
| Order history, details & tracking | Active/past filters, restaurant names, itemized bill breakdowns, five-step timeline, status log | Implemented & Live |
| Order cancellation | Confirmation modal with optional reason; disabled explanations for non-cancellable states | Implemented & Live |
| Safe reordering | Revalidates open status, availability, current menu prices, and current safety profile | Implemented & Live |
| Restaurant & dish comparison | Side-by-side comparison tables with best-match rationale and unverified allergen badges | Implemented & Live |
| Personalized recommendations | Single-scan recommendations across seven curated sections based on profile and history | Implemented & Live |
| Food-spending dashboard | Weekly/monthly IST totals, averages, top kitchens/dishes, budget utilization charts | Implemented & Live |
| Food safety & security | Four diets, allergen synonym checks, unverified warnings, prompt-injection defense | Implemented & Live |

---

## System Architecture Overview

```mermaid
flowchart LR
    U["User Browser (React + TypeScript)"] -->|REST JSON & SSE| API["FastAPI Backend"]
    EXT["External MCP Clients"] -->|Streamable HTTP + Bearer JWT| MCP["MCP Server (/mcp)"]
    API --> SVC["Shared Service Layer"]
    API -->|Internal ASGI / HTTP| MCP
    MCP --> SVC
    API --> AI["AI Agent Orchestrator"]
    AI -->|Primary| GEM["Google Gemini"]
    AI -->|Fallback| GRQ["Groq-Compatible LLM"]
    AI -->|Tool Calls| MCP
    SVC --> DB[("PostgreSQL (Neon)")]
```

For full layer-by-layer details, see [docs/03-system-architecture.md](docs/03-system-architecture.md).

---

## Technology Stack

- **Frontend:** React 19, TypeScript 5.8, Vite 6, Lucide React, responsive custom CSS design system.
- **Backend:** Python, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic migrations.
- **Database:** PostgreSQL 16 (Neon managed PostgreSQL in production).
- **MCP Integration:** Official Python MCP SDK (stateless Streamable HTTP transport).
- **AI Layer:** Google Gemini (primary) with Groq fallback and deterministic intent/safety enrichment.
- **Security:** PyJWT Bearer tokens, Argon2id password hashing, server-side ownership enforcement.
- **Hosting:** Vercel Services (unified frontend and FastAPI deployment) with an optional Render blueprint.

See [docs/04-technology-stack.md](docs/04-technology-stack.md) for the complete versioned inventory.

---

## Eight MCP Tools

| # | Tool Name | Purpose |
| --- | --- | --- |
| 1 | search_restaurants | Search kitchens by city, cuisine, keyword, and open status |
| 2 | get_menu | Fetch dishes with pricing, dietary tags, allergens, and availability |
| 3 | add_to_cart | Validate and add dishes across one or multiple restaurants |
| 4 | view_cart | Return cart grouped by restaurant with server-calculated totals |
| 5 | preview_order | Generate authoritative totals, ETA, and a single-use confirmation token |
| 6 | place_order | Atomically validate confirmation token and place the order |
| 7 | track_order | Return current order status, history, and ETA for the owner |
| 8 | cancel_order | Cancel an eligible pending or confirmed order with audit note |

See [docs/07-mcp-integration.md](docs/07-mcp-integration.md) for full contracts and security rules.

---

## AI Assistant Overview

Twiggy Genie operates as a tool-calling conversational orchestrator rather than a free-form chatbot. On every message it extracts user intent (diet, budget, spice, cuisine, location, references to prior turns), loads verified user profile rules, discovers live restaurants and menus through MCP, filters unsafe items, ranks remaining dishes transparently, streams progress and results over Server-Sent Events, and renders structured Markdown tables alongside actionable recommendation cards. When the primary Gemini provider encounters transient outages or quota errors, requests fall back seamlessly to Groq.

See [docs/08-ai-assistant.md](docs/08-ai-assistant.md) for full details.

---

## Cart and Order Management

Twiggy Genie supports a **Universal Multi-Restaurant Cart**: users can add dishes from multiple restaurants and cuisines into a single basket without replacing earlier selections. The cart and checkout modal group dishes clearly by restaurant with per-restaurant subtotals while applying one order-level delivery fee (free at or above ₹500, otherwise ₹40) and one combined 5% GST. Checkout always requires an explicit two-phase preview-and-confirm step backed by a server-issued, single-use confirmation token. Orders exceeding ₹2,000 require an extra explicit high-value acknowledgement.

See [docs/09-cart-and-order-management.md](docs/09-cart-and-order-management.md).

---

## Security and Food Safety

- **Authentication & Isolation:** Every protected REST endpoint and MCP tool derives identity exclusively from a verified JWT Bearer token; frontend-supplied user identifiers are ignored or rejected.
- **Server-Side Pricing Integrity:** Client-supplied prices, discounts, taxes, or totals are never trusted.
- **Dietary & Allergen Enforcement:** Backend validation enforces Vegetarian, Jain, Eggetarian, and Non-Vegetarian rules plus allergen synonym matching. Missing or unknown allergen metadata is explicitly flagged as **UNVERIFIED** rather than safe.
- **Prompt-Injection Defense:** Restaurant descriptions and menu text are treated strictly as untrusted data and sanitized before entering model prompts.
- **Safe Session Handling:** Expired mid-session tokens trigger a clean single logout instead of repeated error notifications.

See [docs/10-food-safety-and-security.md](docs/10-food-safety-and-security.md).

---

## Testing and Performance Summary

- **Automated Backend Suite:** 92 tests across 18 test files covering authentication, guest onboarding, profiles, restaurants, single- and multi-restaurant carts, server-side pricing, strict confirmation tokens, order history, reordering, cancellation, cross-user isolation, dietary/allergen guardrails, prompt-injection defense, MCP contracts (exact 8 tools), AI agent streaming/fallback, Module 8 intelligence, and Stage 2 assistant workflows.
- **Latest Verification Status:** On commit `5d994f5`, frontend TypeScript checking and Vite production build succeeded with zero errors (initial bundle reduced from 383.74 kB to 324.17 kB with six lazy-loaded route chunks). In the full 92-test backend run, 91 passed and 1 caught an in-memory cart synchronization defect after clearing and re-adding items in the same reorder session; after fixing that defect, the targeted 9-test order and reorder suite passed cleanly.
- **Measured Live Optimizations:** Warm cart operations improved by 37%–51% on the API (and 59%–68% perceived by eliminating redundant automatic preview calls), guest profile creation dropped from 2,697 ms to 1,888 ms (plus eliminated four follow-up startup calls), and recommendations improved by 53% (4,610 ms to 2,187 ms).

See [docs/13-testing-and-quality-assurance.md](docs/13-testing-and-quality-assurance.md) and [docs/14-performance-and-optimization.md](docs/14-performance-and-optimization.md).

---

## Deployment Information

Production runs on **Vercel Services** using a unified deployment serving both the Vite React frontend and the FastAPI backend (including `/mcp`), connected to managed **Neon PostgreSQL**. An alternative Render blueprint is included in the repository as an optional configuration but is not the active production host.

See [docs/15-deployment-and-infrastructure.md](docs/15-deployment-and-infrastructure.md).

---

## Known Limitations & Future Scope

- The seeded dataset contains 8 Indian cuisines (no Italian cuisine) and does not provide nutrition or protein-gram columns.
- Payments, kitchen preparation transitions, and delivery logistics are simulated.
- Access tokens expire after 60 minutes without silent refresh tokens.
- Serverless Vercel-to-Neon cross-region calls maintain a ~1.2–1.3 second baseline round-trip floor.

See [docs/16-limitations-and-future-scope.md](docs/16-limitations-and-future-scope.md).

---

## Documentation Navigation

| Document | Focus |
| --- | --- |
| [01 — Project Overview](docs/01-project-overview.md) | Vision, scope, core pillars, and competition summary |
| [02 — Problem Statement](docs/02-problem-statement.md) | User pain points and design rationale |
| [03 — System Architecture](docs/03-system-architecture.md) | Full layered architecture and Mermaid diagrams |
| [04 — Technology Stack](docs/04-technology-stack.md) | Exact frameworks, libraries, and versions |
| [05 — Feature Documentation](docs/05-feature-documentation.md) | Detailed breakdown of all 17 capabilities |
| [06 — User Journeys](docs/06-user-journeys.md) | End-to-end flows and Mermaid journey map |
| [07 — MCP Integration](docs/07-mcp-integration.md) | All 8 MCP tools, auth, and Streamable HTTP |
| [08 — AI Assistant](docs/08-ai-assistant.md) | Gemini/Groq orchestration, intent, memory, and ranking |
| [09 — Cart & Order Management](docs/09-cart-and-order-management.md) | Multi-restaurant cart, pricing, preview, cancel, reorder |
| [10 — Food Safety & Security](docs/10-food-safety-and-security.md) | Guardrails, privacy, prompt-injection defense, auth |
| [11 — Database Design](docs/11-database-design.md) | Schema entities, ER diagram, and migration history |
| [12 — API Documentation](docs/12-api-documentation.md) | Complete REST endpoint reference tables |
| [13 — Testing & Quality Assurance](docs/13-testing-and-quality-assurance.md) | Test suites, verification evidence, and evaluations |
| [14 — Performance & Optimization](docs/14-performance-and-optimization.md) | Stage D live benchmarks and engineering strategy |
| [15 — Deployment & Infrastructure](docs/15-deployment-and-infrastructure.md) | Vercel Services, Neon, Render blueprint, env roles |
| [16 — Limitations & Future Scope](docs/16-limitations-and-future-scope.md) | Current boundaries and prioritized roadmap |

Additional root files: [CONTRIBUTING.md](CONTRIBUTING.md) · [CHANGELOG.md](CHANGELOG.md) · [LICENSE](LICENSE) · [ARCHITECTURE.md](ARCHITECTURE.md)

---

## Project Credits and License

Built by **Aditya Raj** for the Twiggy Genie AI food-ordering challenge using the official `twiggy_genie_v1` dataset. Released under the [MIT License](LICENSE).
