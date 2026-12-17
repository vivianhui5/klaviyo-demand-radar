import { Link } from "react-router-dom";
import { categoryIcon } from "../../lib/labels";
import { Icon } from "./Icon";
import "./ProductThumb.css";

export function ProductThumb({ category, large = false }: { category: string; large?: boolean }) {
  return (
    <span className={large ? "thumb thumb-lg" : "thumb"}>
      <Icon name={categoryIcon(category)} />
    </span>
  );
}

interface ProductCellProps {
  sku: string;
  name: string;
  category?: string;
}

/** Thumbnail, name and SKU, linking to the product page. */
export function ProductCell({ sku, name, category }: ProductCellProps) {
  return (
    <Link className="prod" to={`/products/${encodeURIComponent(sku)}`}>
      <ProductThumb category={category ?? ""} />
      <span>
        <span className="prod-name">{name}</span>
        <br />
        <span className="prod-sku">{category ? `${sku} · ${category}` : sku}</span>
      </span>
    </Link>
  );
}
