import type { ReactNode } from "react";
import type { Summary } from "../../api/types";
import { formatCurrency } from "../../lib/format";
import type { Side } from "./placement";
import { ClickHint, Stat } from "./TourText";

export const CHAPTERS = ["Connect", "See", "Plan", "Act", "Order"] as const;

/** What a step's text and route can depend on: live figures and the product the user opened. */
export interface TourContext {
  summary: Summary | undefined;
  productPath: string;
}

export interface TourStep {
  chapter: number;
  /** Short location label above the title. */
  where: string;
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
  /** Remember the link inside the target as the product the next steps are about. */
  remembersProduct?: boolean;
  next?: string;
  wide?: boolean;
}

export const STEPS: TourStep[] = [
  // ---- Connect
  {
    chapter: 0,
    route: "/connect",
    where: "Welcome",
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
    where: "Klaviyo connection",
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
    where: "Klaviyo connection",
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
    where: "Next: See",
    title: "Now, what does Klaviyo say about your stock?",
    body: () => <ClickHint>Click Products</ClickHint>,
    next: "Go to Products",
  },
  {
    chapter: 1,
    route: "/",
    target: "summary",
    place: "below",
    where: "Products",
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
    remembersProduct: true,
    where: "Products",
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
    where: "Product",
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
    where: "Product",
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
    where: "Next: Plan",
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
    where: "Forecasting",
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
    target: "signals",
    place: "below",
    where: "Forecasting",
    title: "Only the events that help",
    body: () => (
      <p>
        Every Klaviyo event in your account is tested. We add them one at a time and stop when the
        next one doesn't make the forecast better. Use the recommendation or pick your own.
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
    where: "Next: Act",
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
    where: "Klaviyo actions",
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
    where: "Klaviyo actions",
    title: "One product, its actions stacked",
    body: () => (
      <p>
        Each product shows its stock situation once, with its Klaviyo actions underneath and the
        sales they should keep. Open an action to see each step. Preview shows it without touching
        Klaviyo; Run creates the list, catalog fields and email flow, with the flow as a{" "}
        <b>draft</b> until you set it live.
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
    where: "Next: Order",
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
    where: "Purchase orders",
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
    target: "po-table",
    place: "below",
    where: "Purchase orders",
    title: "Send it to the supplier",
    body: () => (
      <p>
        Open a supplier to see each product and why that quantity, then copy a ready-to-send email
        or download the order as a PDF.
      </p>
    ),
  },
  {
    chapter: 4,
    route: "/",
    where: "That's the tour",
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
