import { useMemo } from "react";
import { Line } from "react-chartjs-2";
import type { Forecast, History, ProductRow } from "../../api/types";
import { ChartLegend, type LegendItem } from "../../components/ui/ChartLegend";
import { baseOptions, palette } from "../../lib/chart";
import { markersPlugin, type MarkerLine, type MarkerOptions } from "../../lib/chartMarkers";
import { formatNumber, formatShortDate } from "../../lib/format";
import { modeForStatus } from "../../lib/labels";
import { buildDemandSeries, meanOf, type DemandSeries } from "./demandSeries";

/** Days averaged for the chart's text summary. */
const SUMMARY_DAYS = 14;

function markers(series: DemandSeries, showRestock: boolean): MarkerOptions {
  const bands = series.pastStockouts.map((range) => ({ ...range, color: palette.stockout }));
  if (series.projectedStockout) bands.push({ ...series.projectedStockout, color: palette.stockout });
  const lines: MarkerLine[] = [{ at: series.todayIndex, color: palette.axis, label: "Today" }];
  if (showRestock && series.restockIndex !== null) {
    lines.push({ at: series.restockIndex, color: palette.green, label: "Restock" });
  }
  return { bands, lines };
}

function summary(series: DemandSeries): string {
  const future = series.todayIndex + 1;
  const past = meanOf(series.actual.slice(future - SUMMARY_DAYS, future), SUMMARY_DAYS);
  const radar = meanOf(series.radar.slice(future), SUMMARY_DAYS);
  const baseline = meanOf(series.baseline.slice(future), SUMMARY_DAYS);
  return (
    `Orders averaged ${formatNumber(past)} a day over the last ${SUMMARY_DAYS} days. ` +
    `k:inventory forecasts ${formatNumber(radar)} a day for the next ${SUMMARY_DAYS} days; ` +
    `a sales-only forecast expects ${formatNumber(baseline)}.`
  );
}

interface DemandChartProps {
  product: ProductRow;
  history: History;
  forecast: Forecast;
}

export function DemandChart({ product, history, forecast }: DemandChartProps) {
  const series = useMemo(
    () => buildDemandSeries(product, history, forecast),
    [product, history, forecast],
  );

  const data = {
    labels: series.dates.map(formatShortDate),
    datasets: [
      {
        label: "Actual orders",
        data: series.actual,
        borderColor: palette.ink,
        backgroundColor: palette.inkFill,
        fill: true,
        borderWidth: 2,
        pointRadius: 0,
        tension: 0.3,
      },
      {
        label: "k:inventory forecast",
        data: series.radar,
        borderColor: palette.radar,
        borderDash: [6, 4],
        borderWidth: 2,
        pointRadius: 0,
        tension: 0.3,
      },
      {
        label: "Sales-only forecast",
        data: series.baseline,
        borderColor: palette.baseline,
        borderDash: [2, 3],
        borderWidth: 2,
        pointRadius: 0,
        tension: 0.3,
      },
    ],
  };

  // The restock date only matters when stock runs out before it lands.
  const showRestock = modeForStatus(product.status) === "calm" || product.status === "sold_out";
  const marks = markers(series, showRestock);
  const options = baseOptions<"line">("Orders per day");
  options.plugins = { ...options.plugins, markers: marks };

  const legend: LegendItem[] = [
    { label: "Actual orders", color: palette.ink, kind: "box" },
    { label: "k:inventory forecast", color: palette.radar, kind: "dashed" },
    { label: "Sales-only forecast", color: palette.baseline, kind: "dotted" },
  ];
  if (marks.bands?.length) {
    legend.push({ label: "Out of stock", color: palette.stockoutSwatch, kind: "box" });
  }
  if (showRestock) legend.push({ label: "Earliest restock", color: palette.green, kind: "dashed" });
  const text = summary(series);

  return (
    <>
      <ChartLegend items={legend} />
      <div className="chart">
        <Line data={data} options={options} plugins={[markersPlugin]} role="img" aria-label={text}>
          <p>{text}</p>
        </Line>
      </div>
    </>
  );
}
