"use client";

import { createContext, useCallback, useContext, useMemo, useState } from "react";
import { AlertCircle, CheckCircle2, Info, X } from "lucide-react";
import { cn } from "@/lib/utils";

const ToastContext = createContext({
  toast: () => {},
  dismissToast: () => {},
});

const VARIANT_CONFIG = {
  info: {
    Icon: Info,
    classes: "border-border bg-surface-elevated text-fg",
    iconClass: "text-primary",
  },
  success: {
    Icon: CheckCircle2,
    classes: "border-success/30 bg-surface-elevated text-fg",
    iconClass: "text-success",
  },
  error: {
    Icon: AlertCircle,
    classes: "border-danger/40 bg-surface-elevated text-fg",
    iconClass: "text-danger",
  },
};

/**
 * Accessible toast/notification provider for transient feedback across all portals.
 * @param {{ children: import("react").ReactNode }} props
 */
export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);

  const dismissToast = useCallback((id) => {
    setToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const toast = useCallback(
    ({ title, description, variant = "info", durationMs = 4500 }) => {
      const id =
        typeof crypto !== "undefined" && crypto.randomUUID
          ? crypto.randomUUID()
          : `${Date.now()}-${Math.random()}`;
      setToasts((prev) => [...prev.slice(-3), { id, title, description, variant }]);
      if (durationMs > 0) {
        setTimeout(() => {
          setToasts((prev) => prev.filter((item) => item.id !== id));
        }, durationMs);
      }
      return id;
    },
    [],
  );

  const value = useMemo(() => ({ toast, dismissToast }), [toast, dismissToast]);

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div
        aria-live="polite"
        aria-atomic="false"
        className="pointer-events-none fixed right-4 bottom-4 z-50 flex w-full max-w-sm flex-col gap-2 pl-8 sm:pl-0"
      >
        {toasts.map((item) => {
          const cfg = VARIANT_CONFIG[item.variant] || VARIANT_CONFIG.info;
          const Icon = cfg.Icon;
          return (
            <div
              key={item.id}
              role={item.variant === "error" ? "alert" : "status"}
              className={cn(
                "pointer-events-auto flex items-start gap-3 rounded-lg border p-3.5 shadow-md",
                cfg.classes,
              )}
            >
              <Icon
                className={cn("mt-0.5 h-4 w-4 shrink-0", cfg.iconClass)}
                aria-hidden="true"
              />
              <div className="min-w-0 flex-1">
                {item.title && (
                  <p className="text-sm font-semibold text-fg">{item.title}</p>
                )}
                {item.description && (
                  <p className="mt-0.5 text-xs text-fg-secondary">{item.description}</p>
                )}
              </div>
              <button
                type="button"
                onClick={() => dismissToast(item.id)}
                aria-label="Dismiss notification"
                className="rounded p-1 text-fg-muted hover:bg-surface-muted hover:text-fg"
              >
                <X className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            </div>
          );
        })}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  return useContext(ToastContext);
}
