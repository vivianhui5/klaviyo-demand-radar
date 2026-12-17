import { useHealth, useLiveEnabled } from "../../api/hooks";
import type { Health } from "../../api/types";
import { PageHeader } from "../../components/layout/PageHeader";
import { Button } from "../../components/ui/Button";
import { Callout } from "../../components/ui/Callout";
import { Card, CardBody, CardHead } from "../../components/ui/Card";
import { Icon } from "../../components/ui/Icon";
import { QueryState } from "../../components/ui/QueryState";
import { Tag } from "../../components/ui/Tag";
import "./ConnectPage.css";

const STEPS = ["Connect Klaviyo", "Import history", "Set lead times", "Turn on flows"];

const SCOPES = [
  { icon: "package", name: "Catalogs", use: "Read items and inventory; hide items from feeds", access: "read, write" },
  { icon: "activity", name: "Events and metrics", use: "Read intent signals; send Radar events", access: "read, write" },
  { icon: "users-group", name: "Lists and profiles", use: "Build audiences for each action", access: "read, write" },
  { icon: "mail", name: "Campaigns", use: "Draft and schedule, only on approval", access: "write" },
  { icon: "ticket", name: "Coupons", use: "Generate unique cart-rescue codes", access: "write" },
];

function SourceCard({ health }: { health: Health }) {
  const demo = health.data_source === "demo";
  const liveEnabled = useLiveEnabled();
  return (
    <Card>
      <CardHead
        title="Current data source"
        aside={
          <Tag
            meta={
              demo
                ? { label: "Demo store", tone: "idle", icon: "flask" }
                : { label: "Klaviyo", tone: "ok", icon: "circle-check" }
            }
          />
        }
      />
      <CardBody>
        <dl className="kv">
          <div className="kv-row">
            <dt>Data</dt>
            <dd>{demo ? "Simulated store (Northtrail Outfitters)" : "Your Klaviyo account"}</dd>
          </div>
          <div className="kv-row">
            <dt>Klaviyo API key</dt>
            <dd>{health.klaviyo_configured ? "Configured on the server" : "Not configured"}</dd>
          </div>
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
        <p className="subtle">One-click OAuth sign-in is coming soon.</p>
        <Button variant="primary" icon="plug-connected" disabled>
          Connect with Klaviyo
        </Button>
      </div>
    </Card>
  );
}

export function ConnectPage() {
  const health = useHealth();
  return (
    <>
      <PageHeader
        title="Klaviyo connection"
        description="Demand Radar connects with OAuth. It reads catalog and events, and only writes the lists, events and campaigns you approve."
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
        <div className="stack">
          <QueryState query={health} loadingLabel="Checking connection">
            {(data) => (
              <>
                <SourceCard health={data} />
                {data.data_source === "demo" && (
                  <Callout tone="info" icon="info-circle" title="Using your own account today.">
                    Until OAuth ships, set <code>DEMAND_RADAR_DATA_SOURCE=klaviyo</code> and a
                    private API key in <code>backend/.env</code>, then restart the API.
                  </Callout>
                )}
              </>
            )}
          </QueryState>
        </div>
        <Card className="align-start">
          <CardHead title="Permissions" sub="OAuth scopes Demand Radar will ask for" />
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
