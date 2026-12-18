import { useOverview, usePurchaseOrders } from "../../api/hooks";
import type { PurchaseOrder } from "../../api/types";
import { PageHeader } from "../../components/layout/PageHeader";
import { Button } from "../../components/ui/Button";
import { Callout } from "../../components/ui/Callout";
import { Card } from "../../components/ui/Card";
import { MetricCard } from "../../components/ui/MetricCard";
import { EmptyState, QueryState } from "../../components/ui/QueryState";
import { formatCurrency, formatNumber } from "../../lib/format";
import { PurchaseOrderCard } from "./PurchaseOrderCard";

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

export function PurchaseOrdersPage() {
  const orders = usePurchaseOrders();
  const storeName = useOverview().data?.store_name ?? "Our store";
  return (
    <>
      <PageHeader
        title="Purchase orders"
        description="Draft reorders sized to forecast demand over each supplier's lead time, plus a safety buffer, minus stock on hand."
        actions={
          <Button
            icon="download"
            disabled={!orders.data?.length}
            onClick={() => {
              window.print();
            }}
          >
            Download PDF
          </Button>
        }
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
            <div className="stack section">
              {data.map((order) => (
                <PurchaseOrderCard key={order.supplier} order={order} storeName={storeName} />
              ))}
            </div>
            <Callout icon="info-circle" title="Suppliers stand in for categories.">
              The demo store has no supplier data, so each product category is treated as one
              supplier. Orders stay drafts until you send them.
            </Callout>
          </>
        )}
      </QueryState>
    </>
  );
}
