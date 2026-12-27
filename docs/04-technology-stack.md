# 04 — Technology Stack

Every component listed below reflects verified dependencies present in the current repository.

---

## Frontend Stack

| Technology | Version / Spec | Role |
| --- | --- | --- |
| React | 19.1.x | Component-based UI framework with lazy code splitting |
| TypeScript | 5.8.x | Static typing across API contracts, state, and components |
| Vite | 6.3.x | Development server, proxy routing, and production bundler |
| Lucide React | 0.511.x | Crisp, lightweight icon set |
| Custom CSS Design System | Warm cream palette | Responsive layouts, animations, tables, modals, and bottom sheet |

---

## Backend Stack

| Technology | Version / Spec | Role |
| --- | --- | --- |
| Python | 3.12 / 3.13 runtime | Core server runtime |
| FastAPI | 0.168.4 | Async-capable REST API framework with automatic OpenAPI docs |
| Starlette | 1.11.2 | ASGI foundation and sub-application mounting for MCP |
| Uvicorn | 0.58.0 | ASGI server for local development and testing |
| Pydantic | 2.14.4 | Request/response validation and strict schema enforcement |
| Pydantic Settings | 2.16.4 | Typed environment variable loading and URL normalization |
| SSE Starlette | 4.0.1 | Server-Sent Events streaming for live AI chat |
| SQLAlchemy | 2.1.10 | ORM, relationship loading, transactions, and row-level locking |
| Alembic | 1.20.1 | Versioned, non-destructive PostgreSQL schema migrations |
| Psycopg | 3.3.11 | PostgreSQL database driver |

---

## Database, MCP & AI Stack

| Technology | Version / Spec | Role |
| --- | --- | --- |
| PostgreSQL / Neon | PostgreSQL 16 compatible | Primary relational persistence for users, catalog, carts, orders, chat |
| Official Python MCP SDK (`mcp`) | 2.4.1 | Stateless Streamable HTTP MCP server and dynamic client discovery |
| Google GenAI SDK (`google-genai`) | 3.12.0 | Primary Gemini language model client |
| HTTPX / Requests | 0.29.0 / 2.34.2 | Resilient outbound HTTP calls for Groq fallback and MCP transport |
| Groq-Compatible Model | Configured (`openai/gpt-oss-20b`) | Automatic fallback LLM provider on primary failures |

---

## Security & Testing Stack

| Technology | Version / Spec | Role |
| --- | --- | --- |
| PyJWT | 2.15.1 | HS256 signed access token creation and verification |
| Argon2 (`argon2-cffi`) | 25.1.0 | Memory-hard password hashing for standard user accounts |
| Email Validator | 2.4.0 | Strict email format validation during registration and onboarding |
| Pytest | 9.2.0 | Isolated PostgreSQL-backed unit, integration, MCP, and agent test suite |
| AnyIO | 4.16.0 | Async test support for streaming and MCP client sessions |

---

## Hosting & Infrastructure

| Platform | Status | Role |
| --- | --- | --- |
| Vercel Services | Active Production | Unified routing of static Vite frontend and FastAPI/MCP serverless backend |
| Neon PostgreSQL | Active Production | Managed serverless PostgreSQL database |
| Render (blueprint file) | Optional / Inactive | Alternative free-tier Python + PostgreSQL deployment definition |
