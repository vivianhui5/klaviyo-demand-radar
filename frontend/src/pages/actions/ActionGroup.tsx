import type { Action, ProductRow } from "../../api/types";
import { RunButtons } from "../../components/actions/RunButtons";
import { Button } from "../../components/ui/Button";
import { Card, CardHead } from "../../components/ui/Card";
import { ProductCell } from "../../components/ui/ProductThumb";
import { Tag } from "../../components/ui/Tag";
import { formatCurrency } from "../../lib/format";
import { kindObjects, modeDescription, modeMeta, runStatusMeta } from "../../lib/labels";
import "../../components/actions/ActionList.css";
import "../../components/ui/Table.css";

interface ActionGroupProps {
  mode: string;
  actions: Action[];
  products: Map<string, ProductRow>;
  liveEnabled: boolean;
  busy: boolean;
  onRun: (actions: Action[], dryRun: boolean) => void;
}

/** One mode's planned actions as a table, with a bulk preview. */
export function ActionGroup({ mode, actions, products, liveEnabled, busy, onRun }: ActionGroupProps) {
  const meta = modeMeta(mode);
  return (
    <Card>
      <CardHead
        title={`${meta.label} · ${actions.length} ${actions.length === 1 ? "action" : "actions"}`}
        sub={modeDescription(mode)}
        aside={
          <Button
            size="sm"
            icon="eye"
            disabled={busy}
            onClick={() => {
              onRun(actions, true);
            }}
          >
            Preview all
          </Button>
        }
      />
      <div className="table-scroll">
        <table className="table">
          <caption className="sr-only">{meta.label} actions</caption>
          <thead>
            <tr>
              <th scope="col">Action</th>
              <th scope="col">Product</th>
              <th scope="col">Klaviyo objects</th>
              <th scope="col" className="r">
                Expected revenue
              </th>
              <th scope="col">Last run</th>
              <th scope="col">
                <span className="sr-only">Run</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {actions.map((action) => {
              const product = products.get(action.sku);
              return (
                <tr key={action.key}>
                  <td>
                    <div className="cell-title">{action.title}</div>
                    <div className="subtle">{action.rationale}</div>
                  </td>
                  <td className="nowrap">
                    <ProductCell
                      sku={action.sku}
                      name={product?.name ?? action.sku}
                      category={product?.category}
                      imageUrl={product?.image_url}
                    />
                  </td>
                  <td>
                    <span className="badges">
                      {kindObjects(action.kind).map((object) => (
                        <span key={object} className="kbadge">
                          {object}
                        </span>
                      ))}
                    </span>
                  </td>
                  <td className="r">
                    {action.expected_revenue > 0 ? (
                      formatCurrency(action.expected_revenue)
                    ) : (
                      <span className="muted">None</span>
                    )}
                  </td>
                  <td>
                    {action.last_status ? (
                      <Tag meta={runStatusMeta(action.last_status)} />
                    ) : (
                      <span className="muted">Not run</span>
                    )}
                  </td>
                  <td>
                    <RunButtons action={action} liveEnabled={liveEnabled} busy={busy} onRun={onRun} />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
