import { Suspense } from "react";
import { Outlet } from "react-router-dom";
import { Loading } from "../ui/QueryState";
import { Sidebar } from "./Sidebar";
import "./AppShell.css";

export function AppShell() {
  return (
    <div className="app">
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <Sidebar />
      <main id="main" className="main" tabIndex={-1}>
        <div className="page">
          <Suspense fallback={<Loading />}>
            <Outlet />
          </Suspense>
        </div>
      </main>
    </div>
  );
}
