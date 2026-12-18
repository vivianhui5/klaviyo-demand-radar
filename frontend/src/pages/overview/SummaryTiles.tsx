import type { Summary } from "../../api/types";
import { MetricCard } from "../../components/ui/MetricCard";
import { formatCurrency, formatNumber } from "../../lib/format";

export function SummaryTiles({ summary }: { summary: Summary }) {
  const atRisk = summary.short + summary.sold_out;
  return (
    <div className="grid g-4 section" data-tour="summary">
      <MetricCard
        icon="alert-triangle"
        label="Supply short"
        value={formatNumber(atRisk)}
        unit={atRisk === 1 ? "product" : "products"}
        alert={atRisk > 0}
        delta={`${formatCurrency(summary.revenue_at_risk)} of demand at risk`}
      />
      <MetricCard
        icon="stack-2"
        label="Overstocked"
        value={formatNumber(summary.overstock)}
        unit={summary.overstock === 1 ? "product" : "products"}
        delta={`${formatCurrency(summary.excess_capital)} tied up in slow stock`}
      />
      <MetricCard
        icon="bolt"
        label="Revenue planned actions can shape"
        value={formatCurrency(summary.recoverable_revenue)}
        delta="Expected from substitutes, pre-orders and boosts"
      />
      <MetricCard
        icon="clock-x"
        label="Demand lost while sold out"
        value={formatNumber(summary.lost_units_30d)}
        unit="units"
        delta="Last 30 days, rebuilt from waitlist signups"
      />
    </div>
  );
}
