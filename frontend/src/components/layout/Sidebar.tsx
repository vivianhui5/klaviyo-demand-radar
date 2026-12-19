import { NavLink } from "react-router-dom";
import { useActions, useConnection, useHealth, useOverview } from "../../api/hooks";
import { actionState } from "../../lib/actionState";
import { Icon } from "../ui/Icon";
import { useTour } from "../tour/tourContext";
import "./Sidebar.css";

interface NavItem {
  to: string;
  icon: string;
  label: string;
  count?: number;
  /** Anchor for the guided tour's spotlight. */
  tour?: string;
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
              <NavLink to={item.to} end={item.to === "/"} data-tour={item.tour}>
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
  const connection = useConnection().data;
  if (health.isPending) return <span className="conn">Checking connection…</span>;
  if (health.isError) {
    return (
      <span className="conn">
        <span className="dot dot-bad" />
        API unreachable
      </span>
    );
  }
  const own = connection?.workspace === "account";
  const simulated = !own && health.data.data_source === "demo";
  return (
    <span className="conn">
      <span className={simulated ? "dot dot-idle" : "dot dot-ok"} />
      {own ? "Your Klaviyo store" : simulated ? "Demo store · simulated data" : "Demo store · in Klaviyo"}
    </span>
  );
}

export function Sidebar() {
  const overview = useOverview().data;
  const summary = overview?.summary;
  const atRisk = summary ? summary.short + summary.sold_out : undefined;
  const toReview = useActions().data?.filter((a) => actionState(a) === "to_review").length;
  const demo = useHealth().data?.data_source !== "klaviyo";
  const tour = useTour();
  const storeName = overview?.store_name ?? (demo ? "Monday's Best" : "Your store");

  return (
    <aside className="sidebar">
      <NavLink to="/" className="brand" aria-label="k:inventory home">
        <span className="brand-mark">
          <Icon name="packages" />
        </span>
        <span>k:inventory</span>
      </NavLink>
      <NavGroup
        label="Store"
        items={[
          { to: "/", icon: "package", label: "Products", count: atRisk, tour: "nav-products" },
        ]}
      />
      <NavGroup
        label="Plan"
        items={[
          { to: "/forecasting", icon: "chart-line", label: "Forecasting", tour: "nav-forecasting" },
        ]}
      />
      <NavGroup
        label="Act"
        items={[
          {
            to: "/actions",
            icon: "bolt",
            label: "Klaviyo actions",
            count: toReview || undefined,
            tour: "nav-actions",
          },
          {
            to: "/purchase-orders",
            icon: "file-invoice",
            label: "Purchase orders",
            tour: "nav-orders",
          },
        ]}
      />
      <NavGroup
        label="Setup"
        items={[{ to: "/connect", icon: "plug-connected", label: "Klaviyo connection" }]}
      />
      <div className="sidebar-foot">
        <div className="account">
          <span className="avatar" aria-hidden="true">
            {storeName.slice(0, 1).toUpperCase()}
          </span>
          <div>
            <div className="account-name">{storeName}</div>
            <div className="subtle">{demo ? "Demo account" : "Klaviyo account"}</div>
          </div>
        </div>
        <ConnectionStatus />
        <button
          type="button"
          className="tour-start"
          onClick={() => {
            tour.start();
          }}
        >
          <Icon name="help-circle" />
          Take the tour
        </button>
      </div>
    </aside>
  );
}
