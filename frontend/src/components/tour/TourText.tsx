import type { ReactNode } from "react";

/** A figure the tour wants to stand out. */
export function Stat({ children }: { children: ReactNode }) {
  return <b className="tour-stat">{children}</b>;
}

/** "Click X" under a navigation step. */
export function ClickHint({ children }: { children: ReactNode }) {
  return (
    <p className="tour-hint">
      <i className="ti ti-pointer" aria-hidden="true" />
      {children}
    </p>
  );
}
