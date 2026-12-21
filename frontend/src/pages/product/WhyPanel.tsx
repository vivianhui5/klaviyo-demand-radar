import type { ProductDetail, SignalModel } from "../../api/types";
import { Card, CardBody, CardHead } from "../../components/ui/Card";
import { Callout } from "../../components/ui/Callout";
import { formatNumber, formatPercent } from "../../lib/format";
import { signalLabel } from "../../lib/labels";
import { strength } from "../../lib/signals";
import { correlationOf, strongest, sumFirst, sumLast, trendSentence } from "./explain";
import "./WhyPanel.css";

/** Window for recent signal volume, matching the forecast's two-week view. */
const RECENT_DAYS = 14;
const FORECAST_DAYS = 30;

function SignalRow({ signal, detail }: { signal: SignalModel; detail: ProductDetail }) {
  const recent = sumLast(detail.history.signals[signal.signal], RECENT_DAYS);
  const implied = sumFirst(detail.forecast.contributions[signal.signal], FORECAST_DAYS);
  const correlation = correlationOf(signal);
  return (
    <li className="signal">
      <div className="signal-head">
        <span className="signal-name">{signalLabel(signal.signal)}</span>
        <span className="muted">
          {signal.lead_days === 1 ? "1 day" : `${signal.lead_days} days`} ahead of orders
        </span>
      </div>
      <div className="track" aria-hidden="true">
        <div className="fill" style={{ width: formatPercent(correlation, 0) }} />
      </div>
      <p className="subtle">
        {strength(correlation)} link · {formatNumber(recent)} in the last {RECENT_DAYS} days
        · on its own points to about {formatNumber(implied)} orders in the next {FORECAST_DAYS} days
      </p>
    </li>
  );
}

function WaitlistNote({ detail }: { detail: ProductDetail }) {
  const signups = sumLast(detail.history.signals.back_in_stock, RECENT_DAYS);
  if (signups <= 0) return null;
  return (
    <>
      <hr className="divider" />
      <p className="subtle">
        {formatNumber(signups)} back-in-stock signups in the last {RECENT_DAYS} days. k:inventory counts
        them as demand the store could not fill while the product was out of stock.
      </p>
    </>
  );
}

export function WhyPanel({ detail }: { detail: ProductDetail }) {
  const { model, product } = detail;
  const signals = [...(model?.signals ?? [])].sort((a, b) => b.strength - a.strength);
  const top = strongest(signals);

  return (
    <Card tour="why">
      <CardHead
        title="Why k:inventory thinks so"
        sub="Klaviyo signals that lead orders for this product, strongest first"
      />
      <CardBody>
        {model && top ? (
          <>
            <p className="why-lead">
              {trendSentence(product.surge_ratio)} Intent signals carry{" "}
              {formatPercent(model.intent_weight, 0)} of the weight in this forecast.{" "}
              {signalLabel(top.signal)} is the strongest signal: orders tend to follow about{" "}
              {top.lead_days} {top.lead_days === 1 ? "day" : "days"} later.
            </p>
            <ul className="signals">
              {signals.map((signal) => (
                <SignalRow key={signal.signal} signal={signal} detail={detail} />
              ))}
            </ul>
          </>
        ) : (
          <Callout icon="info-circle" title="Not enough intent history yet.">
            {trendSentence(product.surge_ratio)} Until signals build up, the forecast follows the
            sales trend.
          </Callout>
        )}
        <WaitlistNote detail={detail} />
      </CardBody>
    </Card>
  );
}
