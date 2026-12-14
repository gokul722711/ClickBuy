import { cn } from "@/lib/utils";

/**
 * Centered responsive content container preventing horizontal overflow.
 */
export function Container({ size = "xl", className, children, ...props }) {
  const maxWidth =
    size === "sm"
      ? "max-w-2xl"
      : size === "md"
        ? "max-w-4xl"
        : size === "lg"
          ? "max-w-6xl"
          : "max-w-7xl";

  return (
    <div
      className={cn("mx-auto w-full px-4 sm:px-6 lg:px-8", maxWidth, className)}
      {...props}
    >
      {children}
    </div>
  );
}
