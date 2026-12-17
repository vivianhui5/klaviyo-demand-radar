import { NavLink } from "react-router-dom";
import { useHealth, useOverview } from "../../api/hooks";
import { Icon } from "../ui/Icon";
import "./Sidebar.css";

interface NavItem {
  to: string;
  icon: string;
  label: string;
  count?: number;
}

function NavGroup({ label, items }: { label: string; items: NavItem[] }) {
  const id = `nav-${label.toLowerCase()}`;
  return (
    <div className="nav-group">
      <h2 className="nav-label" id={id}>
        {label}
      </h2>
      <nav className="nav" aria-labelledby={id}>
        <ul>
          {items.map((item) => (
            <li key={item.to}>
              <NavLink to={item.to} end={item.to === "/"}>
                <Icon name={item.icon} />
                {item.label}
                {item.count ? (
                  <span className="nav-count" aria-label={`${item.count} need attention`}>
                    {item.count}
                  </span>
                ) : null}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
    </div>
  );
}

function ConnectionStatus() {
  const health = useHealth();
  if (health.isPending) return <span className="conn">Checking connection…</span>;
  if (health.isError) {
    return (
      <span className="conn">
        <span className="dot dot-bad" />
        API unreachable
      </span>
    );
  }
  const demo = health.data.data_source === "demo";
  return (
    <span className="conn">
      <span className={demo ? "dot dot-idle" : "dot dot-ok"} />
      {demo ? "Demo store · simulated data" : "Klaviyo connected"}
    </span>
  );
}

export function Sidebar() {
  const summary = useOverview().data?.summary;
  const atRisk = summary ? summary.short + summary.sold_out : undefined;
  const demo = useHealth().data?.data_source !== "klaviyo";

  return (
    <aside className="sidebar">
      <NavLink to="/" className="brand" aria-label="Demand Radar home">
        <span className="brand-mark">
          <Icon name="radar-2" />
        </span>
        <span>
          Demand Radar<small>for Klaviyo</small>
        </span>
      </NavLink>
      <NavGroup
        label="Monitor"
        items={[
          { to: "/", icon: "layout-dashboard", label: "Overview", count: atRisk },
          { to: "/backtest", icon: "chart-line", label: "Accuracy and impact" },
        ]}
      />
      <NavGroup
        label="Act"
        items={[
          { to: "/actions", icon: "bolt", label: "Actions" },
          { to: "/purchase-orders", icon: "file-invoice", label: "Purchase orders" },
          { to: "/activity", icon: "history", label: "Actions log" },
        ]}
      />
      <NavGroup
        label="Setup"
        items={[{ to: "/connect", icon: "plug-connected", label: "Klaviyo connection" }]}
      />
      <div className="sidebar-foot">
        <div className="account">
          <span className="avatar" aria-hidden="true">
            {demo ? "NT" : <Icon name="building-store" />}
          </span>
          <div>
            <div className="account-name">{demo ? "Northtrail Outfitters" : "Your store"}</div>
            <div className="subtle">{demo ? "Demo account" : "Klaviyo account"}</div>
          </div>
        </div>
        <ConnectionStatus />
      </div>
    </aside>
  );
}
