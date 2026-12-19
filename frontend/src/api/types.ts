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
export type SkipRequest = Schemas["SkipRequest"];
export type ActionBrief = Schemas["BriefOut"];
export type RunResult = Schemas["RunOut"];
export type ActivityEntry = Schemas["ActivityOut"];
export type Backtest = Schemas["BacktestOut"];
export type Score = Schemas["Score"];
export type Forecasting = Schemas["ForecastingOut"];
export type ForecastSignal = Schemas["ForecastSignalOut"];
export type UnusableMetric = Schemas["UnusableMetricOut"];
export type Evaluation = Schemas["EvaluationOut"];
export type PurchaseOrder = Schemas["PurchaseOrder"];

/** One step of an action run. Its fields depend on `step`. */
export type RunStep = RunResult["steps"][number];

export type Health = Schemas["Health"];
export type Access = Schemas["AccessOut"];
export type Connection = Schemas["ConnectionOut"];
export type Impact = Schemas["ImpactOut"];
export type PolicyTotals = Schemas["PolicyTotals"];

export type Status = ProductRow["status"];
export type Mode = Action["mode"];
export type ActionKind = Action["kind"];
