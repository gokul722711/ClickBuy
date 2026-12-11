# ClickBuy — Project Context

## Product Scope
**ClickBuy** is a centralized multi-vendor e-commerce marketplace:
- **Centralized Marketplace & Portals:** Shared customer identity, unified product discovery/cart/checkout/order history, and centralized server-side session portal contexts (`customer`, `vendor`, `admin`) backed by live RBAC and `VendorMembership` revalidation.
- **Vendor Operations:** Vendors manage their own onboarding/business profile, product offers, SKUs, variants, inventory, vendor sub-orders, dispatch, and shipment tracking—with strict backend-enforced vendor data isolation.
- **Configurable Catalogue:** Hierarchical categories with configurable, inheritable, localized attributes (types, units, allowed values, validation, required/searchable/filterable/displayable/variant-axis flags) and managed `Brand`s. Common product identity and specifications are logically separated from vendor-specific offers, purchasable variants, and inventory.
- **Checkout, Payments & Delivery:** Mandatory authentication before purchase (no guest checkout); parent `Order` split into per-vendor `VendorOrder` sub-orders with status history; basic simulated payment adapter (attempts, status, transaction reference, failure, retry, duplicate-callback safety); vendor-managed shipping, delivery estimates, and tracking events; permitted cancellation/return hooks.
- **Administration & RBAC:** Configurable role-based access control across Platform Admin, Vendor User, and Customer roles; vendor onboarding/approval; catalogue moderation; homepage/featured content management; audit logs.
- **Internationalization (i18n):** Browser/system language detection with fallback, persistent manual preference, localized UI & catalogue labels, and independent language, currency, country, time zone, and tax jurisdiction concerns.
- **Deferred Scope (Phase 2+):** Branded vendor storefronts (`/stores/<slug>`), multiple warehouses, bulk integrations, enterprise APIs/analytics, real payment gateways/ledgers/commissions/split payouts, centralized logistics aggregators, microservices, and premature Kubernetes rollout.

## Fixed Technology Stack
- **Backend:** Python, Django, Django REST Framework (modular monolith under `backend/apps/`)
- **Frontend:** React, Next.js (**JavaScript `.js` and JSX `.jsx` only — TypeScript prohibited**)
- **Database:** PostgreSQL
- **Cache & Async Tasks:** Redis-compatible service (Valkey/Redis) + Celery
- **Deployment Target:** Linux containers & Kubernetes (deferred until application readiness)

## Backend Module Boundaries
`accounts` (users, RBAC roles/permissions, customer profiles, addresses, preferences) · `vendors` (organizations, onboarding/approval, team members) · `catalog` (categories, brands, dynamic attributes, common products, vendor offers, variants, inventory, stock movements, media) · `cart` (unified customer cart) · `orders` (checkout, parent orders, vendor sub-orders, status history, simulated payment attempts, returns/cancellations/refunds) · `shipping` (shipments, delivery estimates, tracking events) · `common` (permissions, base models, audit logs, homepage content config, exceptions, i18n helpers).

## Authoritative Records
- Rules: [`AGENTS.md`](AGENTS.md)
- Product Requirements: [`docs/PRD.md`](docs/PRD.md)
- System Design (Architecture, ER Diagram, API Contracts, Conventions, Local Setup): [`docs/SYSTEM_DESIGN.md`](docs/SYSTEM_DESIGN.md)
- Decisions & Open Questions: [`DECISION_LOG.md`](DECISION_LOG.md)
- Current Progress: [`PROJECT_STATUS.md`](PROJECT_STATUS.md)
