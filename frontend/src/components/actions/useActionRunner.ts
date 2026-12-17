import { useState } from "react";
import { useRunActions } from "../../api/hooks";
import type { Action } from "../../api/types";
import type { RunResultDrawerProps } from "./RunResultDrawer";

/**
 * Runs actions and keeps the result drawer's state. Spread `drawer` into a
 * <RunResultDrawer> rendered once on the page.
 */
export function useActionRunner() {
  const mutation = useRunActions();
  const [batch, setBatch] = useState<{ actions: Action[]; dryRun: boolean } | null>(null);

  function run(actions: Action[], dryRun: boolean) {
    setBatch({ actions, dryRun });
    mutation.mutate({ keys: actions.map((a) => a.key), dry_run: dryRun });
  }

  const drawer: RunResultDrawerProps = {
    open: batch !== null,
    actions: batch?.actions ?? [],
    dryRun: batch?.dryRun ?? true,
    isPending: mutation.isPending,
    error: mutation.error,
    results: mutation.data,
    onClose: () => {
      setBatch(null);
    },
  };

  return { run, busy: mutation.isPending, drawer };
}
