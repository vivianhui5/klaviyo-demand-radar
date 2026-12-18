import { useImpact } from "../../api/hooks";
import type { Impact, PolicyTotals } from "../../api/types";
import { Card, CardHead } from "../../components/ui/Card";
import { MetricCard } from "../../components/ui/MetricCard";
import { QueryState } from "../../components/ui/QueryState";
import { formatCurrency, formatNumber, formatPercent } from "../../lib/format";
import "../../components/ui/Table.css";

const POLICY: Record<string, { label: string; detail: string }> = {
  naive: { label: "Sales-based reorder rule", detail: "What most stores do today" },
  baseline: { label: "k:inventory decisions, sales-only forecast", detail: "Better planning, no Klaviyo signals" },
  radar: { label: "k:inventory decisions, intent forecast", detail: "Better planning plus Klaviyo intent signals" },
};

function PolicyTable({ policies }: { policies: PolicyTotals[] }) {
  return (
    <table className="table">
      <caption className="sr-only">Outcomes of each purchasing policy on the same demand</caption>
      <thead>
        <tr>
          <th scope="col">Policy</th>
          <th scope="col" className="r">Lost revenue</th>
          <th scope="col" className="r">Stockout days</th>
          <th scope="col" className="r">Avg stock value</th>
          <th scope="col" className="r">Fill rate</th>
        </tr>
      </thead>
      <tbody>
        {policies.map((p) => (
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
