import type { ReactNode } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  useActions,
  useActivity,
  useLiveEnabled,
  useOverview,
  useSkipActions,
} from "../../api/hooks";
import type { Action, ActivityEntry, ProductRow } from "../../api/types";
import { RunResultDrawer } from "../../components/actions/RunResultDrawer";
import { useActionRunner } from "../../components/actions/useActionRunner";
import { PageHeader } from "../../components/layout/PageHeader";
import { Button } from "../../components/ui/Button";
import { Card } from "../../components/ui/Card";
import { Icon } from "../../components/ui/Icon";
import { ProductThumb } from "../../components/ui/ProductThumb";
import { EmptyState, QueryState } from "../../components/ui/QueryState";
import { Tabs } from "../../components/ui/Tabs";
import { Tag } from "../../components/ui/Tag";
import { byState } from "../../lib/actionState";
import { formatDateTime } from "../../lib/format";
import { kindLabel, runStatusMeta } from "../../lib/labels";
import { describeStep } from "../../lib/steps";
import "./ActivityPage.css";

const TABS = ["previewed", "done", "skipped"] as const;
type Tab = (typeof TABS)[number];

function isTab(value: string | null): value is Tab {
  return TABS.includes(value as Tab);
}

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
  if (links.length === 0) return null;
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

function Empty({ tab }: { tab: Tab }) {
  const text: Record<Tab, [string, string]> = {
    previewed: ["Nothing previewed", "Preview a suggestion on the Actions page and it waits here."],
    done: ["Nothing run yet", "Actions you run in Klaviyo show up here with links to what they made."],
    skipped: ["Nothing skipped", "Suggestions you set aside show up here, ready to restore."],
  };
  const [title, body] = text[tab];
  return (
    <EmptyState icon="history" title={title}>
      {body} <Link to="/actions">Go to Actions</Link>
    </EmptyState>
  );
}

export function ActivityPage() {
  const [params, setParams] = useSearchParams();
  const tab: Tab = isTab(params.get("tab")) ? (params.get("tab") as Tab) : "previewed";
  const actions = useActions();
  const activity = useActivity();
  const liveEnabled = useLiveEnabled();
  const runner = useActionRunner();
  const skip = useSkipActions();
  const products = new Map<string, ProductRow>(
    (useOverview().data?.products ?? []).map((p) => [p.sku, p]),
  );
  const groups = byState(actions.data ?? []);
  const runs = (activity.data ?? []).filter((entry) => !entry.dry_run);
  const busy = runner.busy || skip.isPending;
  const headline = (a: Action) => a.brief?.headline ?? a.title;

  return (
    <>
      <PageHeader
        title="Actions log"
        description="Everything you've previewed, run or set aside, and where it lives in Klaviyo."
      />
      <Tabs
        label="Actions by state"
        value={tab}
        onChange={(id) => {
          setParams({ tab: id }, { replace: true });
        }}
        options={[
          { id: "previewed", label: "Previewed", count: groups.previewed.length },
          { id: "done", label: "Done", count: runs.length },
          { id: "skipped", label: "Skipped", count: groups.skipped.length },
        ]}
      />
      {tab === "previewed" && (
        <p className="log-note">
          <Icon name="info-circle" /> A preview changes nothing in Klaviyo. Each row says what Run
          would do.
        </p>
      )}
      <Card>
        {tab === "done" ? (
          <QueryState query={activity}>{() => content()}</QueryState>
        ) : (
          <QueryState query={actions}>{() => content()}</QueryState>
        )}
      </Card>
      <RunResultDrawer {...runner.drawer} />
    </>
  );

  function content() {
    if (tab === "previewed") {
      if (groups.previewed.length === 0) return <Empty tab={tab} />;
      return (
        <ul className="log-list">
          {groups.previewed.map((a) => (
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
                      skip.mutate({ keys: [a.key], skip: true });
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
                        runner.run([a], false);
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
                        runner.run([a], true);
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
    if (tab === "done") {
      if (runs.length === 0) return <Empty tab={tab} />;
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
    if (groups.skipped.length === 0) return <Empty tab={tab} />;
    return (
      <ul className="log-list">
        {groups.skipped.map((a) => (
          <LogRow
            key={a.key}
            sku={a.sku}
            product={products.get(a.sku)}
            what={headline(a)}
            detail="Skipped. It stays out of Actions until you restore it"
            side={
              <>
                {a.skipped_at && (
                  <span className="subtle">{formatDateTime(a.skipped_at)}</span>
                )}
                <Button
                  size="sm"
                  disabled={busy}
                  onClick={() => {
                    skip.mutate({ keys: [a.key], skip: false });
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
}
