import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { useDocumentTitle } from "../../hooks/useDocumentTitle";
import "./PageHeader.css";

interface Crumb {
  label: string;
  to?: string;
}

interface PageHeaderProps {
  title: string;
  description?: ReactNode;
  crumbs?: Crumb[];
  tag?: ReactNode;
  leading?: ReactNode;
  actions?: ReactNode;
}

/** Breadcrumbs, title row and header actions; also sets the document title. */
export function PageHeader({ title, description, crumbs, tag, leading, actions }: PageHeaderProps) {
  useDocumentTitle(title);
  return (
    <>
      {crumbs && (
        <nav className="crumbs" aria-label="Breadcrumb">
          <ol>
            {crumbs.map((crumb) => (
              <li key={crumb.label}>{crumb.to ? <Link to={crumb.to}>{crumb.label}</Link> : crumb.label}</li>
            ))}
          </ol>
        </nav>
      )}
      <header className="page-head">
        <div className="page-head-main">
          {leading}
          <div>
            <div className="title-row">
              <h1>{title}</h1>
              {tag}
            </div>
            {description && <p className="desc">{description}</p>}
          </div>
        </div>
        {actions && <div className="head-actions">{actions}</div>}
      </header>
    </>
  );
}
