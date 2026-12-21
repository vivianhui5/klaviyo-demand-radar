import type { ReactNode } from "react";
import { Icon } from "../ui/Icon";

/** "Click X" under a navigation step. */
export function ClickHint({ children }: { children: ReactNode }) {
  return (
    <p className="tour-hint">
      <Icon name="pointer" />
      {children}
    </p>
  );
}
