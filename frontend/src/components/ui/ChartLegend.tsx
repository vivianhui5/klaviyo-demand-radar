import "./ChartLegend.css";

export interface LegendItem {
  label: string;
  color: string;
  /** "box" for areas and bars, "dashed"/"dotted" for lines. */
  kind: "box" | "dashed" | "dotted";
}

/** An HTML legend in the mockup style; Chart.js's own legend is turned off. */
export function ChartLegend({ items }: { items: LegendItem[] }) {
  return (
    <ul className="legend">
      {items.map((item) => (
        <li key={item.label}>
          {item.kind === "box" ? (
            <span className="sw" style={{ background: item.color }} />
          ) : (
            <span
              className={item.kind === "dotted" ? "sw-line sw-dotted" : "sw-line"}
              style={{ borderColor: item.color }}
            />
          )}
          {item.label}
        </li>
      ))}
    </ul>
  );
}
