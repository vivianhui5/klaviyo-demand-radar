import type { ReactNode } from "react";
import { Icon } from "./Icon";
import "./Card.css";
import "./MetricCard.css";

interface MetricCardProps {
  label: string;
  value: ReactNode;
  unit?: string;
  delta?: ReactNode;
  icon?: string;
  alert?: boolean;
}

/** A KPI tile: label, big number, one line of context. */
export function MetricCard({ label, value, unit, delta, icon, alert = false }: MetricCardProps) {
  return (
    <div className="card metric">
      <p className="metric-label">
        {icon && <Icon name={icon} className={alert ? "alert-ink" : undefined} />}
        {label}
      </p>
      <p className={alert ? "metric-value alert-ink" : "metric-value"}>
        {value}
        {unit && <span className="metric-unit">{unit}</span>}
      </p>
      {delta && <div className="metric-delta">{delta}</div>}
    </div>
  );
}
