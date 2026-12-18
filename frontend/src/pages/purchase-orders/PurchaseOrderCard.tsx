import { useState } from "react";
import type { PurchaseOrder } from "../../api/types";
import { Button } from "../../components/ui/Button";
import { Card, CardHead } from "../../components/ui/Card";
import { ProductCell } from "../../components/ui/ProductThumb";
import { SortHeader } from "../../components/ui/SortHeader";
import { Tag } from "../../components/ui/Tag";
import { formatCurrency, formatNumber, formatShortDate } from "../../lib/format";
import { supplierEmail } from "../../lib/purchaseOrder";
import { useSort, type Columns } from "../../lib/sort";
import "../../components/ui/Table.css";
import "./PurchaseOrders.css";

/** The supplier email as plain text, with copy and open-in-mail buttons. */
function SupplierMessage({ order, storeName }: { order: PurchaseOrder; storeName: string }) {
  const { subject, body } = supplierEmail(order, storeName);
  const [copied, setCopied] = useState(false);
  const text = `Subject: ${subject}\n\n${body}`;
  const mailto = `mailto:?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
  return (
    <div className="supplier-message" data-tour="po-message">
      <div className="supplier-message-head">
        <div>
          <h3>Message to supplier</h3>
          <p className="subtle">Filled in from this order. Edit it in your mail app before sending.</p>
        </div>
        <div className="no-print supplier-message-actions">
          <a className="btn btn-default btn-sm" href={mailto}>
            Open in mail app
          </a>
          <Button
            size="sm"
            icon={copied ? "check" : "copy"}
            onClick={() => {
              void navigator.clipboard.writeText(text).then(() => {
                setCopied(true);
                window.setTimeout(() => {
                  setCopied(false);
                }, 2000);
              });
            }}
          >
            {copied ? "Copied" : "Copy email"}
          </Button>
        </div>
      </div>
      <pre className="supplier-message-text" aria-label={`Email to ${order.supplier}`}>
        {text}
      </pre>
    </div>
  );
}

type Line = PurchaseOrder["lines"][number];

const COLUMNS = {
  product: (l) => l.name,
  quantity: (l) => l.quantity,
  unitCost: (l) => l.unit_cost,
  total: (l) => l.total,
  arrives: (l) => l.arrives,
} satisfies Columns<Line, string>;

export function PurchaseOrderCard({ order, storeName }: { order: PurchaseOrder; storeName: string }) {
  const units = order.lines.reduce((sum, line) => sum + line.quantity, 0);
  const { rows, sort } = useSort(order.lines, COLUMNS);
  return (
    <Card>
      <CardHead
        title={order.supplier}
        sub={`${order.lines.length} ${order.lines.length === 1 ? "line" : "lines"} · ${formatNumber(units)} units`}
        aside={<Tag meta={{ label: "Draft", tone: "idle", icon: "pencil" }} />}
      />
      <div className="table-scroll" data-tour="po-lines">
        <table className="table table-fixed">
          <caption className="sr-only">Purchase order lines for {order.supplier}</caption>
          <colgroup>
            <col />
            <col className="col-num" />
            <col className="col-num" />
            <col className="col-num" />
            <col className="col-date" />
          </colgroup>
          <thead>
            <tr>
              <SortHeader column="product" sort={sort}>
                Product
              </SortHeader>
              <SortHeader column="quantity" sort={sort} className="r">
                Quantity
              </SortHeader>
              <SortHeader column="unitCost" sort={sort} className="r">
                Unit cost
              </SortHeader>
              <SortHeader column="total" sort={sort} className="r">
                Total
              </SortHeader>
              <SortHeader column="arrives" sort={sort}>
                Arrives
              </SortHeader>
            </tr>
          </thead>
          <tbody>
            {rows.map((line) => (
              <tr key={line.sku}>
                <td>
                  <ProductCell
                    sku={line.sku}
                    name={line.name}
                    category={line.category}
                    imageUrl={line.image_url}
                  />
                </td>
                <td className="r">{formatNumber(line.quantity)}</td>
                <td className="r">{formatCurrency(line.unit_cost, { cents: true })}</td>
                <td className="r">{formatCurrency(line.total)}</td>
                <td className="nowrap">
                  {formatShortDate(line.arrives)}
                  {line.expedite && <div className="needed-sooner">Needed sooner</div>}
                </td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <td colSpan={3} className="r">
                Total
              </td>
              <td className="r">{formatCurrency(order.total)}</td>
              <td />
            </tr>
          </tfoot>
        </table>
      </div>
      <SupplierMessage order={order} storeName={storeName} />
    </Card>
  );
}
