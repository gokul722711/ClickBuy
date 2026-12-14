"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useSyncExternalStore,
} from "react";
import { THEME_STORAGE_KEY } from "@/lib/config";

const VALID_THEMES = new Set(["light", "dark", "system"]);

const ThemeContext = createContext({
  theme: "system",
  resolvedTheme: "light",
  setTheme: () => {},
});

const listeners = new Set();

function notifyListeners() {
  for (const listener of listeners) {
    listener();
  }
}

function subscribeThemeStore(listener) {
  listeners.add(listener);

  const mediaQuery =
    typeof window !== "undefined" && window.matchMedia
      ? window.matchMedia("(prefers-color-scheme: dark)")
      : null;

  const handleStorage = (event) => {
    if (event.key === THEME_STORAGE_KEY) {
      notifyListeners();
    }
  };
  const handleMediaChange = () => notifyListeners();

  if (typeof window !== "undefined") {
    window.addEventListener("storage", handleStorage);
  }
  mediaQuery?.addEventListener?.("change", handleMediaChange);

  return () => {
    listeners.delete(listener);
    if (typeof window !== "undefined") {
      window.removeEventListener("storage", handleStorage);
    }
    mediaQuery?.removeEventListener?.("change", handleMediaChange);
  };
}

function getThemeSnapshot() {
  if (typeof window === "undefined") return "system";
  try {
    const stored = window.localStorage.getItem(THEME_STORAGE_KEY);
    return VALID_THEMES.has(stored) ? stored : "system";
  } catch {
    return "system";
  }
}

function getSystemDarkSnapshot() {
  if (typeof window === "undefined" || !window.matchMedia) return false;
  return window.matchMedia("(prefers-color-scheme: dark)").matches;
}

/**
 * Provides light, dark, and system theme state synchronized with DOM tokens and localStorage.
 * @param {{ children: import("react").ReactNode }} props
 */
export function ThemeProvider({ children }) {
  const theme = useSyncExternalStore(
    subscribeThemeStore,
    getThemeSnapshot,
    () => "system",
  );
  const systemDark = useSyncExternalStore(
    subscribeThemeStore,
    getSystemDarkSnapshot,
    () => false,
  );

  const resolvedTheme =
    theme === "system" ? (systemDark ? "dark" : "light") : theme;

  useEffect(() => {
    const root = document.documentElement;
    root.classList.toggle("dark", resolvedTheme === "dark");
    root.style.colorScheme = resolvedTheme;
  }, [resolvedTheme]);

  const setTheme = useCallback((nextTheme) => {
    if (!VALID_THEMES.has(nextTheme)) return;
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, nextTheme);
    } catch {
      // Ignore storage failures in restricted contexts
    }
    notifyListeners();
  }, []);

  const value = useMemo(
    () => ({ theme, resolvedTheme, setTheme }),
    [theme, resolvedTheme, setTheme],
  );

  return (
    <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>
  );
}

/**
 * Access current theme preference (`light` | `dark` | `system`) and resolved theme.
 */
export function useTheme() {
  return useContext(ThemeContext);
}
