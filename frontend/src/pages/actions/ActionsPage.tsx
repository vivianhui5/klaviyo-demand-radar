import { useState } from "react";
import { Link } from "react-router-dom";
import { useActions, useLiveEnabled, useOverview, useSkipActions } from "../../api/hooks";
import type { Action, ProductRow } from "../../api/types";
import { ActionCard } from "../../components/actions/ActionCard";
import { LiveRunNote } from "../../components/actions/LiveRunNote";
import { RunResultDrawer } from "../../components/actions/RunResultDrawer";
import { useActionRunner } from "../../components/actions/useActionRunner";
import { PageHeader } from "../../components/layout/PageHeader";
import { Button } from "../../components/ui/Button";
import { Card } from "../../components/ui/Card";
import { Icon } from "../../components/ui/Icon";
import { EmptyState, QueryState } from "../../components/ui/QueryState";
import { SITUATION, byState } from "../../lib/actionState";
import { formatCurrency } from "../../lib/format";
import { MODES } from "../../lib/labels";
import "../../components/actions/ActionCard.css";

function StateStrip({ groups }: { groups: ReturnType<typeof byState> }) {
  const total = groups.to_review.reduce((sum, a) => sum + a.expected_revenue, 0);
  const link = (tab: string, n: number, label: string) => (
    <Link to={`/activity?tab=${tab}`}>
      {n} {label}
    </Link>
  );
  return (
    <div className="state-strip">
      <Icon name="inbox" />
      <b>{groups.to_review.length} to review</b>
      <span className="sep" />
      {link("previewed", groups.previewed.length, "previewed")}
      <span className="sep" />
      {link("done", groups.done.length, "done")}
      <span className="sep" />
      {link("skipped", groups.skipped.length, "skipped")}
      {total > 0 && (
        <span className="end subtle">
          Expected from these: about <b>{formatCurrency(total)}</b> in sales
        </span>
      )}
    </div>
  );
}

function ActionsContent({
  actions,
  products,
  liveEnabled,
  runner,
}: {
  actions: Action[];
  products: Map<string, ProductRow>;
  liveEnabled: boolean;
  runner: ReturnType<typeof useActionRunner>;
}) {
  const [mode, setMode] = useState<string | null>(null);
  const skip = useSkipActions();
  const groups = byState(actions);
  const review = groups.to_review;
  const visible = mode ? review.filter((a) => a.mode === mode) : review;
  const busy = runner.busy || skip.isPending;

  return (
    <>
      <StateStrip groups={groups} />
      <div className="filter-chips" role="group" aria-label="Filter by situation">
        <button
          type="button"
          className="filter-chip"
          aria-pressed={mode === null}
          onClick={() => {
            setMode(null);
          }}
        >
          All <span className="n">{review.length}</span>
        </button>
        {MODES.map((m) => (
          <button
            key={m}
            type="button"
            className="filter-chip"
            aria-pressed={mode === m}
            onClick={() => {
              setMode(m);
            }}
          >
            <Icon name={SITUATION[m].icon} />
            {SITUATION[m].label} <span className="n">{review.filter((a) => a.mode === m).length}</span>
          </button>
        ))}
        {visible.length > 1 && (
          <Button
            size="sm"
            icon="eye"
            className="chips-end"
            disabled={busy}
            onClick={() => {
              runner.run(visible, true);
            }}
          >
            Preview these {visible.length}
          </Button>
        )}
      </div>
      {visible.length === 0 ? (
        <Card>
          <EmptyState icon="circle-check" title="Nothing left to review">
            {review.length > 0
              ? "No suggestions in this group."
              : "Everything has been previewed, done or skipped. Find them in the actions log."}
          </EmptyState>
        </Card>
      ) : (
        visible.map((action) => (
          <ActionCard
            key={action.key}
            action={action}
            product={products.get(action.sku)}
            liveEnabled={liveEnabled}
            busy={busy}
            onRun={runner.run}
            onSkip={(a, value) => {
              skip.mutate({ keys: [a.key], skip: value });
            }}
          />
        ))
      )}
    </>
  );
}

export function ActionsPage() {
  const actions = useActions();
  const products = new Map<string, ProductRow>(
    (useOverview().data?.products ?? []).map((p) => [p.sku, p]),
  );
  const liveEnabled = useLiveEnabled();
  const runner = useActionRunner();

  return (
    <>
      <PageHeader
        title="Actions"
        description="What k:inventory suggests, one product at a time. Preview shows exactly what would change in Klaviyo. Emails are created as drafts, so nothing reaches a shopper until you turn the flow on in Klaviyo."
      />
      {!liveEnabled && (
        <div className="section">
          <LiveRunNote />
        </div>
      )}
      <QueryState
        query={actions}
        isEmpty={(data) => data.length === 0}
        empty={
          <Card>
            <EmptyState icon="circle-check" title="Nothing to do">
              Every product's stock matches its forecast demand.
            </EmptyState>
          </Card>
        }
      >
        {(data) => (
          <ActionsContent
            actions={data}
            products={products}
            liveEnabled={liveEnabled}
            runner={runner}
          />
        )}
      </QueryState>
      <RunResultDrawer {...runner.drawer} />
    </>
  );
}
