import { Link } from "react-router-dom";
import { categoryIcon } from "../../lib/labels";
import { Icon } from "./Icon";
import "./ProductThumb.css";

interface ProductThumbProps {
  category: string;
  imageUrl?: string | null;
  large?: boolean;
}

/** The product's image, or its category icon when it has none. */
export function ProductThumb({ category, imageUrl, large = false }: ProductThumbProps) {
  return (
    <span className={large ? "thumb thumb-lg" : "thumb"}>
      {imageUrl ? (
        <img src={imageUrl} alt="" loading="lazy" />
      ) : (
        <Icon name={categoryIcon(category)} />
      )}
    </span>
  );
}

interface ProductCellProps {
  sku: string;
  name: string;
  category?: string;
  imageUrl?: string | null;
}

/** Thumbnail, name and SKU, linking to the product page. */
export function ProductCell({ sku, name, category, imageUrl }: ProductCellProps) {
  return (
    <Link className="prod" to={`/products/${encodeURIComponent(sku)}`}>
      <ProductThumb category={category ?? ""} imageUrl={imageUrl} />
      <span>
        <span className="prod-name">{name}</span>
        <br />
        <span className="prod-sku">{category ? `${sku} · ${category}` : sku}</span>
      </span>
    </Link>
  );
}
