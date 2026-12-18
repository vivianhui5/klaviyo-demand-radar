import { useImpact } from "../../api/hooks";
import type { Impact, PolicyTotals } from "../../api/types";
import { Card, CardHead } from "../../components/ui/Card";
import { MetricCard } from "../../components/ui/MetricCard";
import { QueryState } from "../../components/ui/QueryState";
import { SortHeader } from "../../components/ui/SortHeader";
import { formatCurrency, formatNumber, formatPercent } from "../../lib/format";
import { useSort, type Columns } from "../../lib/sort";
import "../../components/ui/Table.css";

const POLICY: Record<string, { label: string; detail: string }> = {
  naive: { label: "Sales-based reorder rule", detail: "What most stores do today" },
  baseline: { label: "k:inventory decisions, sales-only forecast", detail: "Better planning, no Klaviyo signals" },
  radar: { label: "k:inventory decisions, intent forecast", detail: "Better planning plus Klaviyo intent signals" },
};

const COLUMNS = {
  policy: (p) => POLICY[p.policy]?.label ?? p.policy,
  lost: (p) => p.lost_revenue,
  stockout: (p) => p.stockout_days,
  stock: (p) => p.avg_stock_value,
  fill: (p) => p.fill_rate,
} satisfies Columns<PolicyTotals, string>;

function PolicyTable({ policies }: { policies: PolicyTotals[] }) {
  const { rows, sort } = useSort(policies, COLUMNS);
  return (
    <table className="table">
      <caption className="sr-only">Outcomes of each purchasing policy on the same demand</caption>
      <thead>
        <tr>
          <SortHeader column="policy" sort={sort}>
            Policy
          </SortHeader>
          <SortHeader column="lost" sort={sort} className="r">
            Lost revenue
          </SortHeader>
          <SortHeader column="stockout" sort={sort} className="r">
            Stockout days
          </SortHeader>
          <SortHeader column="stock" sort={sort} className="r">
            Avg stock value
          </SortHeader>
          <SortHeader column="fill" sort={sort} className="r">
            Fill rate
          </SortHeader>
        </tr>
      </thead>
      <tbody>
        {rows.map((p) => (
          <tr key={p.policy}>
            <th scope="row" className="cell-title">
              {POLICY[p.policy]?.label ?? p.policy}
              <div className="subtle">{POLICY[p.policy]?.detail}</div>
            </th>
            <td className="r">{formatCurrency(p.lost_revenue)}</td>
            <td className="r">{formatNumber(p.stockout_days)}</td>
            <td className="r">{formatCurrency(p.avg_stock_value)}</td>
            <td className="r">{formatPercent(p.fill_rate)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function ImpactContent({ data }: { data: Impact }) {
  return (
    <>
      <div className="grid g-4 section">
        <MetricCard
          label="Lost revenue avoided"
          value={formatCurrency(data.lost_revenue_saved)}
          delta="vs the sales-based reorder rule"
        />
        <MetricCard
          label="Stockout days avoided"
          value={formatNumber(data.stockout_days_avoided)}
          delta="Summed across products"
        />
        <MetricCard
          label="Stock value freed"
          value={formatCurrency(data.stock_value_freed)}
          delta="Lower average inventory"
        />
        <MetricCard
          label="From Klaviyo signals alone"
          value={formatCurrency(data.intent_revenue_saved)}
          delta="Same decisions, intent vs sales-only forecast"
        />
      </div>
      <Card className="section">
        <CardHead
          title="Same demand, three purchasing policies"
          sub="Every policy faces identical shoppers and lead times; only the reorder decisions differ"
        />
        <PolicyTable policies={data.policies} />
      </Card>
    </>
  );
}

/** Policy replay: what the forecast is worth in stockouts, lost revenue and stock. */
export function ImpactSection() {
  const impact = useImpact();
  return (
    <section aria-labelledby="impact-title">
      <h2 id="impact-title" className="section-title">
        What better decisions are worth
      </h2>
      <QueryState
        query={impact}
        loadingLabel="Replaying the store under each policy"
        unavailableTitle="Demo store only"
      >
        {(data) => <ImpactContent data={data} />}
      </QueryState>
    </section>
  );
}
