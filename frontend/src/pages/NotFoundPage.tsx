import { Link } from "react-router-dom";
import { PageHeader } from "../components/layout/PageHeader";
import { Card } from "../components/ui/Card";
import { EmptyState } from "../components/ui/QueryState";

export function NotFoundPage() {
  return (
    <>
      <PageHeader title="Page not found" />
      <Card>
        <EmptyState icon="map-off" title="There's nothing at this address">
          Head back to the <Link to="/">overview</Link>.
        </EmptyState>
      </Card>
    </>
  );
}
