import { useId, useState } from "react";
import { useBacktest, useSaveSignals, useSignalEvaluation } from "../../api/hooks";
import type { Forecasting, ForecastSignal, UnusableMetric } from "../../api/types";
import { Button } from "../../components/ui/Button";
import { Callout } from "../../components/ui/Callout";
import { Card, CardHead } from "../../components/ui/Card";
import { SearchInput } from "../../components/ui/SearchInput";
import { SortHeader } from "../../components/ui/SortHeader";
import { Tag } from "../../components/ui/Tag";
import { formatNumber, formatPercent } from "../../lib/format";
import { leadRange, listLabels, normalize, sameSelection, strength, verdict } from "../../lib/signals";
import { useSort, type Columns } from "../../lib/sort";
import "../../components/ui/Table.css";
import "./Forecasting.css";

const RECOMMENDED = { label: "Recommended", tone: "ok", icon: "sparkles" } as const;
const IN_USE = { label: "In use", tone: "info" } as const;

function Recommendation({
  signals,
  usingIt,
  onUse,
}: {
  signals: ForecastSignal[];
  usingIt: boolean;
  onUse: () => void;
}) {
  if (signals.length === 0) {
    return (
      <Callout icon="info-circle" title="No event leads orders closely enough yet.">
        The forecast falls back to the sales trend until shoppers' activity says more.
      </Callout>
    );
  }
  const range = leadRange(signals);
  return (
    <div className="signal-suggest">
      <Callout tone="ok" icon="sparkles" title={`We suggest ${listLabels(signals)}.`}>
        {range ? `They move ${range} ahead of orders, ` : "They move ahead of orders, "}
        so they show demand coming before it reaches sales.
      </Callout>
      <Button variant={usingIt ? "default" : "primary"} size="sm" onClick={onUse} disabled={usingIt}>
        {usingIt ? "Selected" : "Use recommended"}
      </Button>
    </div>
  );
}

const COLUMNS = {
  event: (s) => s.label,
  shopperDays: (s) => s.shoppers,
  products: (s) => s.products,
  lead: (s) => s.lead_days,
  link: (s) => s.correlation,
} satisfies Columns<ForecastSignal, string>;

function SignalTable({
  signals,
  selected,
  onToggle,
}: {
  signals: ForecastSignal[];
  selected: Set<string>;
  onToggle: (key: string) => void;
}) {
  const { rows, sort } = useSort(signals, COLUMNS);
  return (
    <div className="table-scroll" data-tour="signal-table">
      <table className="table signal-table">
        <caption className="sr-only">Klaviyo events the forecast can use</caption>
        <thead>
          <tr>
            <th scope="col" className="col-check">
              <span className="sr-only">Use</span>
            </th>
            <SortHeader column="event" sort={sort}>
              Klaviyo event
            </SortHeader>
            <SortHeader column="shopperDays" sort={sort} className="r">
              Shopper-days
            </SortHeader>
            <SortHeader column="products" sort={sort} className="r">
              Products
            </SortHeader>
            <SortHeader column="lead" sort={sort} className="r">
              Leads orders by
            </SortHeader>
            <SortHeader column="link" sort={sort}>
              Link to orders
            </SortHeader>
            <th scope="col">What we found</th>
          </tr>
        </thead>
        <tbody>
          {signals.length === 0 && (
            <tr>
              <td colSpan={7} className="muted">
                No events match your search.
              </td>
            </tr>
          )}
          {rows.map((s) => {
            const id = `signal-${s.key}`;
            return (
              <tr key={s.key} className={selected.has(s.key) ? "is-selected" : undefined}>
                <td className="col-check">
                  <input
                    id={id}
                    type="checkbox"
                    checked={selected.has(s.key)}
                    onChange={() => { onToggle(s.key); }}
                  />
                </td>
                <th scope="row" className="cell-title">
                  <label htmlFor={id}>{s.label}</label>
                  <span className="signal-tags">
                    {s.recommended && <Tag meta={RECOMMENDED} />}
                    {s.active && <Tag meta={IN_USE} />}
                  </span>
                </th>
                <td className="r">{formatNumber(s.shoppers)}</td>
                <td className="r">{formatNumber(s.products)}</td>
                <td className="r">{s.lead_days == null ? "–" : `${s.lead_days} ${s.lead_days === 1 ? "day" : "days"}`}</td>
                <td>
                  <span className={`strength strength-${strength(s.correlation).toLowerCase()}`}>
                    {strength(s.correlation)}
                  </span>
                </td>
                <td className="muted signal-note">{s.note}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function TestResult({ tested, current }: { tested: string[]; current: number | undefined }) {
  const evaluation = useSignalEvaluation(tested);
  if (evaluation.isPending) return <p className="muted signal-result">Testing on past data…</p>;
  if (evaluation.isError) {
    return <p className="signal-result down">{evaluation.error.message}</p>;
  }
  const { overall } = evaluation.data.backtest;
  const v = current === undefined ? null : verdict(overall.radar, current);
  return (
    <div className="signal-result">
      <div>
        <div className="muted">This selection</div>
        <strong className="signal-result-figure">{formatPercent(overall.radar)} error</strong>
      </div>
      {current !== undefined && (
        <div>
          <div className="muted">Signals in use</div>
          <strong className="signal-result-figure">{formatPercent(current)} error</strong>
        </div>
      )}
      <div>
        <div className="muted">Sales only</div>
        <strong className="signal-result-figure">{formatPercent(overall.baseline)} error</strong>
      </div>
      {v && (
        <p className={v.better === null ? "muted" : v.better ? "up" : "down"}>{v.text}.</p>
      )}
    </div>
  );
}

function Unusable({ metrics }: { metrics: UnusableMetric[] }) {
  if (metrics.length === 0) return null;
  return (
    <details className="signal-unusable">
      <summary>
        {metrics.length} other Klaviyo {metrics.length === 1 ? "metric" : "metrics"} can't be used
      </summary>
      <ul>
        {metrics.map((m) => (
          <li key={m.metric}>
            <strong>{m.metric}</strong> <span className="muted">{m.reason}</span>
          </li>
        ))}
      </ul>
    </details>
  );
}

/** Choose the Klaviyo events the forecast learns from, test them, and save. */
export function SignalPicker({ data }: { data: Forecasting }) {
  const [selected, setSelected] = useState(() => new Set(data.active));
  const [tested, setTested] = useState<string[] | null>(null);
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const bodyId = useId();
  const current = useBacktest().data?.overall.radar;
  const save = useSaveSignals();

  const choice = normalize(selected);
  const recommended = data.signals.filter((s) => s.recommended);
  const unsaved = !sameSelection(choice, data.active);
  const toggle = (key: string) => {
    const next = new Set(selected);
    if (next.has(key)) next.delete(key);
    else next.add(key);
    setSelected(next);
  };

  const inUse = data.signals.filter((s) => s.active);
  const suggestion = sameSelection(data.recommended, data.active)
    ? " · matches our recommendation"
    : recommended.length > 0
      ? ` · we suggest ${listLabels(recommended)}`
      : "";
  const term = query.trim().toLowerCase();
  const shown = term
    ? data.signals.filter((s) => s.label.toLowerCase().includes(term))
    : data.signals;

  return (
    <Card className="section" tour="signals">
      <CardHead
        title="Signals"
        sub={`Using ${inUse.length ? listLabels(inUse) : "the sales trend only"}${suggestion}`}
        aside={
          <Button
            size="sm"
            icon={open ? "chevron-up" : "adjustments-horizontal"}
            aria-expanded={open}
            aria-controls={bodyId}
            data-tour="choose-signals"
            onClick={() => { setOpen(!open); }}
          >
            {open ? "Close" : "Choose signals"}
          </Button>
        }
      />
      <div id={bodyId} hidden={!open}>
        <div className="signal-body" data-tour="signal-recommend">
          <Recommendation
            signals={recommended}
            usingIt={sameSelection(choice, data.recommended)}
            onUse={() => { setSelected(new Set(data.recommended)); }}
          />
          <div className="signal-search">
            <SearchInput
              label="Search Klaviyo events"
              placeholder="Search events"
              value={query}
              onChange={setQuery}
            />
          </div>
        </div>
        <SignalTable signals={shown} selected={selected} onToggle={toggle} />
        <div className="signal-actions" data-tour="signal-actions">
          <span className="muted">
            {choice.length} of {data.signals.length} selected
            {unsaved && " · not saved"}
          </span>
          <Button
            icon="flask"
            size="sm"
            disabled={choice.length === 0}
            onClick={() => { setTested(choice); }}
          >
            Test accuracy
          </Button>
          <Button
            variant="primary"
            size="sm"
            disabled={!unsaved || choice.length === 0 || save.isPending}
            onClick={() => { save.mutate(choice); }}
          >
            {save.isPending ? "Saving…" : "Save and use"}
          </Button>
        </div>
        {save.isError && <p className="signal-result down">{save.error.message}</p>}
        {tested && <TestResult tested={tested} current={current} />}
        <Unusable metrics={data.unusable} />
      </div>
    </Card>
  );
}
