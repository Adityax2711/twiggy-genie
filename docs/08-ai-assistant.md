# 08 — AI Assistant

## Role and Design Philosophy

Twiggy Genie's conversational assistant helps users discover food, evaluate trade-offs, manage carts, preview orders, and track or cancel orders through natural English and Hinglish messages. It is engineered around one strict rule: **the model suggests and orchestrates; the backend validates and executes.**

---

## Orchestration Pipeline

```mermaid
flowchart LR
    M["User Message"] --> I["Intent & Reference Parser"]
    I --> P["Load Verified User Profile & Recent Orders"]
    P --> LLM["Gemini Primary / Groq Fallback"]
    LLM --> T["Dynamic MCP Tool Calls"]
    T --> C["Compact & Sanitize Tool Payloads"]
    C --> R["Deterministic Safety & Ranking Cards"]
    R --> S["SSE Stream to UI (Tables + Cards)"]
```

---

## Dual-Provider Resilience

- **Primary Provider:** Google Gemini via the official `google-genai` SDK.
- **Fallback Provider:** Groq-compatible LLM endpoint (configured with `openai/gpt-oss-20b`).
- **Graceful Degradation:** When the primary provider encounters high-demand outages, rate limits, HTTP payload errors, or timeouts, orchestration transitions automatically to the fallback provider without exposing API keys or fabricating responses.
- **Payload Compaction:** Large multi-menu tool responses are compacted by approximately 70% before re-entering model context — keeping top open restaurants and safe-first dishes while preserving every dietary, allergen, rating, and pricing field.

---

## Intent Understanding & Multi-Turn Memory

Before invoking the language model, the intent layer extracts structured cues including:

- Dietary requirement (Vegetarian, Jain, Eggetarian, Non-Vegetarian).
- Budget ceiling and cheapest-value signals.
- Cuisine, spice preference, meal type, and delivery location.
- Contextual references to earlier turns (such as referring to previously listed restaurants or asking for the second dish).

Conversation messages and tool-call traces are persisted in PostgreSQL, isolated strictly by authenticated user ID. When a user reloads a saved conversation, interactive recommendation cards are reconstructed directly from stored tool outputs so follow-up actions remain functional.

---

## Transparent Recommendation Ranking

Candidate dishes are filtered for food safety **first** and ranked **second**. No rating, popularity, or preference score can rescue a dish that violates the user's diet or confirmed allergens.

Ranking weighs:
1. Rating quality (dish and restaurant rating).
2. Price and budget alignment (with stronger price weighting for budget/cheapest queries).
3. Spice preference match.
4. Preferred cuisines and actual non-cancelled order history.
5. Availability and delivery feasibility.

Every recommendation card explains concisely why the dish matched, shows verified dietary flags, clearly marks unknown allergen data as **UNVERIFIED**, and provides live View Menu, Add to Cart, and Compare actions.

---

## Safe Presentation & Streaming UX

- Live progress streams over Server-Sent Events (`conversation`, `tools_discovered`, `tool_call`, `tool_result`, `delta`, `done`, `error`).
- A safe, JSX-only Markdown renderer displays aligned tables, bold/italic emphasis, headings, and lists without enabling raw HTML injection. Merged dish-and-restaurant cells are split automatically into clean columns.
- Honest boundaries: the assistant never invents nutrition or protein-gram figures (absent from the catalog), never invents confirmation IDs, never places orders in the same turn as previewing, and never claims a failed tool succeeded.
