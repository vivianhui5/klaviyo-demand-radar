import type { Action } from "../../api/types";
import { ActionCard } from "../../components/actions/ActionCard";
import { LiveRunNote } from "../../components/actions/LiveRunNote";
import { Button } from "../../components/ui/Button";
import { Card, CardBody, CardHead } from "../../components/ui/Card";
import { EmptyState } from "../../components/ui/QueryState";
import { Tag } from "../../components/ui/Tag";
import { formatCurrency } from "../../lib/format";
import { modeForStatus, modeMeta } from "../../lib/labels";
import "./PlanCard.css";

interface PlanCardProps {
  status: string;
  actions: Action[];
  /** Undefined while unknown: no Run buttons and no note yet. */
  liveEnabled: boolean | undefined;
  busy: boolean;
  onRun: (actions: Action[], dryRun: boolean) => void;
}

/** The product's planned actions, framed by the mode its status calls for. */
export function PlanCard({ status, actions, liveEnabled, busy, onRun }: PlanCardProps) {
  const mode = modeForStatus(status);
  const expected = actions.reduce((sum, a) => sum + a.expected_revenue, 0);

  return (
    <Card className="align-start">
      <CardHead
        title="Shape demand to match supply"
        sub="Each action runs through Klaviyo"
        aside={mode && <Tag meta={modeMeta(mode)} label={`${modeMeta(mode).label} mode`} />}
      />
      <CardBody>
        {actions.length === 0 ? (
          <EmptyState icon="circle-check" title="No actions planned">
            Stock matches demand for this product.
          </EmptyState>
        ) : (
          <>
            <div className="plan-actions">
              {actions.map((action) => (
                <ActionCard
                  key={action.key}
                  action={action}
                  liveEnabled={liveEnabled === true}
                  busy={busy}
                  onRun={onRun}
                  compact
                />
              ))}
            </div>
            <hr className="divider" />
            <div className="panel-foot">
              <dl className="kv">
                <div className="kv-row">
                  <dt>Expected revenue from these actions</dt>
                  <dd>{formatCurrency(expected)}</dd>
                </div>
              </dl>
              <Button
                icon="eye"
                disabled={busy}
                onClick={() => {
                  onRun(actions, true);
                }}
              >
                Preview all
              </Button>
            </div>
            {liveEnabled === false && (
              <>
                <hr className="divider" />
                <LiveRunNote />
              </>
            )}
          </>
        )}
      </CardBody>
    </Card>
  );
}
