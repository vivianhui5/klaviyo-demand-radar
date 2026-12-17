import { Bar } from "react-chartjs-2";
import { baseOptions, palette } from "../../lib/chart";
import { signalLabel } from "../../lib/labels";

/** How many days each Klaviyo signal moves before orders, longest first. */
export function SignalLeadChart({ leads }: { leads: Record<string, number> }) {
  const sorted = Object.entries(leads).sort(([, a], [, b]) => b - a);
  const options = baseOptions<"bar">("");
  options.indexAxis = "y";
  options.scales = {
    x: {
      beginAtZero: true,
      grid: { color: palette.grid },
      border: { display: false },
      title: { display: true, text: "Days ahead of orders" },
    },
    y: { grid: { display: false }, ticks: { color: palette.ink } },
  };

  const data = {
    labels: sorted.map(([signal]) => signalLabel(signal)),
    datasets: [
      { label: "Lead (days)", data: sorted.map(([, days]) => days), backgroundColor: palette.ink, borderRadius: 4, barThickness: 18 },
    ],
  };
  const text = sorted.map(([signal, days]) => `${signalLabel(signal)} ${days} days`).join(", ");

  return (
    <div className="chart">
      <Bar data={data} options={options} role="img" aria-label={`Median lead time by signal: ${text}.`}>
        <p>{text}</p>
      </Bar>
    </div>
  );
}
