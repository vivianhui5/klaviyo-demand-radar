import { Fragment } from "react";
import "./Tabs.css";

interface TabOption<T extends string> {
  id: T;
  label: string;
  count?: number;
  /** Draw a divider before this tab, to separate two sets of tabs in one bar. */
  divider?: boolean;
}

interface TabsProps<T extends string> {
  label: string;
  options: TabOption<T>[];
  value: T;
  onChange: (id: T) => void;
}

/** Klaviyo-style tab bar used as a filter: a group of toggle buttons. */
export function Tabs<T extends string>({ label, options, value, onChange }: TabsProps<T>) {
  return (
    <div className="tabs" role="group" aria-label={label}>
      {options.map((option) => (
        <Fragment key={option.id}>
          {option.divider && <span className="tab-divider" aria-hidden="true" />}
          <button
            type="button"
            className="tab"
            aria-pressed={option.id === value}
            onClick={() => {
              onChange(option.id);
            }}
          >
            {option.label}
            {option.count !== undefined && <span className="tab-count">{option.count}</span>}
          </button>
        </Fragment>
      ))}
    </div>
  );
}
