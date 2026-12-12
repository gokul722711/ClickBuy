# ClickBuy — Project Context

## Execution Strategy (Approved)
**Backend First → Frontend Second → Final Integration and Production:**
1. **Track 1 — Complete Backend Development:** Complete the backend models, services, RBAC, REST APIs, transactional integrity, and automated tests across **Engineering Phases 1–5** before full frontend buildout (keeping the existing Next.js shell intact).
2. **Track 2 — Complete Frontend Development:** Build the Next.js JS/JSX frontend sequentially: Customer Marketplace -> Customer Auth & Accounts -> Discovery/Filters/PDP -> Seller Comparison/Cart/Checkout -> Customer Orders/Tracking -> Vendor Portal/Dashboard -> Vendor Catalogue/Inventory/Orders -> Super Admin (`/superadmin`).
3. **Track 3 — Final Integration & Production:** End-to-end cross-portal verification, security/performance hardening, Linux, containers, Kubernetes, monitoring, and backups.

## Authoritative Seven-Phase Engineering Roadmap
*(Distinct from Product-Release Phase 1 / Phase 2 scope in [`docs/PRD.md`](docs/PRD.md).)*

| Phase | Name | Main Deliverables |
|---|---|---|
| **0** | Project Foundation | Repository, architecture, PRD, development environment, and conventions. |
| **1** | Backend Foundation | Django, PostgreSQL, authentication, RBAC, customer accounts, vendor onboarding, and platform permissions. |
| **2** | Catalogue Management | Categories, attributes, products, variants, vendor offers, pricing, inventory, media, and moderation. |
| **3** | Customer Experience | Customer-facing marketplace discovery APIs/UI, search, filters, product details, seller comparison, accounts, cart, and checkout. |
| **4** | Order Management | Parent/sub-orders, order lifecycle, vendor processing, shipping, tracking, cancellations, returns, and refunds. |
| **5** | Vendor Portal & Administration | Vendor and platform administration: vendor management, product/inventory/order management, analytics, financial summaries, and Super Admin. |
| **6** | Production Preparation | Security, performance, integration testing, deployment, Linux, containers, Kubernetes, monitoring, and backups. |

## Product Vision & Core Architectural Rules
- **Centralized Marketplace (`/`)**: Shared identity, unified discovery, vendor offer comparison, backend-managed **guest session cart** across multiple vendors merged idempotently upon login/registration, and **mandatory customer authentication before checkout** (no guest checkout).
- **Vendor Portal (`/vendor`, linked from customer account dropdown)**: Authenticated customers onboard without duplicate accounts; approved vendors manage offers, SKUs, variants, inventory, sub-orders, and manual tracking with request-scoped vendor isolation (`R-08`).
- **Super Admin Portal (`/superadmin`, hidden reserved route)**: Omitted from public navigation/footer/dropdowns with no public registration; enforced server-side via ClickBuy platform RBAC (independent of `is_staff`/`is_superuser`).
- **One Shared Identity:** One central `accounts.User` (`email` + password, no `username`); Identity, Authorization, and Request-Scoped Portal Context remain strictly separated.
- **Catalogue Model (`R-03`, `R-07`, `P-04` Approved):** Hybrid relational category/attribute schema + validated `JSONB` (GIN) specifications/variant attributes; centralized canonical product registry (search-existing + vendor proposals reviewed/merged by admins); central canonical approval + validated vendor-managed offers.
- **Orders, Payments & i18n:** Parent `Order` + `VendorOrder` sub-orders; simulated payment adapter only; independent language, currency, country, time zone, and tax jurisdiction (`IN` / `INR` / `en` initial launch baseline); deferred Product-Release Phase 2 branded storefronts (`/stores/<slug>`).

## Fixed Technology Stack & Module Boundaries
- **Stack:** Python, Django, DRF (modular monolith) · PostgreSQL · Celery + Valkey/Redis · React, Next.js App Router + CSS Modules (**JavaScript `.js`/`.jsx` only; zero TypeScript**) · Linux & Kubernetes (Phase 6).
- **Apps (`backend/apps/`):** `accounts` · `vendors` · `catalog` · `cart` · `orders` · `shipping` · `common`.

## Authoritative Records
- [`AGENTS.md`](AGENTS.md) · [`docs/PRD.md`](docs/PRD.md) (v1.6) · [`docs/SYSTEM_DESIGN.md`](docs/SYSTEM_DESIGN.md) · [`docs/CATALOGUE_ARCHITECTURE.md`](docs/CATALOGUE_ARCHITECTURE.md) · [`DECISION_LOG.md`](DECISION_LOG.md) · [`PROJECT_STATUS.md`](PROJECT_STATUS.md)
