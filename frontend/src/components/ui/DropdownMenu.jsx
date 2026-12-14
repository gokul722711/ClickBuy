"use client";

import { useEffect, useId, useRef, useState } from "react";
import { cn } from "@/lib/utils";

/**
 * Accessible dropdown menu primitive with Escape and outside-click dismissal.
 * @param {object} props
 * @param {(helpers: { open: boolean, toggle: () => void, menuId: string }) => import("react").ReactNode} props.trigger
 * @param {(helpers: { close: () => void }) => import("react").ReactNode} props.children
 * @param {"left" | "right"} [props.align="right"]
 * @param {string} [props.className]
 */
export function DropdownMenu({
  trigger,
  children,
  align = "right",
  className,
}) {
  const [open, setOpen] = useState(false);
  const containerRef = useRef(null);
  const menuId = useId();

  useEffect(() => {
    if (!open) return undefined;

    const handlePointerDown = (event) => {
      if (containerRef.current && !containerRef.current.contains(event.target)) {
        setOpen(false);
      }
    };
    const handleKeyDown = (event) => {
      if (event.key === "Escape") {
        setOpen(false);
      }
    };

    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [open]);

  return (
    <div ref={containerRef} className={cn("relative inline-block", className)}>
      {trigger({
        open,
        toggle: () => setOpen((prev) => !prev),
        menuId,
      })}
      {open && (
        <div
          id={menuId}
          role="menu"
          className={cn(
            "absolute z-40 mt-2 min-w-52 rounded-lg border border-border bg-surface-elevated p-1.5 shadow-md",
            align === "left" ? "left-0" : "right-0",
          )}
        >
          {typeof children === "function"
            ? children({ close: () => setOpen(false) })
            : children}
        </div>
      )}
    </div>
  );
}

/**
 * Dropdown menu item button.
 */
export function DropdownMenuItem({ className, children, ...props }) {
  return (
    <button
      type="button"
      role="menuitem"
      className={cn(
        "flex w-full items-center gap-2 rounded-md px-2.5 py-2 text-left text-sm text-fg-secondary transition-colors hover:bg-surface-muted hover:text-fg",
        className,
      )}
      {...props}
    >
      {children}
    </button>
  );
}
