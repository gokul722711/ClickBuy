# AGENTS.md — ClickBuy Engineering & Agent Instructions

This document defines mandatory project-wide rules, architectural boundaries, and development conventions for all contributors and AI coding agents working in the **ClickBuy** repository.

---

## 1. Project Identity & Scope

**ClickBuy** is a centralized multi-vendor e-commerce marketplace.

- **Current Phase:** Phase 0 — Foundation & Architecture.
- **Core Model:** Multiple vendors operate inside one centralized marketplace. Customers share a single identity, cart, checkout, and order system. Vendors manage their own catalogue, inventory, orders, shipping, and business information. Product categories support configurable, category-specific specifications, attributes, filters, and variants.

---

## 2. Technology Stack (Fixed)

| Layer | Technology |
|---|---|
| **Backend** | Python, Django, Django REST Framework (DRF) |
| **Frontend** | React, Next.js, JavaScript (`.js`) and JSX (`.jsx`) only |
| **Database** | PostgreSQL |
| **Async / Cache** | Celery + Redis-compatible broker/cache (e.g., Valkey / Redis) |
| **Deployment** | Linux containers + Kubernetes (eventual target) |

---

## 3. Strict Non-Negotiable Constraints

1. **No TypeScript:** Do NOT introduce `.ts`, `.tsx`, `tsconfig.json`, `@types/*`, or TypeScript compiler/tooling dependencies anywhere in the repository. All frontend code must be standard JavaScript and JSX.
2. **No Unnecessary Dependencies:** Do not add frameworks, state libraries, ORMs, CSS frameworks, or third-party services unless explicitly justified and approved. Prefer Django, DRF, PostgreSQL, Celery, Redis/Valkey, React, and Next.js built-in capabilities first.
3. **No Premature Microservices or K8s:** Keep the backend as a **modular monolith** (a single Django project organized into clean domain apps under `backend/apps/`). Do not introduce microservices or Kubernetes manifests prematurely.
4. **Simulated Payments Only (No Real Gateways Yet):** Support only a basic simulated payment adapter (payment attempts, status, transaction reference, failure, and retry). Do NOT integrate real payment gateways, financial ledgers, commission engines, vendor settlements, or store raw card details.
5. **No Independent Vendor Storefronts Initially:** Preserve one centralized marketplace experience with mandatory authentication before purchase (no guest checkout). Keep vendor ownership isolated so branded storefronts can be layered on later.
6. **No Silent Assumptions:** When requirements or technical choices are pending in `DECISION_LOG.md`, stop and clarify before implementing irreversible schema or API contracts.

---

## 4. Repository Structure

```text
ClickBuy/
├── AGENTS.md                 # Project-wide engineering & agent rules (this file)
├── README.md                 # Project overview & documentation map
├── backend/                  # Django + DRF modular monolith
│   ├── config/               # Django settings, root URLs, WSGI/ASGI
│   ├── apps/                 # Domain modules (accounts, vendors, catalog, cart, orders, shipping)
│   ├── common/               # Shared utilities, base models, permissions, pagination
│   ├── requirements/         # Pinned Python dependencies (base, dev, prod)
│   └── tests/                # Cross-app integration tests
├── frontend/                 # Next.js + React (JavaScript & JSX only)
│   ├── src/
│   │   ├── app/              # Next.js App Router pages & layouts
│   │   ├── components/       # Shared UI components (.jsx)
│   │   ├── features/         # Feature-scoped UI modules (.js / .jsx)
│   │   ├── lib/              # API client, helpers, constants (.js)
│   │   └── styles/           # Global styles
│   └── public/               # Static assets
├── deploy/                   # Linux Dockerfiles and Kubernetes manifests
└── docs/                     # Architecture, ADRs, specs, standards, roadmap, setup
```

---

## 5. Architectural Boundaries & Conventions

### Backend (Modular Monolith)
- Organize domain logic into cohesive Django apps under `backend/apps/`.
- **Cross-app boundaries:** Apps must not reach across and mutate another app's models arbitrarily. Expose clean service functions (`services.py`), read queries (`selectors.py`), and async tasks (`tasks.py`) at app boundaries.
- **Keep views thin:** DRF views/viewsets handle HTTP parsing, auth/permissions, serialization, and delegating to services/selectors.
- **Vendor isolation:** Every vendor-owned mutation or query (vendor offers, SKUs/variants, inventory, vendor sub-orders, shipping, business info) must explicitly authorize against the authenticated user's vendor membership and RBAC permissions, scoping queries by `vendor_id`.
- **Product/Offer separation:** Keep common `Product` identity/specifications separate from `VendorOffer`, `ProductVariant`, and `Inventory`.
- **PostgreSQL first:** Use PostgreSQL features responsibly (transactions, `select_for_update` for inventory/checkout concurrency, composite indexes, and `JSONB` with GIN indexing where dynamic schema fits).

### Frontend (Next.js JS/JSX)
- **Strict JS/JSX:** Use `.jsx` for files returning JSX and `.js` for non-JSX modules.
- **Thin API layer:** All backend communication goes through `frontend/src/lib/` API helpers—never scatter raw `fetch` URLs across UI components.
- **Centralized UX, modular features:** Organize UI by marketplace feature under `frontend/src/features/` and keep shared primitives in `frontend/src/components/`.

### Future Storefront Readiness
- Do not hardcode a single-store assumption into products, inventory, orders, or shipping.
- Keep `Vendor` as a first-class entity with a unique `slug` and business profile, and ensure fulfillment/shipping are scoped per vendor so future Phase 2 vendor-branded storefronts (`/stores/<slug>` or custom routing) can reuse the same backend APIs and data model.

---

## 6. Essential Project Records & Coding Standards

- Authoritative records: `AGENTS.md`, `PROJECT_CONTEXT.md`, `PROJECT_STATUS.md`, `DECISION_LOG.md`, [`docs/PRD.md`](docs/PRD.md), and [`docs/SYSTEM_DESIGN.md`](docs/SYSTEM_DESIGN.md).
- Detailed coding references: [`docs/coding-standards/django.md`](docs/coding-standards/django.md) and [`docs/coding-standards/javascript.md`](docs/coding-standards/javascript.md).

---

## 7. Documentation & Decision Workflow

- Update `DECISION_LOG.md` and `PROJECT_STATUS.md` only when decisions or phase progress materially change.
- Keep `docs/SYSTEM_DESIGN.md` synchronized with implemented schema and API contracts.
- Never overwrite or delete existing files without inspecting them first and confirming destructive changes.
- Never commit secrets, `.env` files, database dumps, or local virtual environments.
- Never automatically advance to a new roadmap phase without user review and approval.
