import { Link } from "react-router-dom";
import { useActivity } from "../../api/hooks";
import type { ActivityEntry } from "../../api/types";
import { PageHeader } from "../../components/layout/PageHeader";
import { Card } from "../../components/ui/Card";
import { EmptyState, QueryState } from "../../components/ui/QueryState";
import { Tag } from "../../components/ui/Tag";
import { formatDateTime } from "../../lib/format";
import { kindLabel, runStatusMeta } from "../../lib/labels";
import { describeStep } from "../../lib/steps";
import "../../components/ui/Table.css";
import "./ActivityPage.css";

function Steps({ entry }: { entry: ActivityEntry }) {
  if (entry.steps.length === 0) return <span className="muted">None</span>;
  return (
    <details>
      <summary>
        {entry.steps.length} {entry.steps.length === 1 ? "step" : "steps"}
      </summary>
      <ul className="activity-steps">
        {entry.steps.map((step, i) => (
          <li key={i}>{describeStep(step).title}</li>
        ))}
      </ul>
    </details>
  );
}

function ActivityTable({ entries }: { entries: ActivityEntry[] }) {
  return (
    <div className="table-scroll">
      <table className="table">
        <caption className="sr-only">Action runs, newest first</caption>
        <thead>
          <tr>
            <th scope="col">Action</th>
            <th scope="col">Product</th>
            <th scope="col">Status</th>
            <th scope="col">Klaviyo changes</th>
            <th scope="col">When</th>
          </tr>
        </thead>
        <tbody>
          {entries.map((entry) => (
            <tr key={entry.id}>
              <td>
                <div className="cell-title">{kindLabel(entry.kind)}</div>
                {entry.error && <div className="subtle alert-ink">{entry.error}</div>}
              </td>
              <td>
                <Link to={`/products/${encodeURIComponent(entry.sku)}`}>{entry.sku}</Link>
              </td>
              <td>
                <Tag meta={runStatusMeta(entry.status, entry.dry_run)} />
              </td>
              <td>
                <Steps entry={entry} />
              </td>
              <td className="nowrap muted">{formatDateTime(entry.created_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function ActivityPage() {
  const activity = useActivity();
  return (
    <>
      <PageHeader
        title="Actions log"
        description="Everything Demand Radar has done in your Klaviyo account, and what it changed. Previews are logged too."
      />
      <Card>
        <QueryState
          query={activity}
          isEmpty={(data) => data.length === 0}
          empty={
            <EmptyState icon="history" title="No actions yet">
              Preview or run an action from a <Link to="/actions">plan</Link> and it shows up here.
            </EmptyState>
          }
        >
          {(data) => <ActivityTable entries={data} />}
        </QueryState>
      </Card>
    </>
  );
}
