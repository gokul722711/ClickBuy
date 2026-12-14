import "./globals.css";
import { AppProviders } from "@/components/providers/AppProviders";
import { THEME_STORAGE_KEY } from "@/lib/config";

export const metadata = {
  title: "ClickBuy — Centralized Multi-Vendor Marketplace",
  description:
    "Centralized multi-vendor e-commerce marketplace frontend built with Next.js App Router.",
};

const THEME_INIT_SCRIPT = `
(function() {
  try {
    var mode = localStorage.getItem("${THEME_STORAGE_KEY}");
    var prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
    var resolved = (mode === "dark" || (mode !== "light" && prefersDark)) ? "dark" : "light";
    var root = document.documentElement;
    if (resolved === "dark") {
      root.classList.add("dark");
    } else {
      root.classList.remove("dark");
    }
    root.style.colorScheme = resolved;
  } catch (e) {}
})();
`.trim();

/**
 * Root application layout for ClickBuy.
 * Applies theme class synchronously in <head> to prevent theme flash on first paint.
 *
 * @param {{ children: import("react").ReactNode }} props
 */
export default function RootLayout({ children }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body>
        <AppProviders>{children}</AppProviders>
      </body>
    </html>
  );
}
