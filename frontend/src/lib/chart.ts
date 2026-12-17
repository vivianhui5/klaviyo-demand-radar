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

/** The system font stack, as in tokens.css (Klaviyo's app uses the system font). */
export const FONT_FAMILY =
  '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif';

Chart.register(BarElement, CategoryScale, Filler, LinearScale, LineElement, PointElement, Tooltip);
Chart.defaults.font.family = FONT_FAMILY;
Chart.defaults.color = "#8b8b90";

export const palette = {
  ink: "#1e1e21",
  inkFill: "rgba(30, 30, 33, 0.06)",
  grid: "#ededef",
  axis: "#8b8b90",
  radar: "#2f6fb7",
  baseline: "#a6a6ab",
  blue: "#2f6fb7",
  green: "#3d7a1a",
  stockout: "rgba(192, 38, 45, 0.07)",
  stockoutSwatch: "rgba(192, 38, 45, 0.2)",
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
