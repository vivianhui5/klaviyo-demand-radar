import type { ReactNode } from "react";
import { Icon } from "./Icon";
import "./InlineError.css";

/** A short failure message next to the control that failed, announced when it appears. */
export function InlineError({ children }: { children: ReactNode }) {
  return (
    <p className="inline-error" role="alert">
      <Icon name="alert-circle" />
      {children}
    </p>
  );
}
