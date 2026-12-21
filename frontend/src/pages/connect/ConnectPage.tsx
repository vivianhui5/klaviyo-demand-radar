import { useSearchParams } from "react-router-dom";
import { OAUTH_START_URL } from "../../api/client";
import {
  useChooseWorkspace,
  useConnection,
  useDisconnect,
  useHealth,
  useLiveEnabled,
  useStoreKind,
} from "../../api/hooks";
import type { Connection, Health } from "../../api/types";
import { formatDateTime } from "../../lib/format";
import { PageHeader } from "../../components/layout/PageHeader";
import { Button } from "../../components/ui/Button";
import { Callout } from "../../components/ui/Callout";
import { Card, CardBody, CardHead } from "../../components/ui/Card";
import { Icon } from "../../components/ui/Icon";
import { QueryState } from "../../components/ui/QueryState";
import { Tag } from "../../components/ui/Tag";
import "./ConnectPage.css";

// What happens after connecting, in order. The last step stays with the merchant on purpose.
const STEPS = ["Connect Klaviyo", "Read your data", "Review actions", "Switch on emails in Klaviyo"];

// Mirrors backend/src/demand_radar/oauth/flow.py SCOPES: least privilege, nothing unused.
const SCOPES = [
  { icon: "package", name: "Catalogs", use: "Read items and stock; write k:inventory fields to items", access: "read, write" },
  { icon: "activity", name: "Events and metrics", use: "Read the intent signals k:inventory forecasts from", access: "read" },
  { icon: "users-group", name: "Lists and profiles", use: "Put each action's audience in a list for your flows", access: "read, write" },
  { icon: "mail", name: "Flows and templates", use: "Create each action's email as a draft flow you switch on", access: "read, write" },
  { icon: "building-store", name: "Account", use: "Show which account is connected", access: "read" },
];

const OAUTH_ERRORS: Record<string, string> = {
  access_denied: "Connection was cancelled in Klaviyo.",
  invalid_state: "That sign-in link expired or was already used. Try connecting again.",
  account_unknown: "Klaviyo didn't say which account it was. Try connecting again.",
};

function ConnectButtons({ connection }: { connection: Connection | undefined }) {
  const disconnect = useDisconnect();
  const choose = useChooseWorkspace();
  if (connection?.workspace === "account") {
    return (
      <Button
        icon="plug-connected-x"
        disabled={disconnect.isPending}
        onClick={() => {
          disconnect.mutate();
        }}
      >
        {disconnect.isPending ? "Disconnecting…" : "Disconnect"}
      </Button>
    );
  }
  if (!connection?.oauth_configured) {
    return (
      <Button variant="primary" icon="plug-connected" disabled>
        Connect with Klaviyo
      </Button>
    );
  }
  return (
    <div className="connect-buttons">
      <Button
        variant="ghost"
        disabled={choose.isPending}
        onClick={() => {
          choose.mutate("none");
        }}
      >
        Back to start
      </Button>
      <a className="btn btn-primary" href={OAUTH_START_URL}>
        <Icon name="plug-connected" />
        Connect your store
      </a>
    </div>
  );
}

function SourceCard({ health, connection }: { health: Health; connection?: Connection }) {
  const kind = useStoreKind();
  const own = kind === "account";
  const liveEnabled = useLiveEnabled();
  const footnote = own
    ? "Only this browser can open your store. Disconnecting revokes k:inventory's access in Klaviyo and deletes what it kept."
    : connection?.oauth_configured
      ? "The demo store is shared by everyone trying k:inventory. Connect your own to see your products; only you will see it."
      : "Sign-in isn't set up on this server, so you're viewing the demo store.";
  return (
    <Card>
      <CardHead
        title="Current data source"
        aside={
          kind && (
            <Tag
              meta={
                own
                  ? { label: "Your store", tone: "ok", icon: "circle-check" }
                  : { label: "Demo store", tone: "idle", icon: "flask" }
              }
            />
          )
        }
      />
      <CardBody>
        <dl className="kv">
          <div className="kv-row">
            <dt>Data</dt>
            <dd>
              {kind === undefined
                ? "Checking…"
                : own
                  ? (connection?.account_name ?? "Your Klaviyo account")
                  : kind === "simulated"
                    ? "Simulated store (Monday's Best)"
                    : "Demo store in a Klaviyo test account"}
            </dd>
          </div>
          {own && connection?.connected_at && (
            <div className="kv-row">
              <dt>Connected</dt>
              <dd>{formatDateTime(connection.connected_at)}</dd>
            </div>
          )}
          <div className="kv-row">
            <dt>Live action runs</dt>
            <dd>{liveEnabled ? "Available" : "Off: previews only"}</dd>
          </div>
          <div className="kv-row">
            <dt>API version</dt>
            <dd>{health.version}</dd>
          </div>
        </dl>
      </CardBody>
      <div className="connect-foot">
        <p className="subtle">{footnote}</p>
        <ConnectButtons connection={connection} />
      </div>
    </Card>
  );
}

export function ConnectPage() {
  const health = useHealth();
  const connection = useConnection();
  const [params] = useSearchParams();
  const error = params.get("error");
  return (
    <>
      <PageHeader
        title="Klaviyo connection"
        description="k:inventory connects with OAuth. It reads your catalog and events. For the actions you approve, it writes catalog fields and lists, and creates emails as draft flows that stay off until you switch them on in Klaviyo."
      />
      <ol className="stepper" aria-label="How connecting works">
        {STEPS.map((step, i) => (
          <li key={step}>
            <span className="stepper-n" aria-hidden="true">
              {i + 1}
            </span>
            {step}
          </li>
        ))}
      </ol>
      <div className="grid g-main">
        <div className="stack" data-tour="connect">
          <QueryState query={health} loadingLabel="Checking connection">
            {(data) => (
              <>
                {params.get("connected") && (
                  <Callout tone="ok" icon="circle-check" title="Klaviyo connected.">
                    k:inventory is reading your account. The first time takes a few minutes; pages fill in when it's done.
                  </Callout>
                )}
                {error && (
                  <Callout tone="bad" icon="alert-circle" title="Couldn't connect.">
                    {OAUTH_ERRORS[error] ?? `Klaviyo returned “${error}”.`}
                  </Callout>
                )}
                <SourceCard health={data} connection={connection.data} />
              </>
            )}
          </QueryState>
        </div>
        <Card className="align-start" tour="scopes">
          <CardHead title="Permissions" sub="OAuth scopes k:inventory will ask for" />
          <CardBody>
            <ul className="scopes">
              {SCOPES.map((scope) => (
                <li key={scope.name} className="scope">
                  <Icon name={scope.icon} />
                  <div>
                    <div className="scope-name">{scope.name}</div>
                    <div className="subtle">{scope.use}</div>
                  </div>
                  <span className="kbadge">{scope.access}</span>
                </li>
              ))}
            </ul>
            <hr className="divider" />
            <p className="subtle">
              <Icon name="lock" /> Tokens are stored encrypted on the server and never sent to the
              browser.
            </p>
          </CardBody>
        </Card>
      </div>
    </>
  );
}
