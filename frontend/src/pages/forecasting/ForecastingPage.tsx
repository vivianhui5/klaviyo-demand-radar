import { useBacktest, useForecasting } from "../../api/hooks";
import type { Backtest } from "../../api/types";
import { PageHeader } from "../../components/layout/PageHeader";
import { Callout } from "../../components/ui/Callout";
import { Card, CardBody, CardHead } from "../../components/ui/Card";
import { MetricCard } from "../../components/ui/MetricCard";
import { QueryState } from "../../components/ui/QueryState";
import { Tag } from "../../components/ui/Tag";
import { formatPercent } from "../../lib/format";
import { CategoryTable } from "./CategoryTable";
import { ImpactSection } from "./ImpactSection";
import { ImprovementChart } from "./ImprovementChart";
import { SignalLeadChart } from "./SignalLeadChart";
import { SignalPicker } from "./SignalPicker";

function BacktestContent({ data }: { data: Backtest }) {
  const { overall } = data;
  return (
    <>
      <div className="grid g-4 section">
        <MetricCard
          label="Forecast error, k:inventory"
          value={formatPercent(overall.radar)}
          delta={`Weighted MAPE, ${data.horizon_days}-day horizon`}
        />
        <MetricCard
          label="Forecast error, sales-only"
          value={formatPercent(overall.baseline)}
          delta="Recent daily sales × weekday pattern"
        />
        <MetricCard
          label="Error reduction"
          value={formatPercent(overall.improvement, 0)}
          delta="k:inventory vs sales-only, lower is better"
        />
        <MetricCard
          label="Backtest windows"
          value={data.origins}
          delta={`Scored against ${data.scored_against}`}
        />
      </div>
      <div className="grid g-main section">
        <Card>
          <CardHead
            title="Improvement over a sales-only forecast"
            sub="How much less error k:inventory makes than forecasting from past sales alone"
          />
          <CardBody>
            <ImprovementChart scores={[overall, ...data.by_category]} />
          </CardBody>
        </Card>
        <Card>
          <CardHead title="How early each signal moves" sub="Median days a signal leads orders" />
          <CardBody>
            <SignalLeadChart leads={data.leads} />
          </CardBody>
        </Card>
      </div>
      <Card className="section">
        <CardHead title="Accuracy by category" sub={`Rolling backtest, ${data.origins} windows of ${data.horizon_days} days`} />
        <CategoryTable scores={data.by_category} />
      </Card>
      <Callout icon="flask" title="Method.">
        For each product, k:inventory learns how much each Klaviyo signal converts to orders and how many
        days later, rebuilds demand hidden by stockouts from waitlist signups, and falls back to the
        sales-only trend when signals are weak. Every window is scored out of sample. The sales-only
        forecast is what most inventory tools do: average daily sales over the last 28 in-stock days,
        adjusted for the day of the week. Comparing against it shows what Klaviyo's shopper activity adds.
      </Callout>
    </>
  );
}

export function ForecastingPage() {
  const backtest = useBacktest();
  const forecasting = useForecasting();
  return (
    <>
      <PageHeader
        title="Forecasting"
        tag={<Tag meta={{ label: "Backtest", tone: "idle" }} />}
        description="Choose which Klaviyo events predict demand. We recommend the ones that move ahead of orders; test any mix on past data before you use it."
      />
      <QueryState query={forecasting} loadingLabel="Scoring your Klaviyo events">
        {(data) => <SignalPicker key={data.active.join()} data={data} />}
      </QueryState>
      <h2 className="section-title">Accuracy of the signals in use</h2>
      <QueryState
        query={backtest}
        loadingLabel="Running backtest"
        unavailableTitle="Not enough history yet"
      >
        {(data) => <BacktestContent data={data} />}
      </QueryState>
      <ImpactSection />
    </>
  );
}
