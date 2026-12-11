# JavaScript & JSX Coding Standards

These standards apply to all code under `frontend/`.

---

## 1. Strict Language Rule: JavaScript & JSX Only

- **TypeScript is strictly prohibited.** Do NOT create `.ts`, `.tsx`, or `tsconfig.json` files, and do NOT install `typescript` or `@types/*` packages.
- Use standard modern ES modules (`import` / `export`) supported by Next.js.
- File extension conventions:
  - `.jsx` for any file containing JSX syntax (React components, pages, layouts, providers).
  - `.js` for plain JavaScript modules (API clients, hooks without JSX, formatters, constants, config).

---

## 2. Formatting & Naming Conventions

- 2-space indentation, UTF-8, LF line endings (enforced via `.editorconfig`).
- **Components & Pages:** `PascalCase` for component names (`ProductCard`, `VendorOrderTable`). File names for reusable components use `PascalCase.jsx`; Next.js special route files follow framework conventions (`page.jsx`, `layout.jsx`, `loading.jsx`, `error.jsx`).
- **Variables, functions, hooks:** `camelCase` (`fetchCatalogProducts`, `useCartSummary`). Custom React hooks must always start with `use`.
- **Constants:** `UPPER_SNAKE_CASE` for module-level true constants (`DEFAULT_PAGE_SIZE`, `ORDER_STATUS_LABELS`).
- Use `eslint` (Next.js built-in ESLint config) and `prettier` (optional dev dependency) for consistent style.

---

## 3. Next.js & React Architecture

- Use **functional components** and React hooks exclusively—no class components.
- Keep route files (`src/app/**/page.jsx`) thin: compose feature components from `src/features/` and shared UI primitives from `src/components/`.
- **Server vs. Client Components (if App Router is used):**
  - Default to Server Components for public, cacheable, or SEO-critical marketplace views (category pages, product detail pages) when feasible.
  - Add `"use client"` only at the lowest interactive leaf components (filters, cart drawer, variant selector, forms) rather than wrapping whole pages unnecessarily.
- Keep components focused and single-purpose. Extract repeated markup or multi-step UI logic into smaller components or custom hooks.

---

## 4. API Integration & State Management

- Centralize all HTTP communication in `frontend/src/lib/` (e.g., `apiClient.js`, domain resource helpers). Components must never hardcode backend base URLs or duplicate `fetch` error-handling boilerplate.
- Handle loading, empty, and error states explicitly in every data-fetching view.
- Prefer built-in React state, URL search parameters (especially for category filters, sorting, and pagination so filtered pages are shareable and bookmarkable), and lightweight Context only where genuinely cross-cutting (e.g., auth session, cart summary).
- Do not introduce heavy global state libraries (Redux, MobX, etc.) without a documented architectural justification.

---

## 5. JSDoc for Clarity Without TypeScript

- Use concise **JSDoc** comments on shared `src/lib/` utilities, API functions, and non-trivial component props so IDE autocomplete and developer intent stay clear without TypeScript:

```js
/**
 * Format a minor-unit or decimal price string for marketplace display.
 * @param {string|number} amount
 * @param {string} [currency="USD"]
 * @returns {string}
 */
export function formatPrice(amount, currency = "USD") {
  // ...
}
```

---

## 6. Accessibility, Security & Performance

- Use semantic HTML (`<main>`, `<nav>`, `<button>`, `<label>`, `<form>`) and proper `alt` text for product images.
- Never render unescaped user/vendor-supplied HTML via `dangerouslySetInnerHTML`.
- Never store sensitive long-lived secrets in `NEXT_PUBLIC_*` environment variables (anything prefixed with `NEXT_PUBLIC_` is bundled into client JS).
- Optimize images via Next.js `<Image>` when configured for approved media hosts, and avoid shipping unnecessary client-side bundles.
