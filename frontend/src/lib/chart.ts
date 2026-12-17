/**
 * Chart.js setup shared by every chart: registers only the pieces the app
 * uses (keeps the bundle small) and holds the palette, since canvas cannot
 * read CSS variables. Colors match src/styles/tokens.css.
 */
import {
  BarElement,
  CategoryScale,
  Chart,
  Filler,
  LinearScale,
  LineElement,
  PointElement,
  Tooltip,
  type ChartOptions,
  type ChartType,
} from "chart.js";

Chart.register(BarElement, CategoryScale, Filler, LinearScale, LineElement, PointElement, Tooltip);
Chart.defaults.font.family = '"Instrument Sans", "Helvetica Neue", Arial, sans-serif';
Chart.defaults.color = "#8a8784";

export const palette = {
  ink: "#1d1e20",
  inkFill: "rgba(29, 30, 32, 0.06)",
  grid: "#ecebe8",
  axis: "#8a8784",
  radar: "#ff4b33",
  baseline: "#a3a09c",
  blue: "#155fea",
  green: "#1f9d55",
  stockout: "rgba(180, 35, 24, 0.08)",
  stockoutSwatch: "rgba(180, 35, 24, 0.22)",
} as const;

/** Axis styling from the mockups: no vertical grid, quiet ticks. */
export function baseOptions<T extends ChartType>(yTitle: string): ChartOptions<T> {
  return {
    responsive: true,
    maintainAspectRatio: false,
    interaction: { mode: "index", intersect: false },
    plugins: { legend: { display: false } },
    scales: {
      x: { grid: { display: false }, ticks: { maxRotation: 0, autoSkipPadding: 16 } },
      y: {
        beginAtZero: true,
        grid: { color: palette.grid },
        border: { display: false },
        title: { display: yTitle !== "", text: yTitle },
      },
    },
  } as ChartOptions<T>;
}
