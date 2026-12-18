import type { ReactNode } from "react";
import type { Sort } from "../../lib/sort";
import { Icon } from "./Icon";

interface SortHeaderProps<K extends string> {
  column: K;
  sort: Sort<K>;
  children: ReactNode;
  className?: string;
}

/** A column header that sorts the table by its column; click again to reverse. */
export function SortHeader<K extends string>({ column, sort, children, className }: SortHeaderProps<K>) {
  const active = sort.key === column;
  const icon = !active ? "arrows-sort" : sort.dir === "asc" ? "arrow-up" : "arrow-down";
  return (
    <th
      scope="col"
      className={className}
      aria-sort={active ? (sort.dir === "asc" ? "ascending" : "descending") : undefined}
    >
      <button
        type="button"
        className={active ? "sort-btn is-active" : "sort-btn"}
        onClick={() => {
          sort.toggle(column);
        }}
      >
        {children}
        <Icon name={icon} className="sort-icon" />
      </button>
    </th>
  );
}
