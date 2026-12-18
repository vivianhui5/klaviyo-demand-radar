import type { Score } from "../../api/types";
import { SortHeader } from "../../components/ui/SortHeader";
import { formatPercent } from "../../lib/format";
import { useSort, type Columns } from "../../lib/sort";
import "../../components/ui/Table.css";

const COLUMNS = {
  category: (s) => s.group,
  radar: (s) => s.radar,
  baseline: (s) => s.baseline,
  improvement: (s) => s.improvement,
} satisfies Columns<Score, string>;

export function CategoryTable({ scores }: { scores: Score[] }) {
  const { rows, sort } = useSort(scores, COLUMNS);
  return (
    <table className="table">
      <caption className="sr-only">Forecast error by category</caption>
      <thead>
        <tr>
          <SortHeader column="category" sort={sort}>
            Category
          </SortHeader>
          <SortHeader column="radar" sort={sort} className="r">
            k:inventory error
          </SortHeader>
          <SortHeader column="baseline" sort={sort} className="r">
            Sales-only error
          </SortHeader>
          <SortHeader column="improvement" sort={sort} className="r">
            Error reduction
          </SortHeader>
        </tr>
      </thead>
      <tbody>
        {rows.map((score) => (
          <tr key={score.group}>
            <th scope="row" className="cell-title">
              {score.group}
            </th>
            <td className="r">{formatPercent(score.radar)}</td>
            <td className="r">{formatPercent(score.baseline)}</td>
            <td className={score.improvement >= 0 ? "r up" : "r down"}>
              {formatPercent(score.improvement, 0)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
