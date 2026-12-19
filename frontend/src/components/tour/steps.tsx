import type { ReactNode } from "react";
import type { Summary } from "../../api/types";
import { formatCurrency } from "../../lib/format";
import type { Side } from "./placement";
import { ClickHint } from "./TourText";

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
          Shoppers tell Klaviyo what they want before they buy. They <b>view</b> products,{" "}
          <b>save them to wishlists</b> and <b>add them to cart</b>. k:inventory turns those
          events into a <b>30-day demand forecast</b> for every product, then helps you act on it.
        </p>
        <p>
          We'll follow one store from connecting Klaviyo to sending a purchase order. Hide the tour
          whenever you want to look around.
        </p>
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
        <b>One sign-in</b> and your catalog and shopper events start syncing. No CSV exports, no
        code, nothing to install in your store.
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
        It <b>reads</b> your catalog and events. It only <b>writes</b> what you approve, and emails
        are always created as <b>drafts</b> that stay off until you turn them on.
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
    title: "Now, see what's coming",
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
            <b>{summary.short + summary.sold_out} products</b> will sell out before new stock can
            arrive. That's <b>{formatCurrency(summary.revenue_at_risk)}</b> of demand at risk.
          </p>
          <p>
            Another <b>{summary.overstock}</b> have too much stock, with{" "}
            <b>{formatCurrency(summary.excess_capital)}</b> sitting on shelves.
          </p>
        </>
      ) : (
        <p>
          Products that will <b>sell out</b>, products with <b>too much stock</b>, and the money on
          the line for each.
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
    title: "Start with the biggest risk",
    body: () => (
      <>
        <p>
          Products are sorted by <b>money at stake</b>. Open the top one.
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
    title: "Where this product stands",
    body: () => (
      <p>
        One line on what's happening: <b>when it runs out</b>, when the next restock lands, and{" "}
        <b>what to do</b> about it.
      </p>
    ),
  },
  {
    chapter: 1,
    route: ({ productPath }) => productPath,
    target: "product-metrics",
    place: "below",
    title: "The numbers behind it",
    body: () => (
      <p>
        How long stock lasts, what's <b>on hand</b>, the <b>30-day forecast</b> compared with
        sales alone, and the <b>money at stake</b>.
      </p>
    ),
  },
  {
    chapter: 1,
    route: ({ productPath }) => productPath,
    target: "demand-chart",
    place: "right",
    title: "Demand shows up before sales do",
    body: () => (
      <p>
        The forecast with Klaviyo events, next to what <b>past sales alone</b> would predict. The
        gap is demand shoppers are already showing but <b>haven't bought yet</b>.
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
        Which Klaviyo events changed for this product, and <b>how many days ahead of orders</b>{" "}
        they usually run. Every number can be checked.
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
    title: "Can you trust it?",
    body: () => (
      <>
        <p>Before acting on a forecast, check how accurate it's been.</p>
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
    title: "Tested on your own past sales",
    body: () => (
      <p>
        We replay the last few months, forecasting each day from only what was known then, and
        compare with what actually sold. This is how much <b>less error</b> you get with Klaviyo
        events than with past sales alone.
      </p>
    ),
  },
  {
    chapter: 2,
    route: "/forecasting",
    target: "choose-signals",
    place: "below",
    click: true,
    title: "Pick which events to use",
    body: () => (
      <>
        <p>
          Any Klaviyo event in your account can feed the forecast. Open the picker to see how each
          one scores.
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
    title: "Start with our pick",
    body: () => (
      <p>
        We add events one at a time and stop when the next one <b>doesn't improve accuracy</b>.{" "}
        <b>Use recommended</b> ticks exactly those.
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
        For each event: the forecast's <b>accuracy</b> with it, how many <b>shoppers and products</b>{" "}
        it covers, and how many <b>days ahead</b> of orders it runs.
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
        <b>Test accuracy</b> replays your past sales with the events you ticked and changes
        nothing. <b>Save and use</b> re-forecasts every product with them.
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
        How much <b>less error</b> the forecast makes than past sales alone, overall and for{" "}
        <b>each category</b>.
      </p>
    ),
  },
  {
    chapter: 2,
    route: "/forecasting",
    target: "lead-chart",
    place: "left",
    title: "How much warning you get",
    body: () => (
      <p>
        How many <b>days before orders</b> each event usually moves. The earlier it moves, the more
        time you have to act.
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
        <p>The forecast tells you what's coming. Klaviyo actions change it.</p>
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
      <>
        <p>
          <b>Slow down</b> products about to sell out. <b>Sell more</b> of what's overstocked.{" "}
          <b>Win back</b> shoppers for what's already sold out.
        </p>
        <p>
          <b>Done</b> and <b>Skipped</b> keep track of what you've handled.
        </p>
      </>
    ),
  },
  {
    chapter: 3,
    route: "/actions",
    target: ["first-action", "action-tabs"],
    place: "below",
    title: "One product, all its actions",
    body: () => (
      <p>
        Each product shows its stock once, with its actions underneath and the{" "}
        <b>sales they should bring in</b>. The biggest is first.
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
        <p>Nothing runs before you've seen what it does.</p>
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
        <b>Why</b> it was suggested, <b>each step</b> it takes in Klaviyo, the email it drafts, and
        the <b>sales</b> it should bring in. The last line lists exactly what changes in your
        account.
      </p>
    ),
  },
  {
    chapter: 3,
    route: "/actions",
    target: "action-preview",
    place: "left",
    click: true,
    title: "Preview it",
    body: () => (
      <>
        <p>
          <b>Preview</b> walks through every step <b>without changing anything</b> in Klaviyo.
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
    title: "Exactly what Run would do",
    body: () => (
      <p>
        The list it would build, the catalog fields it would set and the email it would draft.{" "}
        <b>Run</b> does it for real, the email stays a <b>draft</b> until you turn it on, and{" "}
        <b>Done</b> links straight to each one in Klaviyo.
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
        Every short product gets a draft order, <b>one per supplier</b>, sized to last until the
        delivery after this one. <b>Needed sooner</b> flags anything that would sell out before a
        normal delivery.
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
        <p>One row per supplier, with units, cost and when it arrives.</p>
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
        Each product with <b>how many to order</b>, the cost and <b>when it lands</b>.{" "}
        <b>Needed sooner</b> marks the ones to rush.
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
        The email is written from the order. <b>Copy it</b> or open it in your mail app, and attach
        the order with <b>Download PDF</b> at the top.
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
          k:inventory syncs with Klaviyo <b>daily</b>, so the forecast, the actions and the orders
          keep up as shoppers change their minds.
        </p>
        <p className="subtle">
          Replay it any time from <b>Take the tour</b> in the sidebar.
        </p>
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
