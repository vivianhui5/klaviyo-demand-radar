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
import { GOALS, type GoalId, byState } from "../../lib/actionState";
import { formatCurrency } from "../../lib/format";
import "../../components/actions/ActionCard.css";

const LOG_TABS = ["previewed", "done", "skipped"] as const;
type LogTab = (typeof LOG_TABS)[number];
type Tab = GoalId | LogTab;

const TAB_IDS: readonly string[] = [...GOALS.map((g) => g.id), ...LOG_TABS];
const isTab = (value: string | null): value is Tab => value !== null && TAB_IDS.includes(value);

interface GoalProps {
  goal: (typeof GOALS)[number];
  actions: Action[];
  /** How many of this goal's suggestions were previewed and wait under Previewed. */
  previewed: number;
  products: Map<string, ProductRow>;
  liveEnabled: boolean;
  busy: boolean;
  onRun: (actions: Action[], dryRun: boolean) => void;
  onSkip: (action: Action, skip: boolean) => void;
}

/** Suggestions nobody has looked at yet for one goal (slow down, sell more, win back). */
function GoalTab({
  goal,
  actions,
  previewed,
  products,
  liveEnabled,
  busy,
  onRun,
  onSkip,
}: GoalProps) {
  const total = actions.reduce((sum, a) => sum + a.expected_revenue, 0);
  return (
    <>
      <div className="goal-bar">
        <p className="goal-blurb">{goal.blurb}</p>
        {actions.length > 0 && (
          <span className="goal-end subtle">
            {total > 0 && (
              <>
                About <b>{formatCurrency(total)}</b> in expected sales
              </>
            )}
            {actions.length > 1 && (
              <Button
                size="sm"
                icon="eye"
                disabled={busy}
                onClick={() => {
                  onRun(actions, true);
                }}
              >
                Preview these {actions.length}
              </Button>
            )}
          </span>
        )}
      </div>
      {actions.length === 0 ? (
        <Card>
          <EmptyState icon="circle-check" title="All caught up">
            {previewed === 0
              ? "Nothing to review here. New suggestions appear as stock and demand change."
              : previewed === 1
                ? "The suggestion here was previewed and waits under Previewed, ready to run."
                : `All ${previewed} suggestions here were previewed and wait under Previewed, ready to run.`}
          </EmptyState>
        </Card>
      ) : (
        actions.map((action, i) => (
          <ActionCard
            key={action.key}
            tour={i === 0 ? "first-action" : undefined}
            action={action}
            product={products.get(action.sku)}
            liveEnabled={liveEnabled}
            busy={busy}
            onRun={onRun}
            onSkip={onSkip}
          />
        ))
      )}
    </>
  );
}

export function ActionsPage() {
  const [params, setParams] = useSearchParams();
  const requested = params.get("tab");
  const tab: Tab = isTab(requested) ? requested : "slow";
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
    const goal = GOALS.find((g) => g.id === tab);
    if (goal) {
      return (
        <GoalTab
          goal={goal}
          actions={groups.to_review.filter((a) => a.mode === goal.mode)}
          previewed={groups.previewed.filter((a) => a.mode === goal.mode).length}
          products={products}
          liveEnabled={liveEnabled}
          busy={busy}
          onRun={runner.run}
          onSkip={onSkip}
        />
      );
    }
    switch (tab) {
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
                  Preview a suggestion and it waits here until you run or skip it.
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
      <div data-tour="action-tabs">
        <Tabs
          label="Actions by goal and stage"
          value={tab}
          onChange={(id) => {
            setParams(id === "slow" ? {} : { tab: id }, { replace: true });
          }}
          options={[
            ...GOALS.map((g) => ({
              id: g.id,
              label: g.label,
              count: groups.to_review.filter((a) => a.mode === g.mode).length,
            })),
            {
              id: "previewed",
              label: "Previewed",
              count: groups.previewed.length,
              divider: true,
            },
            { id: "done", label: "Done", count: runs.length },
            { id: "skipped", label: "Skipped", count: groups.skipped.length },
          ]}
        />
      </div>
      <QueryState query={actions}>{() => content()}</QueryState>
      <RunResultDrawer {...runner.drawer} />
    </>
  );
}
