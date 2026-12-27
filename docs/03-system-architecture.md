# 03 — System Architecture

## Architectural Philosophy

Twiggy Genie runs a unified FastAPI and PostgreSQL backend serving both the REST Commerce API and the remote Streamable HTTP MCP server from one codebase and shared service layer. Business logic, dietary rules, pricing formulas, and ownership checks exist in exactly one place, preventing drift between the web interface, the built-in AI assistant, and external MCP clients.

---

## High-Level Architecture Diagram

```mermaid
flowchart TB
    subgraph Client["Presentation Layer"]
        WEB["React 19 + TypeScript + Vite 6 Dashboard"]
        EXT["External MCP Clients"]
    end

    subgraph Edge["Vercel Services Routing"]
        FE["Static Frontend Service"]
        BE["FastAPI Serverless Service"]
    end

    subgraph Backend["Application Layer (FastAPI)"]
        ROUTES["REST API Routers (/api/*, /health)"]
        AUTH["JWT Auth Dependency & Verifier"]
        MCP["MCP Server (/mcp · Streamable HTTP)"]
        AGENT["AI Agent Orchestrator (SSE)"]
        SVC["Shared Domain Services"]
    end

    subgraph AI["AI Provider Layer"]
        GEM["Google Gemini (Primary)"]
        GRQ["Groq-Compatible Provider (Fallback)"]
    end

    subgraph Data["Persistence Layer"]
        DB[("PostgreSQL / Neon Database")]
    end

    WEB --> FE
    WEB -->|REST JSON & SSE| BE
    EXT -->|Bearer JWT + Streamable HTTP| MCP
    BE --> ROUTES
    BE --> MCP
    ROUTES --> AUTH
    MCP --> AUTH
    ROUTES --> AGENT
    ROUTES --> SVC
    MCP --> SVC
    AGENT -->|Primary| GEM
    AGENT -->|Fallback| GRQ
    AGENT -->|Dynamic Tool Calls| MCP
    SVC --> DB
```

---

## Layer-by-Layer Responsibilities

### A. Frontend Layer (React and TypeScript)
- **User Interface:** Responsive warm cream design system optimized for desktop (persistent right cart rail), tablet (adaptive grids and collapsible cart), and mobile (bottom navigation and cart bottom sheet).
- **Code Splitting:** Primary views (Authentication, Discover Dashboard, Kitchens) load immediately, while secondary tabs (Chat, Comparison, Orders, Profile, Recommendations, Spending Dashboard) load lazily on demand to reduce initial bundle weight.
- **State Management:** Centralized application state tracks the authenticated session, user profile, selected city, preloaded restaurant catalog, cart, order list, loading states, error states, and global notifications.
- **API Communication:** A typed client module attaches Bearer JWT tokens automatically, parses structured backend errors, streams Server-Sent Events for chat, and triggers a clean single logout on any mid-session unauthorized response.
- **AI Chat Experience:** Available both as a dedicated full-page workspace and as a persistent floating drawer across tabs, rendering safe aligned Markdown tables alongside interactive recommendation cards.

### B. Backend Layer (FastAPI)
- **Routing:** Organized modular routers cover health, authentication, user profile, evaluator tokens, restaurants and menus, cart operations, orders and confirmations, intelligence (recommendations, discovery, comparison, spending), and conversational chat.
- **Business Logic:** Shared service modules isolate authentication, profile management, restaurant search, cart manipulation, order calculations, atomic confirmation locking, safety guardrails, discovery scoring, recommendations, comparisons, and IST spending analytics.
- **Data Validation:** Strict Pydantic models validate every request and response while ignoring client-supplied pricing fields and rejecting client-supplied user identifiers.

### C. Database Layer (PostgreSQL / Neon)
- Managed with SQLAlchemy 2 and versioned Alembic migrations (`0001` through `0007`).
- Enforces relational integrity via foreign keys, unique constraints, positive-quantity check constraints, and indexes on user, restaurant, status, and expiration fields.
- On Vercel serverless cold starts, an idempotent startup guard ensures additive columns exist safely without destructive changes.

### D. AI Layer (Gemini Primary + Groq Fallback)
- Extracts structured intent from English and Hinglish prompts (diet, budget, spice, cuisine, city, meal type, references to earlier turns).
- Loads verified user preferences and recent order context before calling MCP tools dynamically.
- Compacts large multi-menu payloads by roughly 70% while keeping safety and ranking metadata intact.
- Automatically switches from Google Gemini to the Groq-compatible provider when transient availability, quota, or timeout failures occur.

### E. MCP Layer (Official Python MCP SDK)
- Uses the official Python MCP SDK mounted inside FastAPI at `/mcp` using stateless Streamable HTTP with JSON response mode for serverless compatibility.
- Uses a dedicated JWT token verifier sharing the exact authentication and active-user lookup logic as REST endpoints.
- Exposes exactly eight authenticated, user-scoped tools with zero parameter slots for user identifiers.

### F. Infrastructure Layer
- **Active Production:** Vercel Services hosts both the Vite static frontend and the FastAPI serverless API behind one domain (`https://twiggy-genie-k535.vercel.app`), backed by managed Neon PostgreSQL.
- **Alternative Blueprint:** A Render blueprint exists in the repository for optional container/web-service hosting with managed PostgreSQL and Groq configuration, though it is not the active production host.

---

## Single Source of Truth Principle

| Concern | Authoritative Layer |
| --- | --- |
| Identity and ownership | Backend JWT verifier and service queries |
| Restaurant and dish metadata | PostgreSQL catalog (read-only original dataset) |
| Diet, allergen, and Jain safety | Backend guardrail service |
| Pricing, GST, delivery fee, promos | Backend cart and order services |
| Order confirmation validity | PostgreSQL confirmation records under row-level locks |
| Conversation history | PostgreSQL conversation and message tables |
| Final payable amount | Backend order preview and atomic confirmation |
