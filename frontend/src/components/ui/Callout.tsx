import type { ReactNode } from "react";
import type { Tone } from "../../lib/labels";
import { Icon } from "./Icon";
import "./Callout.css";

interface CalloutProps {
  tone?: Tone;
  icon: string;
  title: string;
  children?: ReactNode;
  className?: string;
}

/** A highlighted sentence: bold headline followed by muted explanation. */
export function Callout({ tone = "idle", icon, title, children, className }: CalloutProps) {
  const classes = ["callout", tone !== "idle" && `callout-${tone}`, className]
    .filter(Boolean)
    .join(" ");
  return (
    <div className={classes}>
      <Icon name={icon} />
      <div className="callout-body">
        <strong>{title}</strong> {children && <span className="muted">{children}</span>}
      </div>
    </div>
  );
}
