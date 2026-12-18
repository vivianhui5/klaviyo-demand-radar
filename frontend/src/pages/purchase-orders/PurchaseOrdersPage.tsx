import { Link } from "react-router-dom";
import { usePurchaseOrders } from "../../api/hooks";
import type { PurchaseOrder } from "../../api/types";
import { PageHeader } from "../../components/layout/PageHeader";
import { Callout } from "../../components/ui/Callout";
import { Card } from "../../components/ui/Card";
import { Icon } from "../../components/ui/Icon";
import { MetricCard } from "../../components/ui/MetricCard";
import { ProductThumb } from "../../components/ui/ProductThumb";
import { EmptyState, QueryState } from "../../components/ui/QueryState";
import { Tag } from "../../components/ui/Tag";
import { formatCurrency, formatNumber, formatShortDate } from "../../lib/format";
import { orderPath } from "../../lib/purchaseOrder";
import "../../components/ui/Table.css";
import "./PurchaseOrders.css";

function Totals({ orders }: { orders: PurchaseOrder[] }) {
  const lines = orders.flatMap((o) => o.lines);
  const total = orders.reduce((sum, o) => sum + o.total, 0);
  const units = lines.reduce((sum, l) => sum + l.quantity, 0);
  const expedite = lines.filter((l) => l.expedite).length;
  return (
    <div className="grid g-4 section">
      <MetricCard label="Draft orders" value={orders.length} delta="One per supplier" />
      <MetricCard label="Total cost" value={formatCurrency(total)} delta="At unit cost" />
      <MetricCard label="Units" value={formatNumber(units)} delta={`${lines.length} products`} />
      <MetricCard
        label="Need expediting"
        value={expedite}
        alert={expedite > 0}
        delta="Restock lands after projected sellout"
      />
    </div>
  );
}

/** One row per supplier: what to order and when it lands. The order itself is a click away. */
function OrderRow({ order }: { order: PurchaseOrder }) {
  const units = order.lines.reduce((sum, line) => sum + line.quantity, 0);
  const rush = order.lines.filter((line) => line.expedite).length;
  const arrives = order.lines.map((line) => line.arrives).sort()[0];
  const names = order.lines.map((line) => line.name);
  return (
    <tr className="po-row">
      <td>
        <Link className="po-supplier" to={orderPath(order.supplier)}>
          {order.supplier}
        </Link>
        <div className="po-items subtle" title={names.join(", ")}>
          <span className="po-thumbs" aria-hidden="true">
            {order.lines.slice(0, 3).map((line) => (
              <ProductThumb key={line.sku} category="" imageUrl={line.image_url} />
            ))}
          </span>
          {names.length === 1 ? names[0] : `${names[0]} and ${names.length - 1} more`}
        </div>
      </td>
      <td className="r">{formatNumber(units)}</td>
      <td className="r">{formatCurrency(order.total)}</td>
      <td className="nowrap">
        {arrives ? formatShortDate(arrives) : "—"}{" "}
        {rush > 0 && <Tag meta={{ label: `${rush} rush`, tone: "warn", icon: "bolt" }} />}
      </td>
      <td className="r">
        <Link to={orderPath(order.supplier)} className="po-open">
          Open order <Icon name="chevron-right" />
        </Link>
      </td>
    </tr>
  );
}

export function PurchaseOrdersPage() {
  const orders = usePurchaseOrders();
  return (
    <>
      <PageHeader
        title="Purchase orders"
        description="Draft reorders sized to forecast demand over each supplier's lead time, plus a safety buffer, minus stock on hand. Open one to see its lines, the email to send and a PDF."
      />
      <QueryState
        query={orders}
        isEmpty={(data) => data.length === 0}
        empty={
          <Card>
            <EmptyState icon="file-invoice" title="No reorders needed">
              Stock on hand covers forecast demand for every product.
            </EmptyState>
          </Card>
        }
      >
        {(data) => (
          <>
            <Totals orders={data} />
            <Card className="section">
              <div className="table-scroll">
                <table className="table">
                  <caption className="sr-only">Draft purchase orders by supplier</caption>
                  <thead>
                    <tr>
                      <th scope="col">Supplier</th>
                      <th scope="col" className="r">
                        Units
                      </th>
                      <th scope="col" className="r">
                        Total
                      </th>
                      <th scope="col">Arrives</th>
                      <th scope="col">
                        <span className="sr-only">Open</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.map((order) => (
                      <OrderRow key={order.supplier} order={order} />
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
            <Callout icon="info-circle" title="Where suppliers come from.">
              Each product's supplier is read from its Klaviyo catalog item (the{" "}
              <code>supplier</code> field, next to lead time and unit cost). Products without one
              are grouped under "No supplier set". Orders stay drafts until you send them.
            </Callout>
          </>
        )}
      </QueryState>
    </>
  );
}
