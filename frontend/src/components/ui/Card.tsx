import type { ReactNode } from "react";
import "./Card.css";

interface CardProps {
  children: ReactNode;
  className?: string;
  /** Anchor for the guided tour's spotlight. */
  tour?: string;
}

export function Card({ children, className, tour }: CardProps) {
  return (
    <section className={className ? `card ${className}` : "card"} data-tour={tour}>
      {children}
    </section>
  );
}

interface CardHeadProps {
  title: string;
  sub?: ReactNode;
  aside?: ReactNode;
}

export function CardHead({ title, sub, aside }: CardHeadProps) {
  return (
    <div className="card-head">
      <div>
        <h2>{title}</h2>
        {sub && <div className="sub">{sub}</div>}
      </div>
      {aside}
    </div>
  );
}

export function CardBody({ children }: { children: ReactNode }) {
  return <div className="card-body">{children}</div>;
}
