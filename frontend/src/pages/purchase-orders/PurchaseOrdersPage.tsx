import { Link } from "react-router-dom";
import { usePurchaseOrders } from "../../api/hooks";
import type { PurchaseOrder } from "../../api/types";
import { PageHeader } from "../../components/layout/PageHeader";
import { Card } from "../../components/ui/Card";
import { Icon } from "../../components/ui/Icon";
import { MetricCard } from "../../components/ui/MetricCard";
import { ProductThumb } from "../../components/ui/ProductThumb";
import { EmptyState, QueryState } from "../../components/ui/QueryState";
import { SortHeader } from "../../components/ui/SortHeader";
import { formatCurrency, formatNumber, formatShortDate } from "../../lib/format";
import { orderPath } from "../../lib/purchaseOrder";
import { useSort, type Columns } from "../../lib/sort";
import "../../components/ui/Table.css";
import "./PurchaseOrders.css";

function Totals({ orders }: { orders: PurchaseOrder[] }) {
  const lines = orders.flatMap((o) => o.lines);
  const total = orders.reduce((sum, o) => sum + o.total, 0);
  const units = lines.reduce((sum, l) => sum + l.quantity, 0);
  const sooner = lines.filter((l) => l.expedite).length;
  return (
    <div className="grid g-3 section" data-tour="po-summary">
      <MetricCard
        label="Orders to send"
        value={orders.length}
        delta={orders.length === 1 ? "To one supplier" : `One to each of ${orders.length} suppliers`}
      />
      <MetricCard
        label="Order cost"
        value={formatCurrency(total)}
        delta={`${formatNumber(units)} units of ${lines.length} products, at supplier prices`}
      />
      <MetricCard
        label="Needed sooner"
        value={sooner}
        alert={sooner > 0}
        delta="Would sell out before a normal delivery arrives"
      />
    </div>
  );
}

const unitsOf = (order: PurchaseOrder) => order.lines.reduce((sum, line) => sum + line.quantity, 0);
const arrivesOf = (order: PurchaseOrder) => order.lines.map((line) => line.arrives).sort()[0];

const COLUMNS = {
  supplier: (o) => o.supplier,
  units: unitsOf,
  total: (o) => o.total,
  arrives: arrivesOf,
} satisfies Columns<PurchaseOrder, string>;

/** Draft orders, one row per supplier, sortable by any column. */
function OrdersTable({ orders }: { orders: PurchaseOrder[] }) {
  const { rows, sort } = useSort(orders, COLUMNS);
  return (
    <div className="table-scroll" data-tour="po-table">
      <table className="table">
        <caption className="sr-only">Draft purchase orders by supplier</caption>
        <thead>
          <tr>
            <SortHeader column="supplier" sort={sort}>
              Supplier
            </SortHeader>
            <SortHeader column="units" sort={sort} className="r">
              Units
            </SortHeader>
            <SortHeader column="total" sort={sort} className="r">
              Total
            </SortHeader>
            <SortHeader column="arrives" sort={sort}>
              Arrives
            </SortHeader>
            <th scope="col">
              <span className="sr-only">Open</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((order, i) => (
            <OrderRow key={order.supplier} order={order} first={i === 0} />
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** One row per supplier: what to order and when it lands. The order itself is a click away. */
function OrderRow({ order, first }: { order: PurchaseOrder; first: boolean }) {
  const units = unitsOf(order);
  const rush = order.lines.filter((line) => line.expedite).length;
  const arrives = arrivesOf(order);
  const names = order.lines.map((line) => line.name);
  return (
    <tr className="po-row" data-tour={first ? "top-order" : undefined}>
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
        {arrives ? formatShortDate(arrives) : "—"}
        {rush > 0 && (
          <div className="needed-sooner">
            {rush === order.lines.length && rush > 1
              ? "All needed sooner"
              : `${rush} ${rush === 1 ? "product" : "products"} needed sooner`}
          </div>
        )}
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
            <div className="section">
              <OrdersTable orders={data} />
            </div>
          </>
        )}
      </QueryState>
    </>
  );
}
