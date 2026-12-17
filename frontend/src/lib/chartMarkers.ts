/**
 * A small Chart.js plugin that shades index ranges (stockouts) and draws
 * labelled vertical lines (today, restock) on a category x-axis. Configure it
 * per chart through `options.plugins.markers`.
 */
import type { ChartType, Plugin } from "chart.js";
import { FONT_FAMILY } from "./chart";

interface MarkerBand {
  from: number;
  to: number;
  color: string;
}

export interface MarkerLine {
  at: number;
  color: string;
  label: string;
}

export interface MarkerOptions {
  bands?: MarkerBand[];
  lines?: MarkerLine[];
}

declare module "chart.js" {
  // Declaration merging must repeat Chart.js's type parameter.
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  interface PluginOptionsByType<TType extends ChartType> {
    markers?: MarkerOptions;
  }
}

export const markersPlugin: Plugin<"line"> = {
  id: "markers",
  beforeDatasetsDraw(chart, _args, options: MarkerOptions) {
    const { ctx, chartArea: area, scales } = chart;
    const x = scales.x;
    if (!x) return;
    const half = (x.getPixelForValue(1) - x.getPixelForValue(0)) / 2;

    ctx.save();
    for (const band of options.bands ?? []) {
      const left = Math.max(area.left, x.getPixelForValue(band.from) - half);
      const right = Math.min(area.right, x.getPixelForValue(band.to) + half);
      ctx.fillStyle = band.color;
      ctx.fillRect(left, area.top, right - left, area.bottom - area.top);
    }
    ctx.font = `500 11px ${FONT_FAMILY}`;
    ctx.textBaseline = "top";
    for (const line of options.lines ?? []) {
      const px = x.getPixelForValue(line.at);
      ctx.strokeStyle = line.color;
      ctx.setLineDash([4, 3]);
      ctx.beginPath();
      ctx.moveTo(px, area.top);
      ctx.lineTo(px, area.bottom);
      ctx.stroke();
      ctx.fillStyle = line.color;
      ctx.textAlign = px > area.right - 60 ? "right" : "left";
      ctx.fillText(line.label, px + (ctx.textAlign === "left" ? 4 : -4), area.top + 2);
    }
    ctx.restore();
  },
};
