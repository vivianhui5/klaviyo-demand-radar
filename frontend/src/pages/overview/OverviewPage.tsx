import { useState } from "react";
import { useOverview } from "../../api/hooks";
import type { Overview, ProductRow } from "../../api/types";
import { Card } from "../../components/ui/Card";
import { PageHeader } from "../../components/layout/PageHeader";
import { EmptyState, QueryState } from "../../components/ui/QueryState";
import { SearchInput } from "../../components/ui/SearchInput";
import { Tabs } from "../../components/ui/Tabs";
import { formatDate } from "../../lib/format";
import { ProductTable } from "./ProductTable";
import { SummaryTiles } from "./SummaryTiles";

type Filter = "attention" | "all";

function matches(product: ProductRow, query: string): boolean {
  const q = query.trim().toLowerCase();
  return product.name.toLowerCase().includes(q) || product.sku.toLowerCase().includes(q);
}

function OverviewContent({ data }: { data: Overview }) {
  const [filter, setFilter] = useState<Filter>("attention");
  const [query, setQuery] = useState("");
  const attention = data.products.filter((p) => p.status !== "healthy");
  const visible = (filter === "attention" ? attention : data.products).filter((p) =>
    matches(p, query),
  );

  return (
    <>
      <SummaryTiles summary={data.summary} />
      <Tabs
        label="Filter products"
        value={filter}
        onChange={setFilter}
        options={[
          { id: "attention", label: "Needs attention", count: attention.length },
          { id: "all", label: "All products", count: data.products.length },
        ]}
      />
      <div className="toolbar">
        <SearchInput
          label="Search products"
          placeholder="Search by name or SKU"
          value={query}
          onChange={setQuery}
        />
      </div>
      <Card>
        {visible.length > 0 ? (
          <ProductTable products={visible} />
        ) : (
          <EmptyState icon="search" title="No matching products">
            {query ? "Try another name or SKU." : "Every product has healthy stock."}
          </EmptyState>
        )}
      </Card>
      <p className="sim-note section-note">
        {data.source === "demo" ? "Simulated demo store. " : ""}Data as of {formatDate(data.as_of)}.
      </p>
    </>
  );
}

export function OverviewPage() {
  const overview = useOverview();
  return (
    <>
      <PageHeader
        title="Overview"
        description="Demand forecast from Klaviyo intent signals, compared with stock on hand and supplier lead times."
      />
      <QueryState
        query={overview}
        isEmpty={(data) => data.products.length === 0}
        empty={
          <Card>
            <EmptyState icon="package" title="No products yet">
              Products appear here once the catalog has synced from Klaviyo.
            </EmptyState>
          </Card>
        }
      >
        {(data) => <OverviewContent data={data} />}
      </QueryState>
    </>
  );
}
