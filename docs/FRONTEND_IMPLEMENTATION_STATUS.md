# ClickBuy — Frontend Implementation Status (Track 2)

- **Execution Track:** **Track 2 — Complete Frontend Development** (`Frontend Foundation -> Auth/Accounts -> Marketplace Discovery -> Cart/Checkout -> Vendor Workspace -> Super Admin Workspace -> Final Integration`)
- **Current Phase:** **Track 2 Complete — Phase 6.7 (Cross-Portal Integration, E2E, Accessibility & Responsive QA)** *(Phases 6.1–6.6 verified)*
- **Stack Constraints:** Next.js App Router (`16.x`), React (`19.x`), **JavaScript & JSX only (no TypeScript)**, Tailwind CSS (`v4`), Lucide icons, TanStack Query (`v5`), React Hook Form + Zod, native `fetch` with Django Session + CSRF credentials.
- **Last Updated:** 2026-12-14

Status Legend: **Not Started** | **In Progress** | **Implemented** | **Verified** | **Blocked**

---

## 1. Phase 6 Overview & Implementation Order

| Sub-Phase | Scope | Target Entry Routes | Current Status |
|---|---|---|---|
| **6.1 — Foundation & Integration** | Design tokens, Light/Dark/System themes, Tailwind v4, shared UI primitives, 3 portal layouts + auth layout, Django Session + CSRF `apiClient`, TanStack Query & RHF/Zod helpers | `/`, `/vendor`, `/superadmin` (shells) | **Verified** *(live browser visual check noted in §11–12)* |
| **6.2 — Shared Authentication & Customer Account** | Login, registration, logout, email verification, forgot/reset password, portal switching, customer profile, address book, language preferences | `/login`, `/register`, `/forgot-password`, `/reset-password`, `/verify-email`, `/account/*`, `/vendor`, `/superadmin`, `/superadmin/login` | **Verified** *(live Chrome register→session login→redirect E2E, API contracts, schemas, lint & Next.js build passed)* |
| **6.3 — Customer Marketplace & Discovery** | Homepage discovery, category tree/landing pages, search, dynamic category-attribute filters, sorting, canonical product detail & vendor offer comparison | `/`, `/categories`, `/categories/[slug]`, `/products`, `/products/[slug]` | **Verified** *(live Chrome product/offer comparison, theme toggle & viewports passed; homepage CMS & autocomplete blocked on backend)* |
| **6.4 — Cart, Checkout, Payments & Customer Orders** | Server-managed guest & auth cart, automatic/idempotent merge, authenticated checkout, simulated payment/retry, order history, shipment tracking, cancellations & returns | `/cart`, `/checkout`, `/orders`, `/orders/[orderUuid]` | **Verified** *(live Chrome guest cart→merge→checkout→order detail + live API 402/retry/idempotency/cancel/return passed)* |
| **6.5 — Vendor Portal Operations** | Vendor onboarding application & private doc upload, R-08 vendor context selector, profile/members/invitations, offers/proposals/media/variants, inventory/alerts, orders/shipments/returns, analytics/finance | `/vendor/*`, `/vendor/onboarding` | **Verified** *(live Chrome multi-vendor `AudioHub QA`↔`SonicDirect QA` switch & all vendor routes + live API onboarding/doc/fulfilment/reports E2E passed)* |
| **6.6 — Super Admin Portal** | Hidden `/superadmin` portal governance, dashboard KPIs, vendor/application review, customer management, RBAC role assignment, catalogue moderation, order/refund overrides, shipments, settings & audit logs | `/superadmin/*` | **Verified** *(live Chrome admin login, all `/superadmin/*` routes, Escape modal dismissal + live API RBAC/moderation/refund E2E passed; backend gaps noted in §7/§12)* |
| **6.7 — Integration, Accessibility & Polish** | End-to-end customer/vendor/admin UI verification, CORS/session security, responsive & accessibility QA, regression fixes | Cross-portal | **Verified** *(live API E2E + headless Chrome CDP E2E across 3 portals + 3 viewports passed; visual contrast & desktop DevTools MCP skipped as noted in §8/§12)* |

---

## 2. Phase 6.1 — Foundation & Integration Checklist

| Requirement | Status | Implementation & Notes |
|---|---|---|
| JavaScript & JSX only (zero TypeScript) | **Verified** | Verified zero `.ts`, `.tsx`, `tsconfig.json`, or `@types/*` in repository |
| Tailwind CSS v4 + `@tailwindcss/postcss` setup | **Verified** | `frontend/postcss.config.mjs`, `@import "tailwindcss"` in `src/app/globals.css` |
| Centralized light/dark color & semantic design tokens | **Implemented** | `src/styles/tokens.css` & `@theme inline` (`#FFFFFF`/`#F5F7FA`/`#172033`/`#2563EB`/`#0F9F8F` light; `#10141D`/`#191F2B`/`#F1F5F9`/`#60A5FA`/`#2DD4BF` dark) |
| Light / Dark / System theme switching & persistence without initial render flash | **Implemented** | Head inline script in `src/app/layout.jsx` + `ThemeProvider.jsx` (`useSyncExternalStore`) + `ThemeToggle.jsx` |
| Customer Marketplace layout shell (`/`) without `/superadmin` links | **Verified** | `MarketplaceLayout.jsx` (`index.html` built output confirmed 0 `superadmin` references) |
| Operational Vendor Portal layout shell (`/vendor`) | **Implemented** | `VendorLayout.jsx` with desktop sidebar, mobile Escape-dismissible drawer & `/vendor` foundation shell |
| Restricted Super Admin layout shell (`/superadmin`) | **Implemented** | `AdminLayout.jsx` with compact sidebar, mobile Escape-dismissible drawer & `/superadmin` foundation shell |
| Shared Authentication layout shell (`AuthLayout`) | **Implemented** | `AuthLayout.jsx` centered shell ready for Phase 6.2 auth pages |
| Reusable accessible UI primitives (Button, Input, Select, Checkbox, Card, Badge, Dialog, Dropdown, States, Toast, PageHeader, Container) | **Implemented** | Built with accessible labels, ARIA roles/attributes, Escape handlers & token styles under `src/components/ui/` |
| Centralized native `fetch` API client (Session cookies, CSRF bootstrap, `AbortSignal`, JSON/non-JSON/`FormData` handling, `ApiError` envelope) | **Verified** | `src/lib/apiClient.js` verified by `node --test tests/apiClient.test.mjs` (6/6 passing) |
| TanStack Query provider, defaults & React Hook Form + Zod helper | **Implemented** | `src/lib/queryClient.js`, `AppProviders.jsx`, `src/lib/forms.js` (`useZodForm`, `applyApiFieldErrors`) |
| Next.js production build & ESLint verification | **Verified** | `npm run lint` and `npm run build` passed cleanly |

---

## 3. Phase 6.2 — Authentication & Customer Account Features

| Feature | Status | Backend Dependency & Notes |
|---|---|---|
| Shared login page (`/login`) & session establishment | **Implemented** | `POST /api/v1/auth/login/`, `GET /api/v1/auth/csrf/`; API contract, redirect validation & Zod schema **Verified** |
| Customer registration (`/register`) & post-register guest cart merge | **Implemented** | `POST /api/v1/auth/register/`; API contract & Zod schema **Verified** |
| Logout action with CSRF protection & protected cache clearing | **Implemented** | `POST /api/v1/auth/logout/`; clears user/portal/account React Query caches (`authApi` & unauthorized handler **Verified**) |
| Current session restoration & portal capability bootstrap (`/auth/me/`, `/portals/`) | **Verified** | `AuthProvider.jsx` + `GET /api/v1/auth/me/` & `GET /api/v1/portals/`; DRF `not_authenticated` 403 vs RBAC 403 separation **Verified** |
| Route protection (`/account/*`, `/vendor`, `/superadmin`) & open-redirect prevention | **Implemented** | `RouteGuard.jsx` + `redirects.js` (`getSafeRedirectPath`, `buildLoginRedirectUrl` **Verified**); waits for initialization |
| Vendor workspace access & R-08 multi-vendor context selection | **Implemented** | `GET /api/v1/portals/`, `POST /api/v1/portals/vendors/select/`; API contract **Verified** (team/invitations deferred to 6.5) |
| Restricted Super Admin login (`/superadmin/login`) & hidden `/superadmin` access guard | **Implemented** | Validates `admin` portal capability via `/api/v1/portals/`; public `index.html` confirmed 0 `/superadmin` links |
| Email verification flow (send/resend & token confirm) | **Implemented** | `POST /api/v1/auth/email/verification/send/`, `.../confirm/` (`/verify-email?uid=&token=`); API contracts **Verified** |
| Password recovery & change flows (forgot, reset, authenticated password change) | **Implemented** | `POST /api/v1/auth/password/forgot/`, `.../reset/`, `.../change/`; API contracts & Zod schemas **Verified** |
| Multi-device session listing / remote revocation | **Blocked** | **Missing backend capability:** backend supports current-session logout & session-preserving password change, with no `/auth/sessions/` list/revoke endpoint |
| Customer profile & independent preferences (`language`, `country`, `currency`, `time_zone`) | **Implemented** | `GET/PATCH /api/v1/me/profile/`, `GET/PATCH /api/v1/me/preferences/`; API contracts **Verified** |
| Customer address book CRUD & default shipping/billing toggles | **Implemented** | `GET/POST /api/v1/me/addresses/`, `PATCH/DELETE .../addresses/{uuid}/`; API contracts & `addressSchema` **Verified** |

---

## 4. Phase 6.3 — Customer Marketplace & Discovery Features

| Feature | Status | Backend Dependency & Notes |
|---|---|---|
| Marketplace homepage with live search, categories, brands & published products (`/`) | **Implemented** | Reuses `GET /api/v1/categories/`, `GET /api/v1/brands/`, `GET /api/v1/products/`; **CMS featured/promotional sections endpoint (`HomepageSection`) not yet implemented in backend** |
| Hierarchical category navigation & category landing pages (`/categories`, `/categories/[slug]`) | **Implemented** | `GET /api/v1/categories/`, `GET /api/v1/categories/{slug}/attributes/`; breadcrumb & tree utilities **Verified** |
| Dynamic category-attribute filter sidebar & URL search-param state | **Implemented** | Renders filters dynamically by `data_type` (`select`, `multi_select`, `boolean`, `integer`, `decimal`, `text`, `date`) & `attr.<code>` params; `catalogFilters.js` **Verified** |
| Product search, price-range filtering, sorting & pagination (`/products`) | **Implemented** | `GET /api/v1/products/` (`q`, `category`, `brand`, `min_price`, `max_price`, `in_stock`, `sort`, `page`); debounced search + `AbortSignal`; API contract **Verified** |
| Autocomplete / search suggestions | **Blocked** | **Missing backend capability:** no `/products/suggestions/` or autocomplete endpoint exists in backend |
| Canonical product detail page (media gallery, specs, variant selector) (`/products/[slug]`) | **Implemented** | `GET /api/v1/products/{slug}/`; separates canonical info/specs/variants from vendor offers; API contract **Verified** |
| Multi-vendor seller offer comparison & offer selection | **Implemented** | Compares `offers` per selected variant (`vendor`, `price`, `compare_at_price`, `available_quantity`, `handling_time_days`, min/max limits) |

---

## 5. Phase 6.4 — Cart, Checkout, Payments & Customer Orders

| Feature | Status | Backend Dependency & Notes |
|---|---|---|
| Server-managed guest session cart & header item count badge (`/cart`) | **Implemented** | Uses backend Django session cart (`GET /api/v1/cart/`, `POST /api/v1/cart/items/`); API contract **Verified** |
| Multi-vendor cart grouping, quantity updates, item removal & price/stock revalidation | **Implemented** | `PATCH/DELETE /api/v1/cart/items/{uuid}/`, `POST /api/v1/cart/validate/`; API contracts **Verified** *(bulk clear-cart endpoint absent on backend; items removed individually)* |
| Automatic & idempotent guest-to-customer cart merge on login/register | **Implemented** | Automatic on Django `/auth/login/` & `/auth/register/` + idempotent `POST /api/v1/cart/merge/` sync in `AuthProvider.jsx`; API contract **Verified** |
| Checkout authentication & safe intended destination restoration (`/checkout`) | **Implemented** | `RouteGuard` preserves `/checkout` across `/login?next=%2Fcheckout` & `/register?next=%2Fcheckout` |
| Authenticated checkout validation, inline address creation & idempotent submission | **Implemented** | `POST /api/v1/checkout/validate/`, `POST /api/v1/checkout/` (`Idempotency-Key`, `shipping_address_public_id`); API contract **Verified** *(shipping/tax charges return backend `0.00` baseline until `P-06`/`P-07`)* |
| Simulated payment methods, failure (`402`) handling & payment retry | **Implemented** | `simulated_card`, `simulated_upi`, `simulated_netbanking` + `POST /api/v1/orders/{uuid}/payments/retry/`; API contract **Verified** |
| Customer order confirmation, order history, sub-orders & shipment tracking (`/orders`, `/orders/[orderUuid]`) | **Implemented** | `GET /api/v1/orders/`, `GET /api/v1/orders/{uuid}/`, `GET /api/v1/orders/{uuid}/shipments/`; chronological `ShipmentEvent` timeline; API contracts **Verified** |
| Pre-dispatch order/sub-order cancellation, partial/full return requests & refund visibility | **Implemented** | `POST /api/v1/orders/{uuid}/cancel/`, `POST /api/v1/orders/sub-orders/{vo_uuid}/cancel/`, `POST /api/v1/orders/sub-orders/{vo_uuid}/returns/`, `GET /api/v1/returns/`; API contracts **Verified** |

---

## 6. Phase 6.5 — Vendor Workspace Features

| Feature | Status | Backend Dependency |
|---|---|---|
| Vendor onboarding application draft, private document upload & status tracking | **Implemented** | `/api/v1/vendors/applications/`, `.../applications/{uuid}/`, `.../submit/`, `.../documents/` |
| R-08 multi-vendor context selector & live membership/permission gating | **Implemented** | `GET /api/v1/portals/`, `POST /api/v1/portals/vendors/select/`, `["vendor"]` cache eviction + `X-Vendor-ID` |
| Vendor profile, shipping profile & operational status/history | **Implemented** | `GET/PATCH /api/v1/vendors/{vendor_uuid}/profile/`, `.../status/`, `GET/PUT .../shipping-profile/` |
| Vendor staff invitations, role assignments, suspension & membership history | **Implemented** | `/api/v1/vendors/{vendor_uuid}/members/`, `.../members/{uuid}/`, `.../members/history/`, `/api/v1/vendors/invitations/` |
| Vendor offers CRUD, canonical product proposals, variants & media | **Implemented** | `/api/v1/vendors/{vendor_uuid}/products/search/`, `.../products/`, `.../variants/`, `.../media/`, `/api/v1/vendors/{vendor_uuid}/offers/` |
| Inventory overview, threshold configuration, stock adjustments & alerts | **Implemented** | `/api/v1/vendors/{vendor_uuid}/inventory/overview/`, `.../inventory/`, `.../adjust/`, `.../stock-movements/`, `.../notifications/` |
| Vendor sub-orders, courier shipment creation, tracking events & returns | **Implemented** | `/api/v1/vendors/{vendor_uuid}/orders/`, `.../transition/`, `.../cancel/`, `.../shipments/`, `.../events/`, `/returns/` |
| Domain-scoped vendor analytics & financial summaries (dashboard, sales, orders, products, finance) | **Implemented** | `/api/v1/vendors/{vendor_uuid}/reports/{summary,sales,orders,products,finance}/` |

---

## 7. Phase 6.6 — Super Admin Workspace Features

| Feature | Status | Backend Dependency |
|---|---|---|
| Hidden `/superadmin` entry guard & permission-filtered navigation | **Implemented** | `GET /api/v1/portals/`, `AdminLayout.jsx`, per-route RBAC guards; `0` `"superadmin"` links in public `/` HTML |
| Domain-scoped Super Admin executive dashboard KPIs | **Implemented** | `GET /api/v1/admin/dashboard/` (`start_date`, `end_date`) |
| Vendor onboarding review queue, private doc inspection & vendor suspend/reactivate | **Implemented** | `/api/v1/admin/vendor-applications/` (`review`, `request-information`, `approve`, `reject`, `documents/.../download/`), `/api/v1/admin/vendors/` |
| Customer search, detail view & suspend/reactivate moderation | **Implemented** | `/api/v1/admin/customers/`, `.../customers/{uuid}/`, `.../suspend/`, `.../reactivate/` |
| Platform & customer RBAC role assignment/revocation management | **Implemented** | `/api/v1/admin/permissions/`, `/api/v1/admin/roles/`, `/api/v1/admin/users/{user_uuid}/roles/` |
| Categories, brands, dynamic attributes, product proposal & offer moderation | **Implemented** | `/api/v1/admin/categories/`, `.../brands/`, `.../attributes/`, `.../products/`, `.../products/moderation/`, `.../moderate/`, `/api/v1/admin/offers/` |
| Cross-vendor order monitoring, return/refund overrides & shipment oversight | **Implemented** | `/api/v1/admin/orders/`, `.../sub-orders/{uuid}/cancel/`, `.../refunds/`, `/api/v1/admin/returns/`, `/api/v1/admin/shipments/` *(shipment listing read-only on backend)* |
| Platform settings inspection & searchable audit logs | **Implemented** | `GET /api/v1/admin/settings/` *(read-only baseline; settings PATCH & `homepage-sections` APIs absent on backend)*, `GET /api/v1/admin/audit-logs/` |
| Homepage content management & platform settings editing | **Blocked** | **Missing backend capabilities:** no `/api/v1/admin/homepage-sections/` or `PATCH /api/v1/admin/settings/` endpoints exist in backend yet |

---

## 8. Phase 6.7 — Integration & Refinement Features

| Feature | Status | Notes |
|---|---|---|
| Live Full-Stack API E2E & Security Verification (`127.0.0.1:8000`) | **Verified** | Verified unauthenticated `not_authenticated` 403, CSRF rejection, support-admin RBAC denial, private vendor doc download isolation, R-08 cross-vendor 403 blocking, guest cart -> merge, guest checkout block, 402/pending payment & idempotency, sub-order fulfilment/shipment/events, cancel/return/restock, simulated refund, audit logs, and vendor finance reports |
| Live Browser Customer, Vendor & Super Admin E2E (Headless Chrome CDP against `:3000` + `:8000`) | **Verified** | Verified `/` -> approved canonical product (`/products/[slug]`) -> guest cart -> `/cart` -> `/register?next=%2Fcheckout` -> inline address -> simulated checkout -> `/orders/[uuid]`; multi-vendor seller login -> `/vendor` -> vendor switch (`Vendor A` -> `Vendor B`) & all `/vendor/*` routes; `/superadmin/login` -> all `/superadmin/*` routes (`0` uncaught exceptions, `0` HTTP 5xx; note `/favicon.ico` 404 absent asset) |
| Responsive, Theme & Keyboard Accessibility QA | **Verified** | Verified zero horizontal overflow (`scrollWidth <= innerWidth`) across desktop (`1440x900`), tablet (`768x1024`), and mobile (`390x844`), light/dark theme toggle persistence (`localStorage` + `<html class="dark">`), `h1`/landmarks, and `Escape` dialog dismissal on `/superadmin/rbac` *(desktop `chrome-devtools-mcp` interactive visual contrast inspection was unavailable due to missing `DevToolsActivePort`; contrast & reduced-motion inspected structurally in CSS tokens)* |
| Phase 6.7 Integration Defects Fixed | **Verified** | 1) Fixed Django `CORS_ALLOW_HEADERS` (`base.py`) to permit `x-vendor-id` & `idempotency-key` preflights; 2) Fixed `RegisterForm.jsx` to call `loginWithPassword` immediately after `registerCustomer` so Django session cookies establish before redirect; 3) Fixed `apiClient.js` `402` error extraction (`parsed.failure_reason`); 4) Fixed `hasPlatformPermission` -> `hasAdminPermission` across 13 Super Admin pages/views; 5) Fixed vendor/admin private document download URLs to prepend `API_BASE_URL`; 6) Aligned `VendorOrdersView` / `vendor/orders` / `vendor/reports` permission gates + unverified-email onboarding banner |

---

## 9. Dependencies on Existing Backend APIs (Verified in Phases 6.1–6.6)

- **Authentication & CSRF (`R-02`):** Django `SessionAuthentication` (`SESSION_COOKIE_HTTPONLY=True`, `SESSION_COOKIE_SAMESITE="Lax"`, `CSRF_COOKIE_SAMESITE="Lax"`, `CORS_ALLOW_CREDENTIALS=True`). State-changing browser requests require `X-CSRFToken` from `csrftoken`, bootstrapped via `GET /api/v1/auth/csrf/`. Unauthenticated requests to `IsAuthenticated` views return HTTP `403` with `error.code === "not_authenticated"` (distinct from true RBAC `403`).
- **Auth & Password Endpoints:** `/api/v1/auth/{register,login,logout,me}/`, `/api/v1/auth/email/verification/{send,confirm}/`, `/api/v1/auth/password/{forgot,reset,change}/` (email links route to `/verify-email?uid=&token=` and `/reset-password?uid=&token=`).
- **Portal Contexts (`R-08`):** `/api/v1/portals/`, `/api/v1/portals/{select,current,clear}/`, `/api/v1/portals/vendors/`, `/api/v1/portals/vendors/select/`.
- **Customer Account Endpoints:** `/api/v1/me/profile/`, `/api/v1/me/preferences/`, `/api/v1/me/addresses/`, `/api/v1/me/addresses/{address_uuid}/`.
- **Public Catalogue Endpoints:** `GET /api/v1/categories/`, `GET /api/v1/categories/{slug}/attributes/`, `GET /api/v1/brands/`, `GET /api/v1/products/` (`q`, `category`, `brand`, `min_price`, `max_price`, `in_stock`, `sort`, `page`, `attr.<code>`), `GET /api/v1/products/{slug}/`.
- **Cart Endpoints:** `GET /api/v1/cart/`, `POST /api/v1/cart/items/`, `PATCH/DELETE /api/v1/cart/items/{item_uuid}/`, `POST /api/v1/cart/validate/`, `POST /api/v1/cart/merge/`.
- **Checkout, Orders, Tracking & Returns Endpoints:** `POST /api/v1/checkout/validate/`, `POST /api/v1/checkout/`, `GET /api/v1/orders/`, `GET /api/v1/orders/{order_uuid}/`, `GET /api/v1/orders/{order_uuid}/shipments/`, `POST /api/v1/orders/{order_uuid}/payments/retry/`, `POST /api/v1/orders/{order_uuid}/cancel/`, `POST /api/v1/orders/sub-orders/{vendor_order_uuid}/cancel/`, `POST /api/v1/orders/sub-orders/{vendor_order_uuid}/returns/`, `GET /api/v1/returns/`, `GET /api/v1/returns/{return_uuid}/`.
- **Vendor Operations & Onboarding Endpoints (`R-08`):** `/api/v1/vendors/{vendor_uuid}/{profile,status,shipping-profile,members,members/history}/`, `/api/v1/vendors/invitations/`, `/api/v1/vendors/applications/`, `/api/v1/vendors/{vendor_uuid}/{products,products/search,offers,inventory,inventory/overview,stock-movements,notifications,orders,shipments,returns,reports/*}/`.
- **Super Admin Governance Endpoints:** `/api/v1/admin/{dashboard,settings,audit-logs,permissions,roles,users/{uuid}/roles,customers,vendors,vendor-applications,categories,brands,attributes,products,products/moderation,offers,orders,orders/sub-orders/{uuid}/cancel,orders/sub-orders/{uuid}/refunds,shipments,returns,refunds}/`.
- **Error Envelope:** [`backend/common/exceptions.py`](file:///home/gokulakrishnan/ClickBuy/backend/common/exceptions.py) standardizes DRF/service errors under `{ error: { code, message, details } }`.
- **Health Check:** `GET /api/v1/health/` returns `{ status, database, broker }` (`200` when PostgreSQL is reachable even if optional Valkey broker is stopped; `503` when DB fails).

---

## 10. Implemented Files & Components (Phases 6.1–6.6)

- **Config & Styling:**
  - `frontend/next.config.mjs` — `remotePatterns` configured for Django local media origin (`/media/**`)
  - `frontend/postcss.config.mjs` — Tailwind CSS v4 PostCSS plugin configuration
  - `frontend/src/styles/tokens.css` & `frontend/src/app/globals.css` — Centralized Light & Dark theme variables + Tailwind `@theme inline`
  - `frontend/src/lib/config.js`, `frontend/src/lib/utils.js`, `frontend/src/lib/redirects.js` — `API_BASE_URL`, `API_ORIGIN`, `formatCurrency()`, `resolveMediaUrl()`, `formatStatusLabel()`, `getSafeRedirectPath()`
- **API, Server State & Domain Services:**
  - `frontend/src/lib/apiClient.js`, `authApi.js`, `accountApi.js`, `catalogApi.js`, `cartApi.js`, `orderApi.js`, `vendorApi.js`, `adminApi.js`, `queryClient.js`, `forms.js`
  - `frontend/src/components/providers/AppProviders.jsx` — Root `QueryClientProvider`, `ThemeProvider`, `ToastProvider`, `AuthProvider`
- **Theme & UI Primitives:**
  - `frontend/src/components/theme/ThemeProvider.jsx`, `ThemeToggle.jsx`
  - `frontend/src/components/ui/` — `Button.jsx`, `Badge.jsx`, `Card.jsx`, `Label.jsx`, `Input.jsx`, `PasswordInput.jsx`, `Textarea.jsx`, `Select.jsx`, `Checkbox.jsx`, `FormField.jsx`, `Dialog.jsx`, `DropdownMenu.jsx`, `StateViews.jsx`, `ToastProvider.jsx`, `Container.jsx`, `PageHeader.jsx`
- **Auth, Account, Catalog, Cart, Checkout & Order Features + Pages:**
  - `frontend/src/features/auth/` — `AuthProvider.jsx`, `RouteGuard.jsx`, `schemas.js`, `LoginForm.jsx`, `RegisterForm.jsx`, `ForgotPasswordForm.jsx`, `ResetPasswordForm.jsx`, `VerifyEmailView.jsx`
  - `frontend/src/features/account/` — `AccountShell.jsx`, `ProfilePreferencesView.jsx`, `AddressBookView.jsx`, `SecuritySettingsView.jsx`
  - `frontend/src/features/catalog/` — `catalogFilters.js`, `ProductCard.jsx`, `HomeMarketplaceView.jsx`, `CategoryTreeView.jsx`, `ProductCatalogExplorer.jsx`, `ProductDetailView.jsx`
  - `frontend/src/features/cart/` — `useCart.js`, `CartPageView.jsx`
  - `frontend/src/features/checkout/` — `CheckoutPageView.jsx`
  - `frontend/src/features/orders/` — `OrderHistoryView.jsx`, `OrderDetailView.jsx`
  - `frontend/src/features/vendor/` — `VendorDashboardView.jsx`, `VendorCatalogueView.jsx`, `VendorInventoryView.jsx`, `VendorOrdersView.jsx`, `VendorOrderDetailView.jsx`, `VendorReportsView.jsx`, `VendorTeamView.jsx`, `VendorSettingsView.jsx`, `VendorOnboardingView.jsx`
  - `frontend/src/features/admin/` — `AdminDashboardView.jsx`, `AdminVendorsView.jsx`, `AdminCustomersView.jsx`, `AdminCatalogueView.jsx`, `AdminOrdersView.jsx`, `AdminShipmentsView.jsx`, `AdminRbacView.jsx`, `AdminAuditLogsView.jsx`, `AdminSettingsView.jsx`
  - `frontend/src/components/layouts/MarketplaceLayout.jsx`, `VendorLayout.jsx`, `AdminLayout.jsx`, `AuthLayout.jsx`
  - App Router routes: `/`, `/categories`, `/categories/[slug]`, `/products`, `/products/[slug]`, `/cart`, `/checkout`, `/orders`, `/orders/[orderUuid]`, `/login`, `/register`, `/forgot-password`, `/reset-password`, `/verify-email`, `/account`, `/account/addresses`, `/account/security`, `/vendor`, `/vendor/onboarding`, `/vendor/{catalogue,inventory,orders,orders/[vendorOrderUuid],reports,team,settings}`, `/superadmin`, `/superadmin/login`, `/superadmin/{vendors,customers,catalogue,orders,shipments,rbac,audit,settings}`
- **Tests:**
  - `frontend/tests/apiClient.test.mjs`, `authAndAccount.test.mjs`, `marketplaceAndCart.test.mjs`, `vendorAndAdmin.test.mjs`

---

## 11. Targeted Verification Evidence (Phases 6.1–6.7)

| Check | Command | Result |
|---|---|---|
| Frontend Contract, Security & Regression Tests | `cd frontend && node --test tests/*.mjs` | **Passed** (`27/27` tests across `11` suites, including HTTP `402` `failure_reason` extraction and `hasAdminPermission` coverage across all Super Admin pages/views) |
| Backend CORS Preflight & Health Tests | `cd backend && .venv/bin/python manage.py test common.tests` | **Passed** (`4/4` tests passing, including `OPTIONS` preflight for `x-vendor-id`, `idempotency-key`, `x-csrftoken`) |
| Backend Checks, Migrations & Ruff | `cd backend && .venv/bin/python manage.py check && .venv/bin/python manage.py makemigrations --check --dry-run && .venv/bin/ruff check config/settings/base.py common/tests.py` | **Passed** (`0` system issues, no pending migrations, Ruff clean) |
| Live Full-Stack API + Chrome CDP E2E | `live_e2e_qa.py` + `cdp_browser_qa.mjs` against `:8000` & `:3000` | **Passed** (All 7 API E2E stages + all 4 real Chromium Customer/Vendor/Admin/Viewport/Escape stages passed; `0` JS exceptions, `0` 5xx responses) |
| ESLint | `cd frontend && npm run lint` | **Passed** (0 errors, 0 warnings) |
| Next.js Production Build | `cd frontend && npm run build` | **Passed** (`next build` compiled cleanly; `34` static + `3` dynamic App Router route entries compiled) |
| Zero TypeScript Audit | Repository `find` for `*.ts`, `*.tsx`, `tsconfig.json` (excluding `node_modules`/`.next`/`.venv`) | **Passed** (0 files found; zero TypeScript packages in `frontend/package.json`) |
| Hidden Super Admin Check | Grep on `.next/server/app/index.html` + live public DOM check | **Passed** (`0` occurrences of `"superadmin"` in public `/` HTML or DOM) |

---

## 12. Outstanding Blockers or Deferred Items

- **Missing Backend Capabilities:**
  - Public `HomepageSection` / promotional banner API (homepage renders live categories, brands, and published catalog without fabricated promotional data).
  - Search autocomplete / suggestions API.
  - Bulk cart clear endpoint (`DELETE /api/v1/cart/`); items are removed individually.
  - Multi-device active session listing/revocation (`update_session_auth_hash` & current-session logout exist).
  - Non-zero checkout shipping/tax rate engines remain pending policy decisions `P-06`/`P-07`.
  - Super Admin platform settings mutation (`PATCH /api/v1/admin/settings/`), homepage CMS section endpoints (`/api/v1/admin/homepage-sections/`), and admin shipment correction (`PATCH /api/v1/admin/shipments/{uuid}/`) are not yet exposed by the backend.
- **Environment / Browser Limitations:**
  - `chrome-devtools-mcp --autoConnect` could not attach to desktop Chrome (`DevToolsActivePort` missing), so browser E2E, viewport (`1440x900`, `768x1024`, `390x844`), theme toggle, Escape modal dismissal, and console/network verification ran via headless `/usr/bin/google-chrome` CDP; manual screen-reader (NVDA/VoiceOver) and live Valkey broker verification remain unexecuted in this environment (`broker: "unavailable"`).
  - `frontend/public/` does not yet contain `favicon.ico` (cosmetic `404` logged in browser network).
- **Track 2 Status:** All Customer, Vendor, and Super Admin workflows supported by the backend have been implemented and verified end-to-end across Track 2 Phases 6.1–6.7.
