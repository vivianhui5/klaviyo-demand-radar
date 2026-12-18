import { useParams } from "react-router-dom";
import { ApiError } from "../../api/client";
import { useLiveEnabled, useProduct } from "../../api/hooks";
import type { ProductDetail } from "../../api/types";
import { RunResultDrawer } from "../../components/actions/RunResultDrawer";
import { useActionRunner } from "../../components/actions/useActionRunner";
import { PageHeader } from "../../components/layout/PageHeader";
import { Card, CardBody, CardHead } from "../../components/ui/Card";
import { ProductThumb } from "../../components/ui/ProductThumb";
import { EmptyState, ErrorState, Loading } from "../../components/ui/QueryState";
import { Icon } from "../../components/ui/Icon";
import { Tag } from "../../components/ui/Tag";
import { formatCurrency, formatShortDate } from "../../lib/format";
import { KLAVIYO_PRODUCTS_URL } from "../../lib/klaviyo";
import { statusMeta } from "../../lib/labels";
import { DemandChart } from "./DemandChart";
import { PlanCard } from "./PlanCard";
import { ProductMetrics } from "./ProductMetrics";
import { StatusCallout } from "./StatusCallout";
import { WhyPanel } from "./WhyPanel";

function ProductContent({ detail }: { detail: ProductDetail }) {
  const { product } = detail;
  const liveEnabled = useLiveEnabled();
  const runner = useActionRunner();

  return (
    <>
      <PageHeader
        title={product.name}
        crumbs={[{ label: "Products", to: "/" }, { label: product.category }, { label: product.sku }]}
        leading={<ProductThumb category={product.category} imageUrl={product.image_url} large />}
        tag={<Tag meta={statusMeta(product.status)} />}
        description={`${formatCurrency(product.price)} · ${product.category} · Earliest restock ${formatShortDate(product.earliest_restock)}`}
        actions={
          <a
            className="btn btn-default btn-sm"
            href={KLAVIYO_PRODUCTS_URL}
            target="_blank"
            rel="noreferrer"
            title={`Opens Klaviyo's catalog. Search ${product.sku} to find this item.`}
          >
            <Icon name="external-link" />
            View in Klaviyo
          </a>
        }
      />
      <StatusCallout product={product} />
      <ProductMetrics detail={detail} />
      <div className="grid g-main">
        <div className="stack">
          <Card tour="demand-chart">
            <CardHead
              title="Daily demand"
              sub="Intent-based forecast vs a forecast that only uses past sales"
            />
            <CardBody>
              <DemandChart
                product={product}
                history={detail.history}
                forecast={detail.forecast}
              />
            </CardBody>
          </Card>
          <WhyPanel detail={detail} />
        </div>
        <PlanCard
          status={product.status}
          actions={detail.actions}
          liveEnabled={liveEnabled}
          busy={runner.busy}
          onRun={runner.run}
        />
      </div>
      <RunResultDrawer {...runner.drawer} />
    </>
  );
}

export function ProductPage() {
  const { sku = "" } = useParams();
  const query = useProduct(sku);

  if (query.isPending) return <Loading label="Loading product" />;
  if (query.isError) {
    if (query.error instanceof ApiError && query.error.status === 404) {
      return (
        <>
          <PageHeader title="Product not found" crumbs={[{ label: "Products", to: "/" }]} />
          <Card>
            <EmptyState icon="package-off" title={`No product with SKU ${sku}`}>
              It may have been removed from the catalog.
            </EmptyState>
          </Card>
        </>
      );
    }
    return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  }
  return <ProductContent detail={query.data} />;
}
