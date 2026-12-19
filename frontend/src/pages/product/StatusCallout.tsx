import type { ProductRow } from "../../api/types";
import { Callout } from "../../components/ui/Callout";
import { formatCurrency, formatDays, formatNumber, formatShortDate } from "../../lib/format";

/** One sentence on what the status means for this product and what to do. */
export function StatusCallout({ product: p }: { product: ProductRow }) {
  const restock = formatShortDate(p.earliest_restock);
  switch (p.status) {
    case "sold_out":
      return (
        <Callout tone="bad" icon="circle-x" title={`Sold out until ${restock}.`} className="section"
          tour="status-banner">
          {formatNumber(p.lost_units_30d)} units of demand went unfilled in the last 30 days.
          Recover mode turns waitlist signups into pre-orders and points shoppers to alternatives.
        </Callout>
      );
    case "short":
      return (
        <Callout
          tone="bad"
          icon="alert-triangle"
          title={`Demand will outrun stock in ${formatDays(p.runway_days)}.`}
          className="section"
          tour="status-banner"
        >
          The earliest restock lands {restock}, {formatDays(p.gap_days)} after sellout, so promoting
          this item now spends money on sales you can't fill. Calm mode is recommended.
        </Callout>
      );
    case "reorder":
      return (
        <Callout tone="warn" icon="clock" title="Reorder now to stay in stock." className="section"
          tour="status-banner">
          Stock lasts {formatDays(p.runway_days)} and a reorder placed today lands {restock}.
          Ordering {formatNumber(p.reorder_units)} units covers demand until the next review.
        </Callout>
      );
    case "overstock":
      return (
        <Callout
          tone="info"
          icon="info-circle"
          title={`${formatNumber(p.on_hand)} units will last ${formatDays(p.runway_days).toLowerCase()} at forecast demand.`}
          className="section"
          tour="status-banner"
        >
          About {formatNumber(p.excess_units)} units ({formatCurrency(p.excess_capital)} at cost) are
          more than demand needs. Boost mode targets shoppers who showed interest instead of
          discounting for everyone.
        </Callout>
      );
    default:
      return (
        <Callout tone="ok" icon="circle-check" title="Stock matches demand." className="section"
          tour="status-banner">
          Nothing to do: on-hand stock covers the forecast until the next restock.
        </Callout>
      );
  }
}
