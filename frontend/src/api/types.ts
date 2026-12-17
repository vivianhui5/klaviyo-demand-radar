/** Friendly names for the generated API types (see `npm run gen:api`). */
import type { components } from "./schema";

type Schemas = components["schemas"];

export type Overview = Schemas["Overview"];
export type Summary = Schemas["Summary"];
export type ProductRow = Schemas["ProductRow"];
export type ProductDetail = Schemas["ProductDetail"];
export type SignalModel = Schemas["SignalOut"];
export type History = Schemas["History"];
export type Forecast = Schemas["ForecastOut"];
export type Action = Schemas["ActionOut"];
export type RunRequest = Schemas["RunRequest"];
export type RunResult = Schemas["RunOut"];
export type ActivityEntry = Schemas["ActivityOut"];
export type Backtest = Schemas["BacktestOut"];
export type Score = Schemas["Score"];
export type PurchaseOrder = Schemas["PurchaseOrder"];

/** One step of an action run. Its fields depend on `step`. */
export type RunStep = RunResult["steps"][number];

/** `/health` is untyped in the OpenAPI document, so it is described here. */
export interface Health {
  status: string;
  version: string;
  klaviyo_configured: boolean;
  data_source: "demo" | "klaviyo" | (string & {});
}
