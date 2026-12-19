import type { ProductDetail } from "../../api/types";
import { MetricCard } from "../../components/ui/MetricCard";
import { formatChange, formatCurrency, formatDays, formatNumber, formatShortDate } from "../../lib/format";
import { isSupplyRisk } from "../../lib/labels";
import { sumFirst } from "./explain";

const FORECAST_DAYS = 30;

/** Four KPI tiles framed for the product's situation: running out, or too much stock. */
export function ProductMetrics({ detail }: { detail: ProductDetail }) {
  const { product: p, forecast } = detail;
  const radar = sumFirst(forecast.radar, FORECAST_DAYS);
  const baseline = sumFirst(forecast.baseline, FORECAST_DAYS);
  const forecastTile = (
    <MetricCard
      label="30-day forecast"
      value={formatNumber(radar)}
      unit="units"
      delta={baseline > 0 ? `${formatChange(radar / baseline)} vs sales-only forecast` : undefined}
    />
  );

  if (isSupplyRisk(p.status) || p.status === "reorder") {
    const soldOut = p.status === "sold_out";
    return (
      <div className="grid g-4 section" data-tour="product-metrics">
        {soldOut ? (
          <MetricCard
            label="Demand lost, last 30 days"
            value={formatNumber(p.lost_units_30d)}
            unit="units"
            alert
            delta={`Back in stock ${formatShortDate(p.earliest_restock)} at the earliest`}
          />
        ) : (
          <MetricCard
            label="Days to stockout"
            value={formatDays(p.runway_days)}
            alert={isSupplyRisk(p.status)}
            delta={p.stockout_date ? `Sells out ${formatShortDate(p.stockout_date)}` : undefined}
          />
        )}
        <MetricCard
          label="On hand"
          value={formatNumber(p.on_hand)}
          unit="units"
          delta={p.reorder_units > 0 ? `Reorder ${formatNumber(p.reorder_units)} units` : "No reorder suggested"}
        />
        {forecastTile}
        <MetricCard
          label="Demand at risk"
          value={formatCurrency(p.revenue_at_risk)}
          delta={`${formatNumber(p.units_short)} units of demand before the restock`}
        />
      </div>
    );
  }

  return (
    <div className="grid g-4 section" data-tour="product-metrics">
      <MetricCard label="On hand" value={formatNumber(p.on_hand)} unit="units" />
      <MetricCard label="Days of stock" value={formatDays(p.runway_days)} delta="At forecast demand" />
      {forecastTile}
      <MetricCard
        label="Excess stock"
        value={formatNumber(p.excess_units)}
        unit="units"
        delta={`${formatCurrency(p.excess_capital)} tied up at cost`}
      />
    </div>
  );
}
