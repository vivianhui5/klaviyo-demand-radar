import { Link } from "react-router-dom";
import type { Action, ProductRow } from "../../api/types";
import type { ProductGroup } from "../../lib/actionState";
import { formatCurrency } from "../../lib/format";
import { Button } from "../ui/Button";
import { ProductThumb } from "../ui/ProductThumb";
import { ActionCard, StockPill } from "./ActionCard";

interface ProductActionsProps {
  group: ProductGroup;
  product?: ProductRow;
  liveEnabled: boolean;
  busy: boolean;
  onRun: (actions: Action[], dryRun: boolean) => void;
  onSkip: (action: Action, skip: boolean) => void;
  /** Anchor for the guided tour's spotlight. */
  tour?: string;
}

/**
 * One product and the stack of Klaviyo actions suggested for it: the product's
 * situation once at the top, then each action as a compact row.
 */
export function ProductActions({
  group,
  product,
  liveEnabled,
  busy,
  onRun,
  onSkip,
  tour,
}: ProductActionsProps) {
  const name = product?.name ?? group.sku;
  const count = group.actions.length;
  return (
    <section className="product-actions" aria-label={name} data-tour={tour}>
      <header className="pa-head">
        <ProductThumb category={product?.category ?? ""} imageUrl={product?.image_url} />
        <div className="pa-title">
          <h3>
            <Link to={`/products/${encodeURIComponent(group.sku)}`}>{name}</Link>
          </h3>
          <div className="pa-meta">
            <StockPill product={product} />
            <span>
              {count} {count === 1 ? "action" : "actions"}
            </span>
          </div>
        </div>
        <div className="ac-value">
          {group.expectedRevenue > 0 ? (
            <>
              <b>≈ {formatCurrency(group.expectedRevenue)}</b>
              <span>expected sales</span>
            </>
          ) : (
            <span>Protects sales</span>
          )}
        </div>
        {count > 1 && (
          <Button
            size="sm"
            icon="eye"
            disabled={busy}
            aria-label={`Preview all ${count} actions for ${name}`}
            onClick={() => {
              onRun(group.actions, true);
            }}
          >
            Preview all
          </Button>
        )}
      </header>
      <div className="pa-stack">
        {group.actions.map((action, i) => (
          <ActionCard
            key={action.key}
            action={action}
            product={product}
            liveEnabled={liveEnabled}
            busy={busy}
            onRun={onRun}
            onSkip={onSkip}
            tourAnchors={!!tour && i === 0}
            compact
          />
        ))}
      </div>
    </section>
  );
}
