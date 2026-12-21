import { useId, useState } from "react";
import { Link } from "react-router-dom";
import type { Action, ProductRow } from "../../api/types";
import { formatCurrency, formatNumber } from "../../lib/format";
import { runStatusMeta } from "../../lib/labels";
import { Button } from "../ui/Button";
import { Icon } from "../ui/Icon";
import { ProductThumb } from "../ui/ProductThumb";
import { Tag } from "../ui/Tag";
import "./ActionCard.css";

interface ActionCardProps {
  action: Action;
  product?: ProductRow;
  liveEnabled: boolean;
  busy: boolean;
  onRun: (actions: Action[], dryRun: boolean) => void;
  /** Offer Skip. Left out where suggestions can't be set aside (the product page). */
  onSkip?: (action: Action, skip: boolean) => void;
  /** Anchor the guided tour's spotlight on this card's toggle, details and Preview button. */
  tourAnchors?: boolean;
  /** Under its product (a product's stack, or the product page): leave the product out. */
  compact?: boolean;
}

/** The product's stock situation as a short pill. */
export function StockPill({ product }: { product?: ProductRow }) {
  if (!product) return null;
  const days = product.runway_days;
  if (product.status === "sold_out")
    return (
      <span className="stock-pill stock-out">
        <Icon name="circle-x" />
        Sold out
      </span>
    );
  if ((product.status === "short" || product.status === "reorder") && days !== null)
    return (
      <span className="stock-pill stock-low">
        <Icon name="alert-triangle" />
        Sells out in ~{Math.max(Math.round(days), 0)} days
      </span>
    );
  if (product.status === "overstock")
    return (
      <span className="stock-pill stock-high">
        <Icon name="stack-2" />
        {formatNumber(product.excess_units)} more than needed
      </span>
    );
  return null;
}

/**
 * One suggestion, collapsed to a single row: the product, what to do, what it
 * should bring in, and the run buttons. Opening it shows why, each step in
 * Klaviyo and the objects it creates.
 */
export function ActionCard({
  action,
  product,
  liveEnabled,
  busy,
  onRun,
  onSkip,
  tourAnchors = false,
  compact = false,
}: ActionCardProps) {
  const brief = action.brief;
  const name = product?.name ?? action.sku;
  const headline = brief?.headline ?? action.title;
  const [open, setOpen] = useState(false);
  const detailsId = useId();
  return (
    <article
      className={["action-card", open && "is-open", compact && "is-compact"]
        .filter(Boolean)
        .join(" ")}
      aria-label={headline}
    >
      <div className="ac-top">
        <button
          type="button"
          className="ac-toggle"
          data-tour={tourAnchors ? "action-toggle" : undefined}
          aria-expanded={open}
          aria-controls={detailsId}
          aria-label={`${open ? "Hide" : "Show"} details: ${headline}`}
          onClick={() => {
            setOpen(!open);
          }}
        >
          <Icon name="chevron-right" />
        </button>
        {!compact && (
          <ProductThumb category={product?.category ?? ""} imageUrl={product?.image_url} />
        )}
        <div className="ac-summary">
          {!compact && (
            <div className="ac-kicker">
              <Link to={`/products/${encodeURIComponent(action.sku)}`}>{name}</Link>
              <StockPill product={product} />
            </div>
          )}
          <h3 className="ac-headline">
            <button
              type="button"
              className="ac-headline-btn"
              aria-expanded={open}
              aria-controls={detailsId}
              onClick={() => {
                setOpen(!open);
              }}
            >
              {headline}
            </button>
          </h3>
          {/* A preview changed nothing, so only a real run's outcome (e.g. failed) is shown. */}
          {action.last_status && action.last_status !== "dry_run" && (
            <div className="ac-status">
              <Tag meta={runStatusMeta(action.last_status)} />
            </div>
          )}
        </div>
        <div className="ac-value">
          {action.expected_revenue > 0 ? (
            <>
              <b>≈ {formatCurrency(action.expected_revenue)}</b>
              <span>expected sales</span>
            </>
          ) : (
            <span>Protects sales</span>
          )}
        </div>
        <div className="ac-buttons">
          {onSkip && (
            <Button
              size="sm"
              variant="ghost"
              disabled={busy}
              aria-label={`Skip: ${headline}`}
              onClick={() => {
                onSkip(action, true);
              }}
            >
              Skip
            </Button>
          )}
          <Button
            size="sm"
            icon="eye"
            disabled={busy}
            aria-label={`Preview: ${headline}`}
            data-tour={tourAnchors ? "action-preview" : undefined}
            onClick={() => {
              onRun([action], true);
            }}
          >
            Preview
          </Button>
          {liveEnabled && (
            <Button
              size="sm"
              variant="primary"
              icon="player-play"
              disabled={busy}
              aria-label={`Run in Klaviyo: ${headline}`}
              onClick={() => {
                onRun([action], false);
              }}
            >
              Run
            </Button>
          )}
        </div>
      </div>
      <div
        id={detailsId}
        className="ac-details"
        hidden={!open}
        data-tour={tourAnchors ? "action-details" : undefined}
      >
        <div className="ac-cols">
          <section className="ac-col">
            <h4>
              <Icon name="help-circle" />
              Why
            </h4>
            <p>{brief?.why ?? action.rationale}</p>
          </section>
          <section className="ac-col">
            <h4>
              <Icon name="list-check" />
              What happens
            </h4>
            {brief && brief.steps.length > 0 ? (
              <ol className="ac-steps">
                {brief.steps.map((step, i) => (
                  <li key={step}>
                    <span aria-hidden="true">{i + 1}</span>
                    {step}
                  </li>
                ))}
              </ol>
            ) : (
              <p>{action.title}</p>
            )}
            {brief?.email_subject && (
              <div className="ac-email">
                <Icon name="mail" />
                <span>
                  <b>“{brief.email_subject}”</b> · draft email, you turn it on in Klaviyo
                </span>
              </div>
            )}
          </section>
          <section className="ac-col">
            <h4>
              <Icon name="coin" />
              Expected
            </h4>
            {action.expected_revenue > 0 ? (
              <>
                <div className="ac-big">≈ {formatCurrency(action.expected_revenue)}</div>
                <p>in sales, about {formatNumber(action.expected_units)} units</p>
              </>
            ) : (
              <p>No direct sales. It protects the ones you have.</p>
            )}
          </section>
        </div>
        {brief && brief.creates.length > 0 && (
          <div className="ac-foot">
            Changes in Klaviyo:
            {brief.creates.map((object) => (
              <span key={object} className="kbadge">
                {object}
              </span>
            ))}
          </div>
        )}
      </div>
    </article>
  );
}
