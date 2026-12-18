import { describe, expect, it } from "vitest";
import { sortRows } from "./sort";

interface Row {
  name: string;
  n: number | null;
}

const rows: Row[] = [
  { name: "SKU-10", n: 3 },
  { name: "SKU-9", n: null },
  { name: "SKU-2", n: 7 },
  { name: "SKU-1", n: 3 },
];

describe("sortRows", () => {
  it("orders numbers either way and keeps missing values last", () => {
    expect(sortRows(rows, (r) => r.n, "desc").map((r) => r.n)).toEqual([7, 3, 3, null]);
    expect(sortRows(rows, (r) => r.n, "asc").map((r) => r.n)).toEqual([3, 3, 7, null]);
  });

  it("keeps ties in their original order", () => {
    expect(sortRows(rows, (r) => r.n, "asc").map((r) => r.name)).toEqual([
      "SKU-10",
      "SKU-1",
      "SKU-2",
      "SKU-9",
    ]);
  });

  it("orders text naturally, so SKU-2 comes before SKU-10", () => {
    expect(sortRows(rows, (r) => r.name, "asc").map((r) => r.name)).toEqual([
      "SKU-1",
      "SKU-2",
      "SKU-9",
      "SKU-10",
    ]);
  });

  it("does not change the input", () => {
    const copy = [...rows];
    sortRows(rows, (r) => r.n, "asc");
    expect(rows).toEqual(copy);
  });
});
