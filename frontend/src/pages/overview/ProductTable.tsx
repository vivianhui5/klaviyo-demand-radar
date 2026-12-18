import { Link } from "react-router-dom";
import type { ProductRow } from "../../api/types";
import { ProductCell } from "../../components/ui/ProductThumb";
import { RunwayBar } from "../../components/ui/RunwayBar";
import { Tag } from "../../components/ui/Tag";
import { formatChange, formatCurrency, formatNumber, formatShortDate } from "../../lib/format";
import { statusMeta } from "../../lib/labels";
import "../../components/ui/Table.css";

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

function Row({ product }: { product: ProductRow }) {
  const status = statusMeta(product.status);
  return (
    <tr>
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
  return (
    <div className="table-scroll">
      <table className="table">
        <caption className="sr-only">Products ranked by revenue at stake</caption>
        <thead>
          <tr>
            <th scope="col">Product</th>
            <th scope="col">Status</th>
            <th scope="col" className="r">
              On hand
            </th>
            <th scope="col" className="r">
              Demand vs trend
            </th>
            <th scope="col">Runway</th>
            <th scope="col">Earliest restock</th>
            <th scope="col" className="r">
              At stake
            </th>
            <th scope="col">Recommended</th>
          </tr>
        </thead>
        <tbody>
          {products.map((product) => (
            <Row key={product.sku} product={product} />
          ))}
        </tbody>
      </table>
    </div>
  );
}
