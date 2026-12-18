import type { ReactNode } from "react";
import type { Summary } from "../../api/types";
import { formatCurrency } from "../../lib/format";
import type { Side } from "./placement";
import { ClickHint, Stat } from "./TourText";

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
    title: "Stock decisions from what shoppers do in Klaviyo",
    body: () => (
      <>
        <p>
          Klaviyo sees what shoppers want before they buy: what they view, save to wishlists and
          add to cart. k:inventory turns those events into a 30-day demand forecast for every
          product, then acts on it in Klaviyo and with your suppliers.
        </p>
        <p>This tour follows one store from connecting Klaviyo to sending a purchase order.</p>
      </>
    ),
    next: "Start",
  },
  {
    chapter: 0,
    route: "/connect",
    target: "connect",
    place: "below",
    title: "First, connect Klaviyo",
    body: () => (
      <p>
        One Klaviyo sign-in. No CSV exports, no code, nothing to install in your store. Your
        catalog and shopper events start syncing right away.
      </p>
    ),
  },
  {
    chapter: 0,
    route: "/connect",
    target: "scopes",
    place: "left",
    title: "Only the access it needs",
    body: () => (
      <p>
        k:inventory reads your catalog and events. It writes only what you approve: catalog
        fields, lists, and emails as <b>draft</b> flows that stay off until you switch them on.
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
    title: "Now, what does Klaviyo say about your stock?",
    body: () => <ClickHint>Click Products</ClickHint>,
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
        <>
          <p>
            With Klaviyo events in the forecast, <Stat>{summary.short + summary.sold_out} products</Stat>{" "}
            will run out before new stock can arrive, putting <Stat>{formatCurrency(summary.revenue_at_risk)}</Stat>{" "}
            of demand at risk.
          </p>
          <p>
            {summary.overstock} others are overstocked, with {formatCurrency(summary.excess_capital)}{" "}
            sitting on shelves.
          </p>
        </>
      ) : (
        <p>Products that will sell out, and products with too much stock, with the money at stake.</p>
      ),
  },
  {
    chapter: 1,
    route: "/",
    target: "top-product",
    place: "below",
    click: true,
    remembers: "productPath",
    title: "Open the product with the most at stake",
    body: () => (
      <>
        <p>Products are ranked by the money on the line. Let's look at the top one.</p>
        <ClickHint>Click the product</ClickHint>
      </>
    ),
    next: "Open product",
  },
  {
    chapter: 1,
    route: ({ productPath }) => productPath,
    target: "demand-chart",
    place: "right",
    title: "Demand is coming before sales show it",
    body: () => (
      <p>
        The forecast with Klaviyo events, against what past sales alone would predict. The gap is
        demand that shoppers are signalling but haven't bought yet.
      </p>
    ),
  },
  {
    chapter: 1,
    route: ({ productPath }) => productPath,
    target: "why",
    place: "right",
    title: "Why the forecast moved",
    body: () => (
      <p>
        Which Klaviyo events changed for this product, and how far ahead of orders they usually
        run. No black box.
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
    title: "Can we trust this forecast?",
    body: () => (
      <>
        <p>Before acting on a forecast, check how accurate it is.</p>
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
    title: "Tested on your past sales",
    body: () => (
      <p>
        We replay the past few months: forecast from what was known each day, then compare with
        what actually sold. This is how much less error the Klaviyo events give than past sales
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
    title: "Choose which Klaviyo events to use",
    body: () => (
      <>
        <p>
          Every Klaviyo event in your account is a candidate signal. Open the picker to see how
          each one scores.
        </p>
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
    title: "Start from our recommendation",
    body: () => (
      <p>
        We add events one at a time and stop when the next one doesn't make the forecast more
        accurate. <b>Use recommended</b> ticks exactly those.
      </p>
    ),
  },
  {
    chapter: 2,
    route: "/forecasting",
    target: ["signal-table", "signals"],
    opens: "choose-signals",
    place: "above",
    title: "Every event, scored",
    body: () => (
      <p>
        How accurate the forecast is with each event, how many shoppers and products it covers, and
        how many days it runs ahead of orders. Tick the ones to use; search and sort to find them.
      </p>
    ),
  },
  {
    chapter: 2,
    route: "/forecasting",
    target: ["signal-actions", "signals"],
    opens: "choose-signals",
    place: "above",
    title: "Test before you switch",
    body: () => (
      <p>
        <b>Test accuracy</b> replays your past sales with the events you ticked, without changing
        anything. <b>Save and use</b> re-forecasts every product with them.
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
    title: "Now, act on it in Klaviyo",
    body: () => (
      <>
        <p>The forecast says what will happen. Klaviyo actions change it.</p>
        <ClickHint>Click Klaviyo actions</ClickHint>
      </>
    ),
    next: "Go to Klaviyo actions",
  },
  {
    chapter: 3,
    route: "/actions",
    target: "action-tabs",
    place: "below",
    title: "Three kinds of action",
    body: () => (
      <p>
        <b>Slow down</b>: products about to sell out. <b>Sell more</b>: products with too much
        stock. <b>Win back</b>: products already sold out. Done and Skipped keep track of what
        you've handled.
      </p>
    ),
  },
  {
    chapter: 3,
    route: "/actions",
    target: ["first-action", "action-tabs"],
    place: "below",
    title: "One product, its actions stacked",
    body: () => (
      <p>
        Each product shows its stock situation once, with its Klaviyo actions underneath and the
        sales they should keep. The biggest is first.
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
    body: () => (
      <>
        <p>Every action explains itself before you run it.</p>
        <ClickHint>Click the arrow</ClickHint>
      </>
    ),
    next: "Open it",
  },
  {
    chapter: 3,
    route: "/actions",
    target: ["action-details", "first-action"],
    opens: "action-toggle",
    place: "above",
    title: "Why, what happens, what it's worth",
    body: () => (
      <p>
        Which forecast triggered it, each step it takes in Klaviyo, the email it drafts, and the
        sales it should bring in. The badges list exactly what it changes in your account.
      </p>
    ),
  },
  {
    chapter: 3,
    route: "/actions",
    target: "action-preview",
    place: "left",
    click: true,
    title: "Preview before anything changes",
    body: () => (
      <>
        <p>Preview runs the action as a dry run: every step, nothing sent to Klaviyo.</p>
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
    title: "Exactly what Run would do",
    body: () => (
      <p>
        The list it would create, the catalog fields it would set and the email flow it would
        draft, with links into Klaviyo once it's live. <b>Run</b> does it for real, and the flow
        stays a <b>draft</b> until you switch it on.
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
    title: "Last, restock what's running out",
    body: () => (
      <>
        <p>Emails buy time, but short products still need stock.</p>
        <ClickHint>Click Purchase orders</ClickHint>
      </>
    ),
    next: "Go to Purchase orders",
  },
  {
    chapter: 4,
    route: "/purchase-orders",
    target: "po-summary",
    place: "below",
    title: "Orders, already drafted",
    body: () => (
      <p>
        Every short product gets a draft order, grouped one per supplier and sized to last until
        the delivery after this one. <b>Needed sooner</b> flags orders that would sell out before a
        normal delivery arrives.
      </p>
    ),
  },
  {
    chapter: 4,
    route: "/purchase-orders",
    target: "top-order",
    place: "below",
    click: true,
    remembers: "orderPath",
    title: "Open a supplier's order",
    body: () => (
      <>
        <p>One row per supplier: units, cost and when it would arrive.</p>
        <ClickHint>Click the supplier</ClickHint>
      </>
    ),
    next: "Open order",
  },
  {
    chapter: 4,
    route: ({ orderPath }) => orderPath,
    target: ["po-lines", "po-table"],
    place: "below",
    title: "Every product, sized for you",
    body: () => (
      <p>
        Each short product with the quantity to order, its cost and when it lands. <b>Needed
        sooner</b> marks the ones to rush.
      </p>
    ),
  },
  {
    chapter: 4,
    route: ({ orderPath }) => orderPath,
    target: ["po-message", "po-table"],
    place: "above",
    title: "Send it to the supplier",
    body: () => (
      <p>
        The email is written from the order. Copy it or open it in your mail app, and attach the
        order with <b>Download PDF</b> at the top.
      </p>
    ),
  },
  {
    chapter: 4,
    route: "/",
    wide: true,
    title: "From Klaviyo signal to action, every day",
    body: () => (
      <>
        <p>
          k:inventory re-syncs with Klaviyo daily, so the forecast, the actions and the orders keep
          up as shoppers change their minds.
        </p>
        <p className="subtle">Replay any time from Take the tour in the sidebar.</p>
      </>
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
