# 16 — Limitations and Future Scope

Honest documentation of current boundaries and prioritized next steps.

---

## Known Limitations

| Area | Current Boundary | Impact |
| --- | --- | --- |
| Catalog cuisines | Seeded dataset covers 8 Indian cuisines; Italian cuisine is absent | Searches for Italian kitchens return zero matches from real data |
| Nutrition metadata | Dataset lacks calorie and protein-gram columns | AI assistant honestly refuses to fabricate protein/nutrition numbers |
| Simulated commerce | Payments, kitchen transitions, and delivery movement are simulated | Orders advance manually via the dashboard for demonstration rather than live rider GPS or payment webhooks |
| Single delivery fee rule | Multi-restaurant orders charge one combined delivery fee (free ≥ ₹500, else ₹40) | Simplifies checkout for demo clarity; real multi-pickup logistics would calculate per-kitchen courier fees |
| Session lifetime | Access tokens expire after 60 minutes without silent refresh tokens | Users staying idle past one hour must sign in again (handled cleanly via single auto-logout) |
| Serverless DB floor | Vercel-to-Neon baseline round-trip sits around ~1.2–1.3 seconds warm | Limits best-case simple API latency until Neon pooling/region alignment is optimized |
| External LLM variability | Live chat speed and availability depend on Gemini/Groq API capacity | Mitigated by payload compaction and automatic fallback, though third-party latency can still fluctuate |
| Real screenshots | No checked-in UI screenshot images currently live inside the assets folder | Documentation uses Mermaid diagrams rather than fabricated images |
| Uncommitted local evals | Local evaluation scripts/reports remain untracked or dirty outside the main branch | Production remains clean and unaffected; evaluation artifacts await explicit review before committing |
| MCP OAuth metadata host | Unauthenticated MCP challenge header advertises the deployment-specific Vercel hostname | Standard Bearer JWT MCP clients work normally; strict OAuth host-matching clients may need canonical domain pinning |

---

## Prioritized Future Scope

### Near-Term Improvements
- **Neon region & pooler tuning:** Confirm pooled Neon endpoint in the same region as Vercel (`us-east-1` / `iad1`) to drop baseline API latency significantly.
- **Refresh-token or sliding-session support:** Improve long browsing sessions while keeping short-lived access tokens.
- **Canonical MCP challenge host:** Pin the protected-resource metadata URL explicitly to the production domain.
- **Genuine UI screenshot gallery:** Capture verified desktop and mobile screenshots from the live site into the assets directory.

### Product Expansion
- **Real payment gateway integration:** Add sandbox/production checkout webhooks (such as Razorpay or Stripe) bound to the existing server-side confirmation token protocol.
- **Live delivery simulation & websockets:** Replace manual status advancement with real-time push updates and per-kitchen pickup tracking for multi-restaurant orders.
- **Split multi-kitchen delivery pricing:** Optionally support configurable courier-fee models while maintaining full server-side transparency.
- **Expanded catalog & nutrition data:** Incorporate verified nutritional values (calories, protein, macros), Italian/continental kitchens, and full allergen verification audits.
- **Saved favorites & scheduled orders:** Allow users to bookmark safe dishes, schedule recurring meals, and set customizable monthly spending budgets directly in profile preferences.
- **Automated CI pipeline:** Run full backend PostgreSQL tests, frontend TypeScript/build checks, and deterministic safety evaluations automatically on every pull request.
