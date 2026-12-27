# Contributing to Twiggy Genie

Thank you for contributing to Twiggy Genie. This repository powers a live, competition-ready AI food-ordering platform, so every change should prioritize safety, accuracy, backward compatibility, and measured quality.

---

## Core Contribution Principles

1. **Preserve transactional safety:** Never bypass server-side pricing, explicit two-phase order confirmation, high-value approval checks, or authenticated user ownership isolation.
2. **Preserve food safety:** Never relax dietary rules (Vegetarian, Jain, Eggetarian, Non-Vegetarian), allergen synonym checks, or unverified-allergen warnings.
3. **Preserve MCP compatibility:** Do not rename, remove, or break the schemas of the eight required MCP tools unless an intentional contract migration is explicitly approved.
4. **Protect the original dataset:** Never alter the seeded catalog files under the dataset directory.
5. **Keep documentation theory-based and factual:** Describe only verified, implemented behavior; distinguish completed items from planned scope; never include secrets or fabricated evidence.

---

## Change Workflow

| Step | Expectation |
| --- | --- |
| 1. Scope & audit | Inspect existing services, routes, components, and tests before introducing new layers. Reuse shared modules instead of duplicating logic. |
| 2. Focused edits | Keep pull requests scoped to a single feature, bug fix, or optimization without unrelated refactors or formatting churn. |
| 3. Database safety | Use additive, non-destructive Alembic migrations with revision identifiers of 32 characters or fewer, paired with idempotent serverless compatibility checks where needed. |
| 4. Verification | Run backend regression tests against an isolated PostgreSQL test database, plus frontend TypeScript validation and production build checks. |
| 5. Security review | Confirm no API keys, passwords, tokens, or personal data appear in diffs, logs, or reports. |
| 6. Review & approval | Summarize modified files, exact test results, and known limitations clearly before merging or deploying. |

---

## Documentation Standards

- Use clear headings, concise prose, structured tables, and Mermaid diagrams for flows or architectures.
- Avoid source code snippets in high-level documentation under the docs directory and root README.
- Ensure every internal link resolves cleanly and every external URL is real and verified.
- Update the changelog whenever a user-visible feature, safety fix, or performance milestone lands on the main branch.

---

## Reporting Issues

When reporting a defect, include:

- The affected workflow (for example: guest onboarding, AI chat, multi-restaurant cart, checkout, order history, or cancellation).
- Expected behavior versus observed behavior.
- Approximate timestamp and whether the issue occurred locally or on production.
- Non-sensitive identifiers only (never attach JWT tokens, API keys, passwords, or private emails).
