# ClickBuy — Project Status

- **Current Phase:** Phase 1 — Pre-Publishing Database & Verification Checkpoint Complete
- **Phase Status:** Local `clickbuy` database recreated, migrated, and verified; **awaiting GitHub publishing review and approval**
- **Last Updated:** 2026-12-11

## Completed in Phase 0
- [x] Repository structure, `.gitignore`, `.editorconfig`, authoritative PRD v1.5 (`docs/PRD.md`), and consolidated docs established and signed off (`R-01`, `R-02`, `R-04`, `R-05`, `R-06`, `P-03` approved).

## Completed in Phase 1
- [x] **Task 1–2:** Created `backend/.venv` (Python `3.15.2`), initialized modular Django + DRF + Celery skeleton + `/api/v1/health/`, and initialized Next.js `16.5.1` App Router + CSS Modules (JS/JSX only) skeleton.
- [x] **Task 3A–3D:** Implemented custom email-primary `User` (`AUTH_USER_MODEL = "accounts.User"`), `CustomerProfile`, custom RBAC (`Permission`, `Role`, `UserRole` + 11 seeded PRD roles & 22 permissions), customer authentication (`/api/v1/auth/*`), vendor onboarding (`/api/v1/vendors/*`, `/api/v1/admin/vendor-applications/*`), and centralized portal authorization (`/api/v1/portals/*`).
- [x] **Pre-Publishing Database Migration Checkpoint:**
  - Backed up pre-recreation `clickbuy` DB safely outside the repo (`clickbuy_pre_recreate_20261211.dump`).
  - Recreated `clickbuy` (owner `clickbuy`) and applied all 22 migrations cleanly (`accounts.0001`–`0002`, `vendors.0001`–`0002`, `admin`, `auth`, `contenttypes`, `sessions`).
  - Verified `showmigrations`, `manage.py check`, `makemigrations --check --dry-run` (`No changes detected`), `ruff check .`, 41/41 backend tests, `npm run lint` + `npm run build`, and live HTTP API smoke tests against `clickbuy`.
  - Created local development superuser (`devadmin@clickbuy.local`).

## Current Blockers / Approval Gates
- **GitHub Publishing Gate:** All changes remain uncommitted on branch `main`; awaiting user review and approval for stage-by-stage Git commits and push.
- **Optional Local Service:** Valkey is currently stopped on `127.0.0.1:6379` (optional per `D-22`).
- **Deferred Decisions:** `R-03` & `R-07` (Phase 3), `P-01`, `P-02`, `P-04`–`P-10` remain open in [`DECISION_LOG.md`](DECISION_LOG.md).

## Next Actionable Task
Upon user review and approval, execute the stage-by-stage GitHub publishing process (ensuring all migration files are committed in their appropriate stage commits and `.env*` / dumps / `.venv` remain untracked).
