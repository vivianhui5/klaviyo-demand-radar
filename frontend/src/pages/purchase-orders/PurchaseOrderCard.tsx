import type { PurchaseOrder } from "../../api/types";
import { Card, CardHead } from "../../components/ui/Card";
import { ProductCell } from "../../components/ui/ProductThumb";
import { Tag } from "../../components/ui/Tag";
import { formatCurrency, formatNumber, formatShortDate } from "../../lib/format";
import "../../components/ui/Table.css";

export function PurchaseOrderCard({ order }: { order: PurchaseOrder }) {
  const units = order.lines.reduce((sum, line) => sum + line.quantity, 0);
  return (
    <Card>
      <CardHead
        title={order.supplier}
        sub={`${order.lines.length} ${order.lines.length === 1 ? "line" : "lines"} · ${formatNumber(units)} units`}
        aside={<Tag meta={{ label: "Draft", tone: "idle", icon: "pencil" }} />}
      />
      <div className="table-scroll">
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
              <th scope="col">Product</th>
              <th scope="col" className="r">
                Quantity
              </th>
              <th scope="col" className="r">
                Unit cost
              </th>
              <th scope="col" className="r">
                Total
              </th>
              <th scope="col">Arrives</th>
            </tr>
          </thead>
          <tbody>
            {order.lines.map((line) => (
              <tr key={line.sku}>
                <td>
                  <ProductCell
                    sku={line.sku}
                    name={line.name}
                    category={order.supplier}
                    imageUrl={line.image_url}
                  />
                </td>
                <td className="r">{formatNumber(line.quantity)}</td>
                <td className="r">{formatCurrency(line.unit_cost, { cents: true })}</td>
                <td className="r">{formatCurrency(line.total)}</td>
                <td className="nowrap">
                  {formatShortDate(line.arrives)}{" "}
                  {line.expedite && <Tag meta={{ label: "Expedite", tone: "warn", icon: "bolt" }} />}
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
    </Card>
  );
}
