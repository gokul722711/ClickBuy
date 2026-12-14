"use client";

import { useSyncExternalStore } from "react";
import { Monitor, Moon, Sun } from "lucide-react";
import { cn } from "@/lib/utils";
import { useTheme } from "./ThemeProvider";

const THEME_OPTIONS = [
  { id: "light", label: "Light", Icon: Sun },
  { id: "dark", label: "Dark", Icon: Moon },
  { id: "system", label: "System", Icon: Monitor },
];

const emptySubscribe = () => () => {};

/**
 * Accessible segmented theme selector supporting Light, Dark, and System modes.
 * @param {{ compact?: boolean, className?: string }} [props]
 */
export function ThemeToggle({ compact = false, className }) {
  const { theme, resolvedTheme, setTheme } = useTheme();
  const mounted = useSyncExternalStore(
    emptySubscribe,
    () => true,
    () => false,
  );

  if (compact) {
    const nextMode = resolvedTheme === "dark" ? "light" : "dark";
    const ActiveIcon = mounted && resolvedTheme === "dark" ? Moon : Sun;
    return (
      <button
        type="button"
        onClick={() => setTheme(nextMode)}
        aria-label={`Switch to ${nextMode} theme`}
        title={`Switch to ${nextMode} theme`}
        className={cn(
          "inline-flex h-9 w-9 items-center justify-center rounded-md border border-border bg-surface text-fg-secondary transition-colors hover:bg-surface-muted hover:text-fg",
          className,
        )}
      >
        <ActiveIcon className="h-4 w-4" aria-hidden="true" />
      </button>
    );
  }

  return (
    <div
      role="group"
      aria-label="Color theme preference"
      className={cn(
        "inline-flex items-center rounded-md border border-border bg-surface p-0.5",
        className,
      )}
    >
      {THEME_OPTIONS.map(({ id, label, Icon }) => {
        const active = mounted ? theme === id : id === "system";
        return (
          <button
            key={id}
            type="button"
            onClick={() => setTheme(id)}
            aria-pressed={active}
            aria-label={`${label} theme`}
            title={`${label} theme`}
            className={cn(
              "inline-flex items-center gap-1.5 rounded px-2 py-1 text-xs font-medium transition-colors",
              active
                ? "bg-surface-elevated text-fg shadow-xs"
                : "text-fg-muted hover:text-fg",
            )}
          >
            <Icon className="h-3.5 w-3.5" aria-hidden="true" />
            <span className="hidden sm:inline">{label}</span>
          </button>
        );
      })}
    </div>
  );
}
