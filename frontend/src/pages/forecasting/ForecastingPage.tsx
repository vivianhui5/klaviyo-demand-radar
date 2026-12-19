import { useBacktest, useForecasting } from "../../api/hooks";
import type { Backtest } from "../../api/types";
import { PageHeader } from "../../components/layout/PageHeader";
import { Card, CardBody, CardHead } from "../../components/ui/Card";
import { Icon } from "../../components/ui/Icon";
import { MetricCard } from "../../components/ui/MetricCard";
import { QueryState } from "../../components/ui/QueryState";
import { Tag } from "../../components/ui/Tag";
import { formatPercent } from "../../lib/format";
import { listLabels } from "../../lib/signals";
import { CategoryTable } from "./CategoryTable";
import { ImpactSection } from "./ImpactSection";
import { ImprovementChart } from "./ImprovementChart";
import { SignalLeadChart } from "./SignalLeadChart";
import { SignalPicker } from "./SignalPicker";

function MethodNote({ data }: { data: Backtest }) {
  return (
    <details className="method-note">
      <summary>
        <Icon name="info-circle" />
        How we measure this
      </summary>
      <div className="method-pop">
        <p>
          We hide the last {data.horizon_days} days, forecast them, and compare with what sold. We do
          this {data.origins} times from different points in the past, and score against{" "}
          {data.scored_against}. Error is the weighted average miss per product, so a 20% error means
          the forecast was off by a fifth of what sold.
        </p>
        <p>
          The sales-only forecast is what most inventory tools use: average daily sales over the last 28
          in-stock days, adjusted for the day of the week. k:inventory learns how much each Klaviyo event
          turns into orders and how many days later, and falls back to the sales trend when the events
          say little.
        </p>
      </div>
    </details>
  );
}

function AccuracySummary({ data, using }: { data: Backtest; using: string | undefined }) {
  const { overall } = data;
  return (
    <div className="grid g-2 section" data-tour="accuracy">
      <MetricCard
        label="Improvement from Klaviyo events"
        value={formatPercent(overall.improvement, 0)}
        delta={using ? `Less error, using ${using}` : "Less error than sales alone"}
      />
      <MetricCard
        label={`Forecast error, next ${data.horizon_days} days`}
        value={formatPercent(overall.radar)}
        delta={`vs ${formatPercent(overall.baseline)} forecasting from sales alone`}
      />
    </div>
  );
}

function AccuracyDetails({ data }: { data: Backtest }) {
  const { overall } = data;
  return (
    <>
      <div className="grid g-main section">
        <Card tour="improvement-chart">
          <CardHead
            title="Improvement over a sales-only forecast"
            sub="How much less error k:inventory makes than forecasting from past sales alone"
          />
          <CardBody>
            <ImprovementChart scores={[overall, ...data.by_category]} />
          </CardBody>
        </Card>
        <Card tour="lead-chart">
          <CardHead title="How early each signal moves" sub="Median days a signal leads orders" />
          <CardBody>
            <SignalLeadChart leads={data.leads} />
          </CardBody>
        </Card>
      </div>
      <Card className="section">
        <CardHead title="Accuracy by category" sub="Forecast error by category, lower is better" />
        <CategoryTable scores={data.by_category} />
      </Card>
    </>
  );
}

export function ForecastingPage() {
  const backtest = useBacktest();
  const forecasting = useForecasting();
  const active = forecasting.data?.signals.filter((s) => s.active);
  const using = active?.length ? listLabels(active) : undefined;
  return (
    <>
      <PageHeader
        title="Forecasting"
        tag={<Tag meta={{ label: "Backtest", tone: "idle" }} />}
        description="Choose which Klaviyo events predict demand. We recommend the ones that move ahead of orders; test any mix on past data before you use it."
      />
      <div className="section-head">
        <h2 className="section-title">Accuracy of the signals in use</h2>
        {backtest.data && <MethodNote data={backtest.data} />}
      </div>
      <QueryState
        query={backtest}
        loadingLabel="Running backtest"
        unavailableTitle="Not enough history yet"
      >
        {(data) => <AccuracySummary data={data} using={using} />}
      </QueryState>
      <QueryState query={forecasting} loadingLabel="Scoring your Klaviyo events">
        {(data) => <SignalPicker key={data.active.join()} data={data} />}
      </QueryState>
      {backtest.data && <AccuracyDetails data={backtest.data} />}
      <ImpactSection />
    </>
  );
}
