import type { ReactNode } from "react";

/** "Click X" under a navigation step. */
export function ClickHint({ children }: { children: ReactNode }) {
  return (
    <p className="tour-hint">
      <i className="ti ti-pointer" aria-hidden="true" />
      {children}
    </p>
  );
}
