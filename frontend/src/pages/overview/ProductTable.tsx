import { Link } from "react-router-dom";
import type { ProductRow } from "../../api/types";
import { ProductCell } from "../../components/ui/ProductThumb";
import { RunwayBar } from "../../components/ui/RunwayBar";
import { SortHeader } from "../../components/ui/SortHeader";
import { Tag } from "../../components/ui/Tag";
import { formatChange, formatCurrency, formatNumber, formatShortDate } from "../../lib/format";
import { statusMeta } from "../../lib/labels";
import { useSort, type Columns } from "../../lib/sort";
import "../../components/ui/Table.css";

/** Most urgent first when sorted by status from high to low. */
const STATUS_RANK: Record<string, number> = {
  sold_out: 4,
  short: 3,
  reorder: 2,
  overstock: 1,
  healthy: 0,
};

const COLUMNS = {
  product: (p) => p.name,
  status: (p) => STATUS_RANK[p.status] ?? 0,
  onHand: (p) => p.on_hand,
  demand: (p) => p.surge_ratio,
  runway: (p) => p.runway_days,
  restock: (p) => p.earliest_restock,
  stake: (p) => p.revenue_at_risk + p.excess_capital,
  action: (p) => p.next_action,
} satisfies Columns<ProductRow, string>;

/** k:inventory this far above or below the sales trend gets colored. */
const NOTABLE_CHANGE = 0.1;

function DemandChange({ ratio }: { ratio: number }) {
  const notable = Math.abs(ratio - 1) >= NOTABLE_CHANGE;
  const tone = !notable ? "muted" : ratio > 1 ? "up" : "down";
  return <span className={tone}>{formatChange(ratio)}</span>;
}

function AtStake({ product }: { product: ProductRow }) {
  if (product.revenue_at_risk > 0) {
    return <span className="alert-ink">{formatCurrency(product.revenue_at_risk)} at risk</span>;
  }
  if (product.excess_capital > 0) return <>{formatCurrency(product.excess_capital)} tied up</>;
  return <span className="muted">None</span>;
}

function Row({ product, first }: { product: ProductRow; first: boolean }) {
  const status = statusMeta(product.status);
  return (
    <tr data-tour={first ? "top-product" : undefined}>
      <td>
        <ProductCell
          sku={product.sku}
          name={product.name}
          category={product.category}
          imageUrl={product.image_url}
        />
      </td>
      <td>
        <Tag meta={status} />
      </td>
      <td className="r">{formatNumber(product.on_hand)}</td>
      <td className="r">
        <DemandChange ratio={product.surge_ratio} />
      </td>
      <td>
        <RunwayBar days={product.runway_days} tone={status.tone} />
      </td>
      <td className="nowrap">
        {formatShortDate(product.earliest_restock)}
        {product.gap_days > 0 && <div className="subtle">{product.gap_days}-day gap</div>}
      </td>
      <td className="r nowrap">
        <AtStake product={product} />
      </td>
      <td className="col-action">
        {product.next_action ? (
          <Link to={`/products/${encodeURIComponent(product.sku)}`}>{product.next_action}</Link>
        ) : (
          <span className="muted">No action</span>
        )}
      </td>
    </tr>
  );
}

export function ProductTable({ products }: { products: ProductRow[] }) {
  const { rows, sort } = useSort(products, COLUMNS);
  return (
    <div className="table-scroll">
      <table className="table">
        <caption className="sr-only">Products, ranked by revenue at stake unless sorted</caption>
        <thead>
          <tr>
            <SortHeader column="product" sort={sort}>
              Product
            </SortHeader>
            <SortHeader column="status" sort={sort}>
              Status
            </SortHeader>
            <SortHeader column="onHand" sort={sort} className="r">
              On hand
            </SortHeader>
            <SortHeader column="demand" sort={sort} className="r">
              Demand vs trend
            </SortHeader>
            <SortHeader column="runway" sort={sort}>
              Runway
            </SortHeader>
            <SortHeader column="restock" sort={sort}>
              Earliest restock
            </SortHeader>
            <SortHeader column="stake" sort={sort} className="r">
              At stake
            </SortHeader>
            <SortHeader column="action" sort={sort}>
              Recommended
            </SortHeader>
          </tr>
        </thead>
        <tbody>
          {rows.map((product, i) => (
            <Row key={product.sku} product={product} first={i === 0} />
          ))}
        </tbody>
      </table>
    </div>
  );
}
