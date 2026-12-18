import type { Score } from "../../api/types";
import { formatPercent } from "../../lib/format";
import "../../components/ui/Table.css";

export function CategoryTable({ scores }: { scores: Score[] }) {
  return (
    <table className="table">
      <caption className="sr-only">Forecast error by category</caption>
      <thead>
        <tr>
          <th scope="col">Category</th>
          <th scope="col" className="r">
            k:inventory error
          </th>
          <th scope="col" className="r">
            Sales-only error
          </th>
          <th scope="col" className="r">
            Error reduction
          </th>
        </tr>
      </thead>
      <tbody>
        {scores.map((score) => (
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
