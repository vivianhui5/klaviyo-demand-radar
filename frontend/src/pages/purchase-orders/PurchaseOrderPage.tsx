import { useParams } from "react-router-dom";
import { useOverview, usePurchaseOrders } from "../../api/hooks";
import { PageHeader } from "../../components/layout/PageHeader";
import { Button } from "../../components/ui/Button";
import { Card } from "../../components/ui/Card";
import { EmptyState, QueryState } from "../../components/ui/QueryState";
import { formatCurrency } from "../../lib/format";
import { PurchaseOrderCard } from "./PurchaseOrderCard";

const CRUMBS = [{ label: "Purchase orders", to: "/purchase-orders" }];

/** One supplier's order: its lines, the email to send them and a printable PDF. */
export function PurchaseOrderPage() {
  const supplier = useParams().supplier ?? "";
  const orders = usePurchaseOrders();
  const storeName = useOverview().data?.store_name ?? "Our store";
  const order = orders.data?.find((o) => o.supplier === supplier);
  return (
    <>
      <PageHeader
        title={order ? `${supplier} order` : "Purchase order"}
        description={order ? `Draft · ${formatCurrency(order.total)} at unit cost` : undefined}
        crumbs={[...CRUMBS, { label: supplier }]}
        actions={
          order && (
            <Button
              icon="printer"
              onClick={() => {
                window.print();
              }}
            >
              Print or save PDF
            </Button>
          )
        }
      />
      <QueryState query={orders}>
        {() =>
          order ? (
            <PurchaseOrderCard order={order} storeName={storeName} />
          ) : (
            <Card>
              <EmptyState icon="file-invoice" title="No order for this supplier">
                The forecast no longer calls for a reorder from {supplier}.
              </EmptyState>
            </Card>
          )
        }
      </QueryState>
    </>
  );
}
