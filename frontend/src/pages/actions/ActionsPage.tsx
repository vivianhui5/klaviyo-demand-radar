import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  useActions,
  useActivity,
  useLiveEnabled,
  useOverview,
  useSkipActions,
} from "../../api/hooks";
import type { Action, ActivityEntry, ProductRow } from "../../api/types";
import { ActionCard } from "../../components/actions/ActionCard";
import { DoneList, LogEmpty, PreviewedList, SkippedList } from "../../components/actions/ActionLog";
import { LiveRunNote } from "../../components/actions/LiveRunNote";
import { RunResultDrawer } from "../../components/actions/RunResultDrawer";
import { useActionRunner } from "../../components/actions/useActionRunner";
import { PageHeader } from "../../components/layout/PageHeader";
import { Button } from "../../components/ui/Button";
import { Card } from "../../components/ui/Card";
import { Icon } from "../../components/ui/Icon";
import { EmptyState, QueryState } from "../../components/ui/QueryState";
import { Tabs } from "../../components/ui/Tabs";
import { SITUATION, byState } from "../../lib/actionState";
import { formatCurrency } from "../../lib/format";
import { MODES } from "../../lib/labels";
import "../../components/actions/ActionCard.css";

const TABS = ["review", "previewed", "done", "skipped"] as const;
type Tab = (typeof TABS)[number];

const isTab = (value: string | null): value is Tab => TABS.includes(value as Tab);

interface ReviewProps {
  actions: Action[];
  products: Map<string, ProductRow>;
  liveEnabled: boolean;
  busy: boolean;
  onRun: (actions: Action[], dryRun: boolean) => void;
  onSkip: (action: Action, skip: boolean) => void;
}

/** Suggestions nobody has looked at yet, as cards, filtered by situation. */
function ReviewTab({ actions, products, liveEnabled, busy, onRun, onSkip }: ReviewProps) {
  const [mode, setMode] = useState<string | null>(null);
  const visible = mode ? actions.filter((a) => a.mode === mode) : actions;
  const total = visible.reduce((sum, a) => sum + a.expected_revenue, 0);

  if (actions.length === 0) {
    return (
      <Card>
        <EmptyState icon="circle-check" title="All caught up">
          Every suggestion has been previewed, run or skipped. New ones appear here as stock and
          demand change.
        </EmptyState>
      </Card>
    );
  }
  return (
    <>
      <div className="filter-chips" role="group" aria-label="Filter by situation">
        <button
          type="button"
          className="filter-chip"
          aria-pressed={mode === null}
          onClick={() => {
            setMode(null);
          }}
        >
          All <span className="n">{actions.length}</span>
        </button>
        {MODES.map((m) => {
          const n = actions.filter((a) => a.mode === m).length;
          if (n === 0) return null;
          return (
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
              {SITUATION[m].label} <span className="n">{n}</span>
            </button>
          );
        })}
        <span className="chips-end subtle">
          {total > 0 && (
            <>
              About <b>{formatCurrency(total)}</b> in expected sales
            </>
          )}
          {visible.length > 1 && (
            <Button
              size="sm"
              icon="eye"
              disabled={busy}
              onClick={() => {
                onRun(visible, true);
              }}
            >
              Preview these {visible.length}
            </Button>
          )}
        </span>
      </div>
      {visible.map((action) => (
        <ActionCard
          key={action.key}
          action={action}
          product={products.get(action.sku)}
          liveEnabled={liveEnabled}
          busy={busy}
          onRun={onRun}
          onSkip={onSkip}
        />
      ))}
    </>
  );
}

export function ActionsPage() {
  const [params, setParams] = useSearchParams();
  const tab: Tab = isTab(params.get("tab")) ? (params.get("tab") as Tab) : "review";
  const actions = useActions();
  const activity = useActivity();
  const liveEnabled = useLiveEnabled();
  const runner = useActionRunner();
  const skip = useSkipActions();
  const products = new Map<string, ProductRow>(
    (useOverview().data?.products ?? []).map((p) => [p.sku, p]),
  );
  const groups = byState(actions.data ?? []);
  const runs: ActivityEntry[] = (activity.data ?? []).filter((entry) => !entry.dry_run);
  const busy = runner.busy || skip.isPending;
  const onSkip = (a: Action, value: boolean) => {
    skip.mutate({ keys: [a.key], skip: value });
  };

  function content() {
    switch (tab) {
      case "review":
        return (
          <ReviewTab
            actions={groups.to_review}
            products={products}
            liveEnabled={liveEnabled}
            busy={busy}
            onRun={runner.run}
            onSkip={onSkip}
          />
        );
      case "previewed":
        return (
          <>
            <p className="log-note">
              <Icon name="info-circle" /> A preview changes nothing in Klaviyo. Each row says what
              Run would do.
            </p>
            <Card>
              {groups.previewed.length === 0 ? (
                <LogEmpty title="Nothing previewed">
                  Preview a suggestion under To review and it waits here until you run or skip it.
                </LogEmpty>
              ) : (
                <PreviewedList
                  actions={groups.previewed}
                  products={products}
                  busy={busy}
                  liveEnabled={liveEnabled}
                  onRun={runner.run}
                  onSkip={onSkip}
                />
              )}
            </Card>
          </>
        );
      case "done":
        return (
          <Card>
            <QueryState query={activity}>
              {() =>
                runs.length === 0 ? (
                  <LogEmpty title="Nothing run yet">
                    Actions you run in Klaviyo show up here with links to what they made.
                  </LogEmpty>
                ) : (
                  <DoneList runs={runs} products={products} />
                )
              }
            </QueryState>
          </Card>
        );
      case "skipped":
        return (
          <Card>
            {groups.skipped.length === 0 ? (
              <LogEmpty title="Nothing skipped">
                Suggestions you set aside show up here, ready to restore.
              </LogEmpty>
            ) : (
              <SkippedList
                actions={groups.skipped}
                products={products}
                busy={busy}
                onSkip={onSkip}
              />
            )}
          </Card>
        );
    }
  }

  return (
    <>
      <PageHeader
        title="Klaviyo actions"
        description="What k:inventory suggests, one product at a time. Preview shows exactly what would change in Klaviyo. Emails are created as drafts, so nothing reaches a shopper until you turn the flow on in Klaviyo."
      />
      {!liveEnabled && (
        <div className="section">
          <LiveRunNote />
        </div>
      )}
      <Tabs
        label="Actions by stage"
        value={tab}
        onChange={(id) => {
          setParams(id === "review" ? {} : { tab: id }, { replace: true });
        }}
        options={[
          { id: "review", label: "To review", count: groups.to_review.length },
          { id: "previewed", label: "Previewed", count: groups.previewed.length },
          { id: "done", label: "Done", count: runs.length },
          { id: "skipped", label: "Skipped", count: groups.skipped.length },
        ]}
      />
      <QueryState query={actions}>{() => content()}</QueryState>
      <RunResultDrawer {...runner.drawer} />
    </>
  );
}
