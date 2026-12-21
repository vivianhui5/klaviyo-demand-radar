"""What the store looks like: products, purchase orders and the policy replay."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from demand_radar.api import views
from demand_radar.api.deps import Service
from demand_radar.api.schemas import ImpactOut, Overview, ProductDetail, PurchaseOrder

router = APIRouter()


@router.get("/api/overview", response_model=Overview)
def overview(svc: Service) -> Overview:
    return views.overview(svc)


@router.get("/api/products/{sku}", response_model=ProductDetail)
def product(sku: str, svc: Service) -> ProductDetail:
    if sku not in svc.analysis.decisions:
        raise HTTPException(404, f"unknown product {sku}")
    return views.product_detail(svc, sku)


@router.get("/api/purchase-orders", response_model=list[PurchaseOrder])
def purchase_orders(svc: Service) -> list[PurchaseOrder]:
    """Draft purchase orders, one per supplier (the catalog item's ``supplier``)."""
    return views.purchase_orders(svc)


@router.get("/api/impact", response_model=ImpactOut)
def impact(svc: Service) -> ImpactOut:
    try:
        replay = svc.impact
    except LookupError as err:
        raise HTTPException(422, str(err)) from err
    return ImpactOut.of(replay)
