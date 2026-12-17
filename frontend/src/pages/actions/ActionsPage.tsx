import { useActions, useLiveEnabled, useOverview } from "../../api/hooks";
import type { Action, ProductRow } from "../../api/types";
import { LiveRunNote } from "../../components/actions/LiveRunNote";
import { RunResultDrawer } from "../../components/actions/RunResultDrawer";
import { useActionRunner } from "../../components/actions/useActionRunner";
import { PageHeader } from "../../components/layout/PageHeader";
import { Button } from "../../components/ui/Button";
import { Card } from "../../components/ui/Card";
import { EmptyState, QueryState } from "../../components/ui/QueryState";
import { MODES } from "../../lib/labels";
import { ActionGroup } from "./ActionGroup";

/** Actions grouped by mode, known modes first in a fixed order. */
function groupByMode(actions: Action[]): [string, Action[]][] {
  const groups = new Map<string, Action[]>(MODES.map((mode) => [mode, []]));
  for (const action of actions) {
    groups.set(action.mode, [...(groups.get(action.mode) ?? []), action]);
  }
  return [...groups].filter(([, list]) => list.length > 0);
}

export function ActionsPage() {
  const actions = useActions();
  const products = new Map<string, ProductRow>(
    (useOverview().data?.products ?? []).map((p) => [p.sku, p]),
  );
  const liveEnabled = useLiveEnabled();
  const runner = useActionRunner();
  const all = actions.data ?? [];

  return (
    <>
      <PageHeader
        title="Actions"
        description="Everything Demand Radar plans to do across your catalog, grouped by how it shapes demand."
        actions={
          <Button
            variant="primary"
            icon="eye"
            disabled={runner.busy || all.length === 0}
            onClick={() => {
              runner.run(all, true);
            }}
          >
            Preview all
          </Button>
        }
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
          <div className="stack">
            {groupByMode(data).map(([mode, list]) => (
              <ActionGroup
                key={mode}
                mode={mode}
                actions={list}
                products={products}
                liveEnabled={liveEnabled}
                busy={runner.busy}
                onRun={runner.run}
              />
            ))}
          </div>
        )}
      </QueryState>
      <RunResultDrawer {...runner.drawer} />
    </>
  );
}
