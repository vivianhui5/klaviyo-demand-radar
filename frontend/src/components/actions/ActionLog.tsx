import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import type { Action, ActivityEntry, ProductRow } from "../../api/types";
import { formatDateTime } from "../../lib/format";
import { kindLabel, runStatusMeta } from "../../lib/labels";
import { describeStep } from "../../lib/steps";
import { Button } from "../ui/Button";
import { Icon } from "../ui/Icon";
import { ProductThumb } from "../ui/ProductThumb";
import { EmptyState } from "../ui/QueryState";
import { Tag } from "../ui/Tag";
import "./ActionLog.css";

interface RowProps {
  product?: ProductRow;
  sku: string;
  what: string;
  detail?: ReactNode;
  links?: ReactNode;
  side: ReactNode;
}

function LogRow({ product, sku, what, detail, links, side }: RowProps) {
  return (
    <li className="log-row">
      <ProductThumb category={product?.category ?? ""} imageUrl={product?.image_url} />
      <div>
        <div className="log-what">{what}</div>
        <div className="log-detail">
          <Link to={`/products/${encodeURIComponent(sku)}`}>{product?.name ?? sku}</Link>
          {detail && <> · {detail}</>}
        </div>
      </div>
      <div className="log-links">{links}</div>
      <div className="log-side">{side}</div>
    </li>
  );
}

/** Links into Klaviyo for the lists and flows a run created. */
function KlaviyoLinks({ entry }: { entry: ActivityEntry }) {
  const links = entry.steps.map((step) => describeStep(step).link).filter((l) => l !== undefined);
  return (
    <>
      {links.map((link) => (
        <a key={link.href} href={link.href} target="_blank" rel="noreferrer">
          <Icon name="external-link" /> {link.label}
        </a>
      ))}
    </>
  );
}

export function LogEmpty({ title, children }: { title: string; children: ReactNode }) {
  return (
    <EmptyState icon="history" title={title}>
      {children}
    </EmptyState>
  );
}

const headline = (a: Action) => a.brief?.headline ?? a.title;

interface ListProps {
  actions: Action[];
  products: Map<string, ProductRow>;
  busy: boolean;
}

/** Previewed suggestions: nothing changed yet, so each can be run or skipped. */
export function PreviewedList({
  actions,
  products,
  busy,
  liveEnabled,
  onRun,
  onSkip,
}: ListProps & {
  liveEnabled: boolean;
  onRun: (actions: Action[], dryRun: boolean) => void;
  onSkip: (action: Action, skip: boolean) => void;
}) {
  return (
    <ul className="log-list">
      {actions.map((a) => (
        <LogRow
          key={a.key}
          sku={a.sku}
          product={products.get(a.sku)}
          what={headline(a)}
          detail={a.brief?.email_subject && `Email: “${a.brief.email_subject}”`}
          links={<Tag meta={runStatusMeta("succeeded", true)} />}
          side={
            <>
              <Button
                size="sm"
                variant="ghost"
                disabled={busy}
                onClick={() => {
                  onSkip(a, true);
                }}
              >
                Skip
              </Button>
              {liveEnabled ? (
                <Button
                  size="sm"
                  variant="primary"
                  disabled={busy}
                  aria-label={`Run in Klaviyo: ${headline(a)}`}
                  onClick={() => {
                    onRun([a], false);
                  }}
                >
                  Run now
                </Button>
              ) : (
                <Button
                  size="sm"
                  icon="eye"
                  disabled={busy}
                  onClick={() => {
                    onRun([a], true);
                  }}
                >
                  Preview again
                </Button>
              )}
            </>
          }
        />
      ))}
    </ul>
  );
}

/** Live runs, newest first, with links to what they made in Klaviyo. */
export function DoneList({
  runs,
  products,
}: {
  runs: ActivityEntry[];
  products: Map<string, ProductRow>;
}) {
  return (
    <ul className="log-list">
      {runs.map((entry) => (
        <LogRow
          key={entry.id}
          sku={entry.sku}
          product={products.get(entry.sku)}
          what={kindLabel(entry.kind)}
          detail={
            entry.error ? (
              <span className="alert-ink">{entry.error}</span>
            ) : (
              `${entry.steps.length} ${entry.steps.length === 1 ? "change" : "changes"} in Klaviyo`
            )
          }
          links={<KlaviyoLinks entry={entry} />}
          side={
            <>
              <span className="subtle">{formatDateTime(entry.created_at)}</span>
              <Tag meta={runStatusMeta(entry.status, entry.dry_run)} />
            </>
          }
        />
      ))}
    </ul>
  );
}

/** Suggestions set aside, each with Restore. */
export function SkippedList({
  actions,
  products,
  busy,
  onSkip,
}: ListProps & { onSkip: (action: Action, skip: boolean) => void }) {
  return (
    <ul className="log-list">
      {actions.map((a) => (
        <LogRow
          key={a.key}
          sku={a.sku}
          product={products.get(a.sku)}
          what={headline(a)}
          detail="Skipped. It stays out of To review until you restore it"
          side={
            <>
              {a.skipped_at && <span className="subtle">{formatDateTime(a.skipped_at)}</span>}
              <Button
                size="sm"
                disabled={busy}
                onClick={() => {
                  onSkip(a, false);
                }}
              >
                Restore
              </Button>
            </>
          }
        />
      ))}
    </ul>
  );
}
