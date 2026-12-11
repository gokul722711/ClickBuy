# Django & Python Coding Standards

These standards apply to all code under `backend/`.

---

## 1. Python & Formatting Style

- Follow **PEP 8** with a maximum line length of **100 characters** and 4-space indentation (enforced via `.editorconfig`).
- Use clear, descriptive `snake_case` names for functions, variables, modules, and model fields, and `PascalCase` for classes.
- Write concise docstrings for modules, classes, and public service functions explaining **why** or **contract boundaries**, not restating obvious code.
- Use `ruff` (proposed dev dependency) for linting and formatting consistency—avoid adding redundant overlapping linters.

---

## 2. Modular Monolith App Layout

Each business domain lives in `backend/apps/<domain>/` with a predictable internal structure:

```text
apps/<domain>/
├── __init__.py
├── apps.py
├── admin.py
├── models.py          # Data schema and model-level invariants
├── services.py        # Write operations, state transitions, atomic transactions
├── selectors.py       # Read queries and optimized ORM projections
├── serializers.py     # DRF input validation & output representation
├── views.py           # Thin DRF views / viewsets
├── permissions.py     # Domain-specific authorization checks
├── tasks.py           # Celery background tasks for this domain
├── urls.py            # App-level API routing
├── migrations/
└── tests/             # Unit and API integration tests for this domain
```

### Separation of Responsibilities

- **Views (`views.py`):** Parse requests, enforce authentication and permissions, validate input via serializers, call `services.py` or `selectors.py`, and return serialized responses. Never place multi-step business logic or raw transaction orchestration inside views.
- **Serializers (`serializers.py`):** Handle payload shape validation, type coercion, and output serialization. Keep side-effecting writes in `services.py`.
- **Services (`services.py`):** Own business rules, cross-model state transitions, and `@transaction.atomic` boundaries. Raise domain-specific exceptions rather than returning HTTP status codes.
- **Selectors (`selectors.py`):** Encapsulate complex read queries, filtering, and ORM optimizations (`select_related`, `prefetch_related`, `only`).
- **Models (`models.py`):** Define schema, database constraints (`UniqueConstraint`, `CheckConstraint`, indexes), and simple property helpers. Avoid fat models with cross-app side effects.

---

## 3. Database & ORM Discipline (PostgreSQL)

- Always define explicit `db_index=True` or `Meta.indexes` for frequent filter/join keys (`vendor`, `category`, `status`, `created_at`).
- Enforce invariants at the database level whenever possible using `UniqueConstraint` and `CheckConstraint` (e.g., non-negative stock quantity, unique `(vendor, sku)`).
- Prevent N+1 query regressions by using `select_related` (for `ForeignKey` / `OneToOneField`) and `prefetch_related` (for reverse relations / `ManyToManyField`) in `selectors.py`.
- Wrap multi-step state mutations (such as checkout, order creation, and inventory reservation) in `django.db.transaction.atomic()` and lock contended stock rows with `select_for_update()`.
- Keep migrations small, forward-only, and committed alongside the model changes they introduce. Never edit already-applied migrations after merge.

---

## 4. Django REST Framework Conventions

- Configure global DRF defaults in `config/settings/`:
  - Require explicit `permission_classes` on every view (default to `IsAuthenticated` globally, explicitly opt into `AllowAny` for public catalog/auth endpoints).
  - Use consistent pagination (e.g., page-number or cursor pagination configured globally).
  - Return a consistent JSON error structure across validation, permission, and domain errors.
- Always declare `fields` explicitly on `ModelSerializer`—never use `fields = "__all__"`.
- Version API routes under `/api/v1/`.

---

## 5. Security & Multi-Vendor Isolation

- **Never trust client-supplied `vendor_id` or `user_id` for ownership.** Derive the acting user from `request.user` and verify vendor membership/role before reading or mutating vendor resources.
- Scope all vendor portal querysets at the queryset/selector boundary (e.g., `filter(vendor=acting_vendor)`), not only at object-level checks.
- Store secrets and environment-specific settings in environment variables; never hardcode credentials, secret keys, or debug flags in Python files.
- Never use bare `except:` or swallow exceptions silently.

---

## 6. Testing Standards

- Place domain unit and API tests inside `backend/apps/<domain>/tests/` and cross-domain integration tests in `backend/tests/`.
- Every service function and API endpoint must have tests covering:
  - Happy path
  - Validation errors
  - Unauthorized / cross-vendor access denial (403/404)
  - Concurrency or edge-case constraints (e.g., insufficient inventory)
- Run tests against PostgreSQL (not SQLite) in CI and local verification so PostgreSQL-specific indexes, constraints, and `JSONB` queries behave identically to production.
