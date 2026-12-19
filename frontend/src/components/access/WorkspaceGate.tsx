import type { ReactNode } from "react";
import { OAUTH_START_URL } from "../../api/client";
import { useChooseWorkspace, useConnection } from "../../api/hooks";
import { Button } from "../ui/Button";
import { Icon } from "../ui/Icon";
import { Tag } from "../ui/Tag";
import "./AccessGate.css";

const OAUTH_ERRORS: Record<string, string> = {
  access_denied: "Connecting was cancelled in Klaviyo.",
  invalid_state: "That sign-in link expired or was already used. Try again.",
  account_unknown: "Klaviyo didn't say which account it was. Try again.",
};

/**
 * First screen for a new visitor: explore the shared demo store, or connect
 * their own Klaviyo account, which only their browser can then open.
 * Skipped when the server has no OAuth app (local development): there's
 * nothing to choose, so the demo store opens straight away.
 */
export function WorkspaceGate({ children }: { children: ReactNode }) {
  const connection = useConnection();
  const choose = useChooseWorkspace();

  if (connection.isPending) return null;
  const data = connection.data;
  if (!data?.oauth_configured || data.chosen) return <>{children}</>;

  const error = new URLSearchParams(window.location.search).get("error");
  return (
    <main className="gate">
      <div className="welcome">
        <div className="gate-brand">k:inventory</div>
        <h1>See what your shoppers want before they buy it</h1>
        <p className="welcome-lede">
          k:inventory forecasts demand from Klaviyo activity and acts on it before you sell out or
          overstock. Pick a store to start.
        </p>
        {error && (
          <p className="gate-error" role="alert">
            Couldn't connect: {OAUTH_ERRORS[error] ?? `Klaviyo returned “${error}”.`}
          </p>
        )}
        <div className="welcome-options">
          <section className="welcome-option">
            <div className="welcome-option-head">
              <Icon name="building-store" />
              <Tag meta={{ label: "Recommended", tone: "ok" }} />
            </div>
            <h2>Explore the demo store</h2>
            <p>
              A sample store with six months of shopper activity in a real Klaviyo account. Run
              any action and see what it creates.
            </p>
            <p className="subtle">Shared by everyone trying k:inventory.</p>
            <Button
              variant="primary"
              disabled={choose.isPending}
              onClick={() => {
                choose.mutate("demo");
              }}
            >
              {choose.isPending ? "Opening…" : "Explore the demo store"}
            </Button>
          </section>
          <section className="welcome-option">
            <Icon name="plug-connected" />
            <h2>Connect your Klaviyo store</h2>
            <p>
              Forecasts and actions for your own products. You approve the permissions on
              Klaviyo's consent screen.
            </p>
            <p className="subtle">
              Only you can see it. Disconnect any time and k:inventory deletes what it kept.
            </p>
            <a className="btn btn-default" href={OAUTH_START_URL}>
              <Icon name="plug-connected" />
              Connect with Klaviyo
            </a>
          </section>
        </div>
      </div>
    </main>
  );
}
