import { Bar } from "react-chartjs-2";
import type { Score } from "../../api/types";
import { ChartLegend } from "../../components/ui/ChartLegend";
import { baseOptions, palette } from "../../lib/chart";
import { formatPercent } from "../../lib/format";

/** k:inventory vs sales-only WMAPE for the whole store and each category. */
export function ErrorByCategoryChart({ scores }: { scores: Score[] }) {
  const options = baseOptions<"bar">("Forecast error (WMAPE)");
  options.scales = {
    ...options.scales,
    y: {
      ...options.scales?.y,
      ticks: { callback: (value) => formatPercent(Number(value), 0) },
    },
  };
  options.plugins = {
    ...options.plugins,
    tooltip: {
      callbacks: { label: (item) => `${item.dataset.label ?? ""}: ${formatPercent(item.parsed.y ?? 0)}` },
    },
  };

  const data = {
    labels: scores.map((s) => (s.group === "all" ? "All products" : s.group)),
    datasets: [
      { label: "k:inventory", data: scores.map((s) => s.radar), backgroundColor: palette.ink, borderRadius: 4 },
      {
        label: "Sales-only",
        data: scores.map((s) => s.baseline),
        backgroundColor: palette.baseline,
        borderRadius: 4,
      },
    ],
  };
  const text = scores
    .map((s) => `${s.group === "all" ? "All products" : s.group}: k:inventory ${formatPercent(s.radar)}, sales-only ${formatPercent(s.baseline)}`)
    .join("; ");

  return (
    <>
      <ChartLegend
        items={[
          { label: "k:inventory forecast", color: palette.ink, kind: "box" },
          { label: "Sales-only forecast", color: palette.baseline, kind: "box" },
        ]}
      />
      <div className="chart">
        <Bar data={data} options={options} role="img" aria-label={`Forecast error by category. ${text}.`}>
          <p>{text}</p>
        </Bar>
      </div>
    </>
  );
}
