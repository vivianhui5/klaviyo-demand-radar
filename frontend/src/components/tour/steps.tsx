import type { ReactNode } from "react";
import type { Summary } from "../../api/types";
import { formatCurrency } from "../../lib/format";
import { ClickHint } from "./ClickHint";
import type { Side } from "./placement";

export const CHAPTERS = ["Connect", "See", "Plan", "Act", "Order"] as const;

/** What a step's text and route can depend on: live figures, and the product and order the user opened. */
export interface TourContext {
  summary: Summary | undefined;
  productPath: string;
  orderPath: string;
}

export interface TourStep {
  chapter: number;
  title: string;
  body: (ctx: TourContext) => ReactNode;
  /** Page to show; a function when it depends on context. Omit to stay put. */
  route?: string | ((ctx: TourContext) => string);
  /**
   * The `data-tour` id to spotlight, or several in order of preference (the first
   * one on the page wins, e.g. a card that may not exist, then its section).
   * Omit for a centred card.
   */
  target?: string | string[];
  place?: Side;
  /**
   * Navigation step: the tour continues when the user clicks the link inside the
   * target (or presses Next, which clicks it for them), so a recording shows how
   * you get around the app.
   */
  click?: boolean;
  /**
   * What to click first (`data-tour` id) so the target is showing, e.g. a collapsed
   * panel's toggle; one that is already open (`aria-expanded="true"`) is left alone.
   */
  opens?: string;
  /** Remember the link inside the target as the product or order the next steps are about. */
  remembers?: "productPath" | "orderPath";
  /** The step points into a modal dialog (the preview drawer); other steps close it. */
  inDialog?: boolean;
  next?: string;
  wide?: boolean;
}

export const STEPS: TourStep[] = [
  // ---- Connect
  {
    chapter: 0,
    route: "/connect",
    wide: true,
    title: "k:inventory",
    body: () => (
      <p>
        Shoppers show Klaviyo what they want <b>before they buy</b>. k:inventory turns that into a{" "}
        <b>demand forecast</b> for every product, then acts on it in Klaviyo.
      </p>
    ),
    next: "Start",
  },
  {
    chapter: 0,
    route: "/connect",
    target: "connect",
    place: "below",
    title: "The Connect page",
    body: () => (
      <p>
        <b>One sign-in</b> connects Klaviyo. It reads your catalog and shopper events, and any
        email it creates stays a <b>draft</b>.
      </p>
    ),
  },
  // ---- See
  {
    chapter: 1,
    route: "/connect",
    target: "nav-products",
    place: "right",
    click: true,
    title: "The Products page",
    body: () => (
      <>
        <p>
          Every product's <b>forecast</b>, <b>stock</b> and <b>risk</b> in one list.
        </p>
        <ClickHint>Click Products</ClickHint>
      </>
    ),
    next: "Go to Products",
  },
  {
    chapter: 1,
    route: "/",
    target: "summary",
    place: "below",
    title: "What's at stake",
    body: ({ summary }) =>
      summary ? (
        <p>
          <b>{summary.short + summary.sold_out} products</b> will sell out:{" "}
          <b>{formatCurrency(summary.revenue_at_risk)}</b> at risk. <b>{summary.overstock}</b> are
          overstocked.
        </p>
      ) : (
        <p>
          What will <b>sell out</b>, what's <b>overstocked</b>, and the money on the line.
        </p>
      ),
  },
  {
    chapter: 1,
    route: "/",
    target: "top-product",
    place: "below",
    click: true,
    remembers: "productPath",
    title: "Sorted by risk",
    body: () => (
      <>
        <p>
          The product with the most <b>money at stake</b> is first.
        </p>
        <ClickHint>Click the product</ClickHint>
      </>
    ),
    next: "Open product",
  },
  {
    chapter: 1,
    route: ({ productPath }) => productPath,
    target: "status-banner",
    place: "below",
    title: "The product page",
    body: () => (
      <p>
        It opens with <b>when it runs out</b> and <b>what to do</b> about it.
      </p>
    ),
  },
  {
    chapter: 1,
    route: ({ productPath }) => productPath,
    target: "demand-chart",
    place: "right",
    title: "Demand before sales",
    body: () => (
      <p>
        Klaviyo events show demand <b>before orders do</b>. The gap is what a sales-only forecast
        misses.
      </p>
    ),
  },
  // ---- Plan
  {
    chapter: 2,
    route: ({ productPath }) => productPath,
    target: "nav-forecasting",
    place: "right",
    click: true,
    title: "The Forecasting page",
    body: () => (
      <>
        <p>
          Proof the forecast works, and <b>which Klaviyo events</b> drive it.
        </p>
        <ClickHint>Click Forecasting</ClickHint>
      </>
    ),
    next: "Go to Forecasting",
  },
  {
    chapter: 2,
    route: "/forecasting",
    target: "accuracy",
    place: "below",
    title: "Tested on past sales",
    body: () => (
      <p>
        We replay past months and compare with what really sold: <b>less error</b> than sales
        alone.
      </p>
    ),
  },
  {
    chapter: 2,
    route: "/forecasting",
    target: "choose-signals",
    place: "below",
    click: true,
    title: "Choose the signals",
    body: () => (
      <>
        <p>Pick which Klaviyo events feed the forecast.</p>
        <ClickHint>Click Choose signals</ClickHint>
      </>
    ),
    next: "Choose signals",
  },
  {
    chapter: 2,
    route: "/forecasting",
    target: ["signal-recommend", "signals"],
    opens: "choose-signals",
    place: "below",
    title: "Use our pick",
    body: () => (
      <p>
        <b>Use recommended</b> keeps only the events that make it more accurate.
      </p>
    ),
  },
  {
    chapter: 2,
    route: "/forecasting",
    target: "improvement-chart",
    place: "right",
    title: "Better in every category",
    body: () => (
      <p>
        <b>Less error</b> overall and per category.
      </p>
    ),
  },
  {
    chapter: 2,
    route: "/forecasting",
    target: "lead-chart",
    place: "left",
    title: "Days of warning",
    body: () => (
      <p>
        How many <b>days before orders</b> each event moves.
      </p>
    ),
  },
  // ---- Act
  {
    chapter: 3,
    route: "/forecasting",
    target: "nav-actions",
    place: "right",
    click: true,
    title: "The Klaviyo actions page",
    body: () => (
      <>
        <p>
          Actions that <b>shape demand</b> to match your stock.
        </p>
        <ClickHint>Click Klaviyo actions</ClickHint>
      </>
    ),
    next: "Go to Klaviyo actions",
  },
  {
    chapter: 3,
    route: "/actions",
    target: ["first-action", "action-tabs"],
    place: "below",
    title: "One card per product",
    body: () => (
      <p>
        <b>Slow down</b> what's selling out, <b>sell more</b> of what's overstocked. Biggest
        payoff first.
      </p>
    ),
  },
  {
    chapter: 3,
    route: "/actions",
    target: "action-toggle",
    place: "right",
    click: true,
    title: "Open an action",
    body: () => <ClickHint>Click the arrow</ClickHint>,
    next: "Open it",
  },
  {
    chapter: 3,
    route: "/actions",
    target: ["action-details", "first-action"],
    opens: "action-toggle",
    place: "above",
    title: "Why it's suggested",
    body: () => (
      <p>
        <b>Why</b>, <b>each step</b> in Klaviyo, and the <b>sales</b> it should bring in.
      </p>
    ),
  },
  {
    chapter: 3,
    route: "/actions",
    target: "action-preview",
    place: "left",
    click: true,
    title: "Preview first",
    body: () => (
      <>
        <p>
          Shows every change <b>without making it</b>.
        </p>
        <ClickHint>Click Preview</ClickHint>
      </>
    ),
    next: "Preview it",
  },
  {
    chapter: 3,
    route: "/actions",
    target: "run-result",
    opens: "action-preview",
    inDialog: true,
    place: "left",
    title: "Exactly what Run does",
    body: () => (
      <p>
        The list, catalog fields and draft email <b>Run</b> would create in Klaviyo.
      </p>
    ),
  },
  // ---- Order
  {
    chapter: 4,
    route: "/actions",
    target: "nav-orders",
    place: "right",
    click: true,
    title: "The Purchase orders page",
    body: () => (
      <>
        <p>
          Short products still need stock, so orders are <b>drafted for you</b>.
        </p>
        <ClickHint>Click Purchase orders</ClickHint>
      </>
    ),
    next: "Go to Purchase orders",
  },
  {
    chapter: 4,
    route: "/purchase-orders",
    target: "top-order",
    place: "below",
    click: true,
    remembers: "orderPath",
    title: "One order per supplier",
    body: () => <ClickHint>Click the supplier</ClickHint>,
    next: "Open order",
  },
  {
    chapter: 4,
    route: ({ orderPath }) => orderPath,
    target: ["po-lines", "po-table"],
    place: "below",
    title: "Sized for you",
    body: () => (
      <p>
        <b>How many</b> to order and <b>when it lands</b>.
      </p>
    ),
  },
  {
    chapter: 4,
    route: ({ orderPath }) => orderPath,
    target: ["po-message", "po-table"],
    place: "above",
    title: "Send it",
    body: () => (
      <p>
        <b>Copy the email</b> and attach the <b>PDF</b>.
      </p>
    ),
  },
  {
    chapter: 4,
    route: "/",
    wide: true,
    title: "Every day",
    body: () => (
      <p>
        Forecasts, actions and orders follow Klaviyo <b>every day</b>. Replay this from{" "}
        <b>Take the tour</b>.
      </p>
    ),
    next: "Finish",
  },
];

export function routeOf(step: TourStep, ctx: TourContext): string | undefined {
  return typeof step.route === "function" ? step.route(ctx) : step.route;
}

export function stepAt(index: number): TourStep {
  const step = STEPS[index];
  if (!step) throw new RangeError(`No tour step ${index}`);
  return step;
}
