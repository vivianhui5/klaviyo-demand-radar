import type { TagMeta } from "../../lib/labels";
import { Icon } from "./Icon";
import "./Tag.css";

/** A status pill. Pass a `meta` from lib/labels, optionally overriding its label. */
export function Tag({ meta, label }: { meta: TagMeta; label?: string }) {
  return (
    <span className={`tag tag-${meta.tone}`}>
      {meta.icon && <Icon name={meta.icon} />}
      {label ?? meta.label}
    </span>
  );
}
