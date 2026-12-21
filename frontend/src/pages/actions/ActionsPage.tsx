import { useSearchParams } from "react-router-dom";
import {
  useActions,
  useActivity,
  useLiveEnabled,
  useOverview,
  useSkipActions,
} from "../../api/hooks";
import type { Action, ActivityEntry, ProductRow } from "../../api/types";
import { ProductActions } from "../../components/actions/ProductActions";
import { DoneList, LogEmpty, SkippedList } from "../../components/actions/ActionLog";
import { LiveRunNote } from "../../components/actions/LiveRunNote";
import { RunResultDrawer } from "../../components/actions/RunResultDrawer";
import { useActionRunner } from "../../components/actions/useActionRunner";
import { PageHeader } from "../../components/layout/PageHeader";
import { Button } from "../../components/ui/Button";
import { Card } from "../../components/ui/Card";
import { InlineError } from "../../components/ui/InlineError";
import { EmptyState, QueryState } from "../../components/ui/QueryState";
import { Tabs } from "../../components/ui/Tabs";
import { GOALS, type GoalId, byState, groupByProduct } from "../../lib/actionState";
import { formatCurrency } from "../../lib/format";
import "../../components/actions/ActionCard.css";

const LOG_TABS = ["done", "skipped"] as const;
type LogTab = (typeof LOG_TABS)[number];
type Tab = GoalId | LogTab;

const TAB_IDS: readonly string[] = [...GOALS.map((g) => g.id), ...LOG_TABS];
const isTab = (value: string | null): value is Tab => value !== null && TAB_IDS.includes(value);

interface GoalProps {
  goal: (typeof GOALS)[number];
  actions: Action[];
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
            Nothing to do here. New suggestions appear as stock and demand change.
          </EmptyState>
        </Card>
      ) : (
        groupByProduct(actions).map((group, i) => (
          <ProductActions
            key={group.sku}
            group={group}
            product={products.get(group.sku)}
            liveEnabled={liveEnabled}
            busy={busy}
            onRun={onRun}
            onSkip={onSkip}
            tour={i === 0 ? "first-action" : undefined}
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
  const live = useLiveEnabled();
  const liveEnabled = live === true;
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
          products={products}
          liveEnabled={liveEnabled}
          busy={busy}
          onRun={runner.run}
          onSkip={onSkip}
        />
      );
    }
    switch (tab) {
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
      {live === false && (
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
            { id: "done", label: "Done", count: runs.length, divider: true },
            { id: "skipped", label: "Skipped", count: groups.skipped.length },
          ]}
        />
      </div>
      {skip.isError && (
        <div className="section">
          <InlineError>Couldn't update that suggestion. Try again.</InlineError>
        </div>
      )}
      <QueryState query={actions}>{() => content()}</QueryState>
      <RunResultDrawer {...runner.drawer} />
    </>
  );
}
