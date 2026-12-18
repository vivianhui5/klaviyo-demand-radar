import { useMemo, useState } from "react";

export type SortValue = string | number | null | undefined;
export type SortDir = "asc" | "desc";
export type Columns<T, K extends string> = Record<K, (row: T) => SortValue>;

export interface Sort<K extends string> {
  key: K | null;
  dir: SortDir;
  toggle: (key: K) => void;
}

const missing = (v: SortValue): v is null | undefined => v === null || v === undefined;

/** Rows ordered by one column. Missing values go last either way; ties keep their order. */
export function sortRows<T>(rows: readonly T[], value: (row: T) => SortValue, dir: SortDir): T[] {
  const sign = dir === "asc" ? 1 : -1;
  return [...rows].sort((ra, rb) => {
    const a = value(ra);
    const b = value(rb);
    if (missing(a) || missing(b)) return missing(a) === missing(b) ? 0 : missing(a) ? 1 : -1;
    const order =
      typeof a === "number" && typeof b === "number"
        ? a - b
        : String(a).localeCompare(String(b), undefined, { numeric: true });
    return sign * order;
  });
}

/** Numbers start high-to-low (biggest first), text starts A to Z. */
function firstDir<T>(rows: readonly T[], value: (row: T) => SortValue): SortDir {
  const sample = rows.map(value).find((v) => !missing(v));
  return typeof sample === "number" ? "desc" : "asc";
}

/**
 * Click-to-sort state for a table. ``columns`` should be a module-level
 * constant so the sorted rows are only recomputed when the data or sort changes.
 * With no column chosen, rows keep the order they came in.
 */
export function useSort<T, K extends string>(
  rows: readonly T[],
  columns: Columns<T, K>,
): { rows: readonly T[]; sort: Sort<K> } {
  const [state, setState] = useState<{ key: K | null; dir: SortDir }>({ key: null, dir: "asc" });
  const sorted = useMemo(
    () => (state.key === null ? rows : sortRows(rows, columns[state.key], state.dir)),
    [rows, columns, state],
  );
  const toggle = (key: K) => {
    setState((s) =>
      s.key === key
        ? { key, dir: s.dir === "asc" ? "desc" : "asc" }
        : { key, dir: firstDir(rows, columns[key]) },
    );
  };
  return { rows: sorted, sort: { key: state.key, dir: state.dir, toggle } };
}
