import { useRouteError } from "react-router-dom";
import "../components/access/AccessGate.css";
import { Button } from "../components/ui/Button";
import { ErrorState } from "../components/ui/QueryState";
import { Icon } from "../components/ui/Icon";
import { useDocumentTitle } from "../hooks/useDocumentTitle";
import { isChunkLoadError } from "../lib/chunkError";

const reload = () => {
  window.location.reload();
};

function NewVersion() {
  return (
    <div className="state" role="alert">
      <Icon name="refresh" />
      <p className="state-title">A new version is available</p>
      <p>k:inventory was updated since this tab opened. Reload to get the latest version.</p>
      <Button size="sm" variant="primary" icon="refresh" onClick={reload}>
        Reload
      </Button>
    </div>
  );
}

/**
 * What a route shows instead of a page that failed to render or load. Inside the
 * app shell by default; `standalone` when the shell itself is what failed.
 */
export function RouteError({ standalone = false }: { standalone?: boolean }) {
  const error = useRouteError();
  useDocumentTitle("Something went wrong");
  const content = isChunkLoadError(error) ? (
    <NewVersion />
  ) : (
    <ErrorState
      error={error instanceof Error ? error : new Error("Something unexpected happened.")}
      onRetry={reload}
    />
  );
  if (!standalone) return content;
  return (
    <main className="gate">
      <div className="gate-card">{content}</div>
    </main>
  );
}
