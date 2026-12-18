import { Bar } from "react-chartjs-2";
import type { Score } from "../../api/types";
import { ChartLegend } from "../../components/ui/ChartLegend";
import { baseOptions, palette } from "../../lib/chart";
import { formatPercent } from "../../lib/format";

const groupLabel = (s: Score) => (s.group === "all" ? "All products" : s.group);

function describe(s: Score): string {
  const change = s.improvement >= 0 ? "less" : "more";
  return (
    `${groupLabel(s)}: ${formatPercent(Math.abs(s.improvement), 0)} ${change} error than sales-only ` +
    `(${formatPercent(s.radar)} vs ${formatPercent(s.baseline)})`
  );
}

/** How much less forecast error k:inventory makes than a sales-only forecast, by category. */
export function ImprovementChart({ scores }: { scores: Score[] }) {
  const options = baseOptions<"bar">("Error reduction vs sales-only");
  options.scales = {
    ...options.scales,
    x: { ...options.scales?.x, ticks: { autoSkip: false } },
    y: {
      ...options.scales?.y,
      beginAtZero: true,
      ticks: { callback: (value) => formatPercent(Number(value), 0) },
    },
  };
  options.plugins = {
    ...options.plugins,
    tooltip: {
      callbacks: {
        label: (item) => {
          const score = scores[item.dataIndex];
          return score ? describe(score) : "";
        },
      },
    },
  };

  const data = {
    labels: scores.map(groupLabel),
    datasets: [
      {
        label: "Error reduction",
        data: scores.map((s) => s.improvement),
        backgroundColor: scores.map((s) =>
          s.improvement >= 0 ? palette.radar : palette.worse,
        ),
        borderRadius: 4,
      },
    ],
  };
  const text = scores.map(describe).join("; ");
  const anyWorse = scores.some((s) => s.improvement < 0);

  return (
    <>
      <ChartLegend
        items={[
          {
            label: "Less error than sales-only",
            color: palette.radar,
            kind: "box",
          },
          ...(anyWorse
            ? [
                {
                  label: "More error",
                  color: palette.worse,
                  kind: "box" as const,
                },
              ]
            : []),
        ]}
      />
      <div className="chart">
        <Bar
          data={data}
          options={options}
          role="img"
          aria-label={`Error reduction by category. ${text}.`}
        >
          <p>{text}</p>
        </Bar>
      </div>
    </>
  );
}
