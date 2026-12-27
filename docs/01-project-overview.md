# 01 — Project Overview

## What Is Twiggy Genie?

Twiggy Genie is a full-stack, AI-powered food discovery, multi-restaurant ordering, order tracking, and personal food-spending analytics platform. It unites a warm, light, mobile-responsive web application with a secure commerce backend, an official Model Context Protocol (MCP) server, and a safety-first conversational AI assistant.

Rather than bolting a generic chatbot onto static restaurant cards, Twiggy Genie connects natural-language discovery directly to live PostgreSQL catalog records, server-enforced dietary and allergen validation, multi-restaurant cart management, and a two-phase checkout confirmation protocol.

---

## Core Objectives

| Objective | How Twiggy Genie Delivers It |
| --- | --- |
| Frictionless onboarding | Passwordless profile creation issues an isolated authenticated session immediately while preserving standard email/password accounts |
| Trustworthy AI recommendations | All suggestions originate from live MCP tool calls against real restaurants and dishes, ranked transparently |
| Strict food safety | Vegetarian, Jain, Eggetarian, and Non-Vegetarian rules plus allergen synonym checks and unverified warnings are enforced on the server |
| Flexible ordering | A Universal Multi-Restaurant Cart lets users combine dishes from multiple restaurants and cuisines in one order |
| Safe transactions | Server-calculated pricing, single-use confirmation tokens, and mandatory high-value approval above ₹2,000 prevent unintended orders |
| Full post-order control | Order history, itemized bill details, five-step tracking, safe cancellation with confirmation, and revalidated reordering |
| Informed spending | An authenticated spending dashboard summarizes weekly and monthly outlays in Indian Standard Time (IST) |

---

## Scope & Dataset Foundation

Twiggy Genie operates on the official `twiggy_genie_v1` dataset without altering any original catalog records:

- **120 restaurants** across **6 Indian cities** (including Bengaluru, Mumbai, Delhi, Hyderabad, Pune, and additional catalog cities).
- **3,000 dishes** spanning **8 cuisines**: South Indian, North Indian, Biryani, Chinese, Street Food, Desserts, Healthy, and Seafood.
- Real availability flags, open/closed kitchen states, pricing in INR, ratings, spice levels, preparation durations, vegetarian/egg/non-veg classifications, Jain compatibility flags, and allergen metadata.

---

## Target Audience

- **Everyday diners** who want fast, personalized meal discovery matching diet, allergies, spice preference, and budget.
- **Groups and households** ordering items from multiple restaurants or cuisines in a single checkout.
- **Budget-conscious users** comparing total estimated order costs (including delivery fees and GST) and tracking weekly/monthly spending.
- **External MCP clients and evaluators** integrating directly with the authenticated Streamable HTTP MCP endpoint.

---

## Competition Summary

Twiggy Genie is live in production at https://twiggy-genie-k535.vercel.app (source repository: https://github.com/Adityax2711/twiggy-genie). Every core module — authentication, commerce API, eight-tool MCP server, contextual AI agent with fallback resilience, safety guardrails, Module 8 intelligence pages, multi-restaurant cart, order cancellation hardening, and measured performance optimization — is implemented and active.
