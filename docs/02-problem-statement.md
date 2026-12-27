# 02 — Problem Statement

## Background

Online food ordering is ubiquitous, yet the user experience between craving a meal and confidently confirming a safe, affordable order remains fragmented. Adding conversational AI without strict architectural guardrails frequently makes the experience worse by introducing hallucinated dishes, incorrect totals, missed allergens, or accidental order placements.

---

## Key Problems Addressed

### 1. High Cognitive Load in Meal Discovery
Users routinely open multiple restaurant menus, switch between apps or tabs, filter manually for vegetarian or Jain options, and mentally compare base dish prices against ratings, preparation time, GST, and delivery thresholds.

### 2. Unreliable Dietary and Allergen Trust
Food-ordering interfaces often treat missing allergen metadata as implicitly safe or rely only on dish names. For users with strict dietary rules (such as Jain restrictions covering onion, garlic, and root vegetables) or food allergies (such as peanuts, dairy, gluten, soy, eggs, tree nuts, or shellfish), ambiguous labeling creates real risk.

### 3. Rigid Single-Restaurant Cart Constraints
Traditional platforms restrict each cart to a single kitchen. When a user wants Chinese starters from one restaurant and North Indian curries from another, they face a frustrating modal asking them to wipe their existing basket and start over.

### 4. Unsafe Conversational Commerce
Unconstrained language models can invent restaurant names, miscalculate discounts or taxes, treat malicious menu text as instructions (prompt injection), or interpret casual remarks such as "looks good" as authorization to place an order.

### 5. Limited Visibility Into Past Orders and Spending
Users rarely receive transparent explanations of price changes when reordering previous meals, clear eligibility guidance when cancelling orders, or meaningful analytics showing how their food budget is used over time.

---

## Why Twiggy Genie Was Built

Twiggy Genie demonstrates how modern agentic AI and standard commerce engineering reinforce each other when responsibilities are cleanly separated:

| Challenge | Design Principle Adopted |
| --- | --- |
| Hallucinated recommendations | Ground every suggestion in live database results via authenticated MCP tools |
| Unverified food safety | Enforce diet, allergen synonyms, and unverified status in backend services, not prompts alone |
| Single-kitchen friction | Support a Universal Multi-Restaurant Cart with per-kitchen grouping and one combined delivery fee |
| Accidental order placement | Require a server-issued, single-use confirmation token and explicit user approval |
| Opaque pricing & budgets | Calculate subtotal, GST, delivery fee, and promo discounts exclusively on the server |
| Slow serverless UX | Minimize SQL round trips, eliminate client waterfalls, cache safely, and split frontend bundles |
