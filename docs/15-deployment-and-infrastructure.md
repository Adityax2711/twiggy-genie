# 15 — Deployment and Infrastructure

## Active Production Topology

Twiggy Genie runs live on **Vercel Services** backed by managed **Neon PostgreSQL**, unified under one production origin:

- **Production Origin:** https://twiggy-genie-k535.vercel.app
- **Health Check:** https://twiggy-genie-k535.vercel.app/health
- **Remote MCP Endpoint:** https://twiggy-genie-k535.vercel.app/mcp

```mermaid
flowchart LR
    B["User Browser / MCP Client"] --> V["Vercel Services Edge Router"]
    V -->|"/api/*, /mcp, /health"| API["twiggy-genie-api (FastAPI Serverless)"]
    V -->|"All other paths"| FE["frontend (Vite Static SPA)"]
    API --> N[("Neon Managed PostgreSQL")]
    API --> G["Gemini API / Groq Fallback"]
```

---

## Vercel Services Configuration

The repository root `vercel.json` declares two services deployed together on every push to the main branch:

| Service | Root | Framework | Routing |
| --- | --- | --- | --- |
| `twiggy-genie-api` | Repository root | FastAPI (Python) | Handles `/api/*`, `/mcp`, `/mcp/*`, and `/health` |
| `frontend` | `frontend/` | Vite (React + TypeScript) | Serves the compiled SPA with fallback rewrite to `index.html` |

Additional serverless safeguards:
- **Database URL auto-discovery:** Recognizes managed cloud PostgreSQL environment variables (Neon/Vercel Postgres) automatically and normalizes URL encoding for special characters in passwords.
- **Cold-start schema & seed guard:** On serverless cold start, ensures tables exist, applies non-destructive additive column guards matching migrations `0006` and `0007`, backfills restaurant snapshots safely, and seeds the 120-kitchen / 3,000-dish catalog if empty.
- **Stateless MCP JSON mode:** Ensures `/mcp` operates cleanly under serverless execution without relying on persistent in-memory HTTP sessions.

---

## Optional Alternative Blueprint (Render)

A `render.yaml` blueprint is retained in the repository as an **optional, inactive** deployment alternative defining a free-tier managed PostgreSQL database and Python 3.12 FastAPI web service running Alembic migrations, seeding, and Uvicorn with Groq configuration. Active production traffic is served exclusively by **Vercel Services + Neon**, not Render.

---

## Environment Configuration Roles (No Secrets)

| Variable Name | Purpose |
| --- | --- |
| `DATABASE_URL` | Primary PostgreSQL connection URL (Neon pooled URL recommended in production) |
| `TEST_DATABASE_URL` | Isolated local PostgreSQL database used exclusively by automated tests |
| `JWT_SECRET_KEY` | Cryptographic secret used to sign and verify HS256 access tokens |
| `JWT_ALGORITHM` | Token signing algorithm (`HS256`) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Access token lifetime in minutes (default 60) |
| `ORDER_CONFIRMATION_EXPIRE_MINUTES` | Single-use checkout confirmation token TTL in minutes (default 5) |
| `LLM_PROVIDER` | Selects active primary provider (`gemini` or `groq`) |
| `GEMINI_API_KEY` | Credential for Google Gemini API (secret) |
| `GEMINI_MODEL` | Configurable Gemini model identifier |
| `GROQ_API_KEY` | Credential for Groq-compatible fallback API (secret) |
| `GROQ_MODEL` | Configurable Groq fallback model identifier |
| `MCP_SERVER_URL` | Target URL for Streamable HTTP MCP calls |
| `MCP_REQUEST_TIMEOUT_SECONDS` | Timeout applied to MCP tool invocations |
| `AGENT_MAX_TOOL_ROUNDS` | Upper bound on sequential tool-calling rounds per chat turn |
| `HIGH_VALUE_ORDER_THRESHOLD` | Threshold (₹2,000) requiring explicit high-value approval |
| `APP_ENV` | Runtime environment indicator (development/production) |
| `CORS_ORIGINS` / `CORS_ORIGIN_REGEX` | Permitted frontend origins (localhost and Vercel deployments) |
| `VITE_API_BASE_URL` | Optional frontend API origin override (defaults to same-origin on `k535`) |

All secrets are stored strictly in host environment settings or untracked local environment files and are never committed to Git.
