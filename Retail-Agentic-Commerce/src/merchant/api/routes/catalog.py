# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Shop catalog and offer endpoints for platform shopping agents.

A platform agent discovers what a shop sells here, then buys through the ACP
checkout session endpoints. The shop answers from its own catalog with plain
keyword relevance; it needs no model of its own. Only available when this
instance runs with a shop profile (``SHOP_PROFILE_PATH``).
"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session

from src.merchant.api.dependencies import verify_api_key
from src.merchant.db.database import get_session
from src.merchant.db.models import Product
from src.merchant.shop_profile import (
    get_shop_profile,
    profile_product,
    public_offer,
    search_profile_catalog,
    shop_currency,
    shop_today,
)

router = APIRouter(
    prefix="/catalog",
    tags=["catalog"],
    dependencies=[Depends(verify_api_key)],
)


def _require_profile() -> dict[str, Any]:
    profile = get_shop_profile()
    if profile is None:
        raise HTTPException(
            status_code=404,
            detail="Catalog offers are only served when a shop profile is configured.",
        )
    return profile


def _live_stock(db: Session, product_id: str) -> int | None:
    product = db.get(Product, product_id)
    return product.stock_count if product is not None else None


@router.get("/info")
def shop_info() -> dict[str, Any]:
    """Who this shop is and which commerce interfaces it supports."""

    profile = _require_profile()
    return {
        "shop_id": profile["shop_id"],
        "name": profile["name"],
        "tagline": profile.get("tagline"),
        "currency": shop_currency(),
        "protocols": ["acp"],
        "acp_api_version": "2026-01-16",
        "today": shop_today().isoformat(),
    }


@router.get("/search")
def search_catalog(
    q: str = Query(default="", max_length=200),
    product_type: str | None = Query(default=None, max_length=60),
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_session),
) -> dict[str, Any]:
    """Return this shop's offers relevant to a query."""

    profile = _require_profile()
    products = search_profile_catalog(q, product_type=product_type, limit=limit)
    return {
        "shop_id": profile["shop_id"],
        "shop_name": profile["name"],
        "query": q,
        "offers": [public_offer(p, _live_stock(db, p["id"])) for p in products],
    }


@router.get("/offers/{product_id}")
def get_offer(product_id: str, db: Session = Depends(get_session)) -> dict[str, Any]:
    """Return the current offer for one product."""

    profile = _require_profile()
    product = profile_product(product_id)
    if product is None:
        raise HTTPException(status_code=404, detail=f"Product {product_id} not found")
    return {
        "shop_id": profile["shop_id"],
        "shop_name": profile["name"],
        "offer": public_offer(product, _live_stock(db, product_id)),
    }
