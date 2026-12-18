import { useEffect, useRef } from "react";
import { ApiError } from "../../api/client";
import type { Action, RunResult } from "../../api/types";
import { runStatusMeta } from "../../lib/labels";
import { describeStep } from "../../lib/steps";
import { Button } from "../ui/Button";
import { Callout } from "../ui/Callout";
import { Icon } from "../ui/Icon";
import { Loading } from "../ui/QueryState";
import { Tag } from "../ui/Tag";
import "./RunResultDrawer.css";

export interface RunResultDrawerProps {
  open: boolean;
  actions: Action[];
  dryRun: boolean;
  isPending: boolean;
  error: Error | null;
  results: RunResult[] | undefined;
  onClose: () => void;
}

function ResultCard({ result, title }: { result: RunResult; title: string }) {
  return (
    <article className="result">
      <div className="result-head">
        <h3 className="result-title">{title}</h3>
        {/* A dry run that went through changed nothing, so it gets no status; a failure still shows. */}
        {!(result.dry_run && result.status === "succeeded") && (
          <Tag meta={runStatusMeta(result.status)} />
        )}
      </div>
      {result.steps.length > 0 && (
        <ol className="steps">
          {result.steps.map((step, i) => {
            const { title: stepTitle, details, link } = describeStep(step);
            return (
              <li key={i}>
                <div className="step-title">{stepTitle}</div>
                {link && (
                  <a className="step-link" href={link.href} target="_blank" rel="noreferrer">
                    {link.label}
                    <Icon name="external-link" />
                  </a>
                )}
                <dl className="kv">
                  {details.map(([label, value]) => (
                    <div key={label} className="kv-row">
                      <dt>{label}</dt>
                      <dd>{value}</dd>
                    </div>
                  ))}
                </dl>
              </li>
            );
          })}
        </ol>
      )}
      {result.status === "skipped" ? (
        <p className="subtle">This ran earlier today, so Klaviyo wasn't changed a second time.</p>
      ) : (
        result.error && <p className="result-error">{result.error}</p>
      )}
    </article>
  );
}

/** Side drawer (a modal <dialog>) listing what each run did, step by step. */
export function RunResultDrawer({
  open,
  actions,
  dryRun,
  isPending,
  error,
  results,
  onClose,
}: RunResultDrawerProps) {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  const titles = new Map(actions.map((a) => [a.key, a.title]));
  const heading = dryRun ? "Preview" : "Run results";

  return (
    <dialog
      ref={ref}
      className="drawer"
      aria-labelledby="run-drawer-title"
      onClose={onClose}
      data-tour="run-result"
    >
      <div className="drawer-inner">
        <div className="drawer-head">
          <h2 id="run-drawer-title">{heading}</h2>
          <Button variant="ghost" size="sm" icon="x" onClick={onClose} aria-label="Close" />
        </div>
        <div className="drawer-body">
          {isPending && <Loading label={dryRun ? "Previewing" : "Running"} />}
          {error && (
            <Callout tone="bad" icon="alert-circle" title="The run didn't go through.">
              {error instanceof ApiError ? error.detail : error.message}
            </Callout>
          )}
          {!isPending && results && (
            <>
              {dryRun && (
                <Callout tone="info" icon="eye" title="Dry run.">
                  Nothing was changed in Klaviyo. These are the steps a live run would take.
                </Callout>
              )}
              {results.map((result) => (
                <ResultCard
                  key={result.action_key}
                  result={result}
                  title={titles.get(result.action_key) ?? result.action_key}
                />
              ))}
            </>
          )}
        </div>
      </div>
    </dialog>
  );
}
