# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Optional per-shop profile for running several independent demo merchants.

When ``SHOP_PROFILE_PATH`` points at a JSON profile, this merchant instance
serves that shop's own catalog, currency, tax rate, delivery estimates and
warranty terms, and can switch off the promotion agent. When it is unset,
every accessor returns the blueprint's original defaults, so the upstream
single-merchant demo behaves exactly as before.

All shop names, products, prices, delivery dates and warranties in the bundled
profiles are mock demo data.
"""

from __future__ import annotations

import json
import os
import re
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

_WEEKDAYS = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}

DEFAULT_TAX_RATE = 0.10
DEFAULT_CURRENCY = "usd"
DEFAULT_SHOP_URL = "https://shop.example.com"


@lru_cache(maxsize=1)
def get_shop_profile() -> dict[str, Any] | None:
    """Return the loaded shop profile, or None when running as the stock demo."""

    path = os.environ.get("SHOP_PROFILE_PATH", "").strip()
    if not path:
        return None
    profile = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(profile, dict) or not profile.get("products"):
        raise RuntimeError(f"Shop profile {path} has no products")
    return profile


def shop_tax_rate() -> float:
    profile = get_shop_profile()
    if profile is None:
        return DEFAULT_TAX_RATE
    return float(profile.get("tax_rate", 0.0))


def shop_currency() -> str:
    profile = get_shop_profile()
    if profile is None:
        return DEFAULT_CURRENCY
    return str(profile.get("currency", DEFAULT_CURRENCY)).lower()


def shop_url() -> str:
    profile = get_shop_profile()
    if profile is None:
        return DEFAULT_SHOP_URL
    return str(profile.get("shop_url", DEFAULT_SHOP_URL))


def promotions_enabled() -> bool:
    profile = get_shop_profile()
    if profile is None:
        return True
    return bool(profile.get("promotions_enabled", False))


def shop_coupons() -> list[dict[str, Any]] | None:
    """The shop's own coupon codes, or None for the stock demo (SAVE10 only).

    Each coupon: ``code``, ``name``, either ``amount_off_minor`` or
    ``percent_off``, and optionally ``min_subtotal_minor``, ``product_types``
    (the coupon applies only to those products) and ``expires`` (ISO date, the
    last valid day).
    """

    profile = get_shop_profile()
    if profile is None:
        return None
    return list(profile.get("coupons", []))


def shop_today() -> date:
    """Today's date for delivery estimates; ``DEMO_TODAY`` pins it."""

    pinned = (
        os.environ.get("DEMO_TODAY") or os.environ.get("SHOP_DEMO_TODAY") or ""
    ).strip()
    if pinned:
        return date.fromisoformat(pinned)
    tz_offset = float(os.environ.get("SHOP_TZ_OFFSET_HOURS", "7"))
    return (datetime.now(UTC) + timedelta(hours=tz_offset)).date()


def estimated_delivery_date(product: dict[str, Any], today: date | None = None) -> date:
    """The day a product would arrive if ordered today.

    A product either names a delivery weekday (the next such day at least
    ``min_lead_days`` away) or a fixed number of lead days.
    """

    today = today or shop_today()
    delivery = product.get("delivery") or {}
    lead = int(delivery.get("min_lead_days", 1))
    weekday = str(delivery.get("weekday", "")).lower()
    if weekday in _WEEKDAYS:
        candidate = today + timedelta(days=lead)
        while candidate.weekday() != _WEEKDAYS[weekday]:
            candidate += timedelta(days=1)
        return candidate
    return today + timedelta(days=int(delivery.get("lead_days", lead)))


def profile_product(product_id: str) -> dict[str, Any] | None:
    profile = get_shop_profile()
    if profile is None:
        return None
    for product in profile["products"]:
        if product["id"] == product_id:
            return product
    return None


def generate_profile_fulfillment_options(
    product_ids: list[str],
) -> list[dict[str, Any]]:
    """One delivery option whose window ends when the slowest item arrives."""

    profile = get_shop_profile()
    assert profile is not None
    shipping = profile.get("shipping") or {}
    arrivals = [
        estimated_delivery_date(product)
        for product in (profile_product(pid) for pid in product_ids)
        if product is not None
    ] or [shop_today() + timedelta(days=3)]
    latest = max(arrivals)
    fee = int(shipping.get("fee_minor", 0))
    tz = timedelta(hours=float(os.environ.get("SHOP_TZ_OFFSET_HOURS", "7")))
    end_of_day = datetime.combine(latest, datetime.max.time().replace(microsecond=0))
    return [
        {
            "type": "shipping",
            "id": str(shipping.get("id", "shipping_standard")),
            "title": str(shipping.get("title", "Standard Delivery")),
            "subtitle": f"Arrives by {latest.strftime('%A %-d %b')}",
            "carrier_info": str(shipping.get("carrier", "Courier")),
            "earliest_delivery_time": (
                datetime.combine(min(arrivals), datetime.min.time()) - tz
            )
            .replace(tzinfo=UTC)
            .isoformat(),
            "latest_delivery_time": (end_of_day - tz).replace(tzinfo=UTC).isoformat(),
            "subtotal": fee,
            "tax": 0,
            "total": fee,
        }
    ]


_TOKEN = re.compile(r"[a-z0-9]+")
_STOPWORDS = {
    "a",
    "an",
    "the",
    "for",
    "and",
    "with",
    "of",
    "to",
    "me",
    "find",
    "i",
    "my",
    "want",
    "need",
    "looking",
    "get",
    "buy",
    "some",
    "please",
    "under",
    "by",
    "in",
    "on",
    "good",
    "best",
    "can",
    "you",
    "show",
}


def _tokens(text: str) -> set[str]:
    words = {w for w in _TOKEN.findall(text.lower()) if len(w) > 1} - _STOPWORDS
    # Crude plural folding so "headphones" also matches "headphone".
    return words | {w[:-1] for w in words if w.endswith("s") and len(w) > 3}


def search_profile_catalog(
    query: str,
    product_type: str | None = None,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Keyword relevance over the shop's own catalog. No model involved.

    Ranking only: budget, delivery and warranty constraints are left to the
    caller, which sees every relevant item and can say why one was excluded.
    """

    profile = get_shop_profile()
    assert profile is not None
    wanted = _tokens(query)
    wanted_type = (product_type or "").strip().lower()
    scored: list[tuple[int, dict[str, Any]]] = []
    # Each word the shopper typed counts once, whichever plural form matches.
    wanted_type_words = {
        w for w in _TOKEN.findall(wanted_type) if len(w) > 1
    } - _STOPWORDS
    candidates: list[tuple[int, dict[str, Any]]] = []
    for product in profile["products"]:
        # A product's type includes its keywords, so "smart watch" finds a
        # "smartwatch" and "earphones" finds "true wireless earbuds".
        type_words = _tokens(
            " ".join(
                [str(product.get("product_type", "")), *product.get("keywords", [])]
            )
        )
        type_fit = sum(
            1
            for w in wanted_type_words
            if w in type_words or (w.endswith("s") and w[:-1] in type_words)
        )
        if wanted_type and not type_fit:
            continue
        haystack = type_words | _tokens(
            " ".join(
                [
                    str(product.get("name", "")),
                    str(product.get("brand", "")),
                    str(product.get("description", "")),
                    " ".join(product.get("features", [])),
                ]
            )
        )
        score = len(wanted & haystack) if wanted else 1
        if score > 0:
            candidates.append((type_fit, product))
            scored.append((score, product))
    if wanted_type and candidates:
        # Keep the types that fit best: "portable charger" means power banks,
        # not every portable speaker or wall charger that shares one word. A
        # shop without the type returns nothing rather than its nearest
        # neighbour (an "air fryer" search must not offer an air purifier).
        best_fit = max(fit for fit, _ in candidates)
        if best_fit < len(wanted_type_words) and best_fit * 2 <= len(wanted_type_words):
            return []
        keep = {id(product) for fit, product in candidates if fit == best_fit}
        scored = [pair for pair in scored if id(pair[1]) in keep]
    elif scored:
        # Without a type to narrow by, one shared word ("wireless", "air")
        # would pull in every gadget; keep the strong matches only.
        best = max(score for score, _ in scored)
        scored = [pair for pair in scored if pair[0] * 3 >= best * 2]
    scored.sort(key=lambda pair: (-pair[0], pair[1]["price_minor"]))
    return [product for _, product in scored[:limit]]


def public_offer(
    product: dict[str, Any], stock_count: int | None = None
) -> dict[str, Any]:
    """The shop's offer for one product, as the shop publishes it."""

    profile = get_shop_profile()
    assert profile is not None
    arrival = estimated_delivery_date(product)
    warranty = product.get("warranty") or {}
    return {
        "product_id": product["id"],
        "sku": product.get("sku"),
        "name": product["name"],
        "brand": product.get("brand"),
        "product_type": product.get("product_type"),
        "description": product.get("description"),
        "features": product.get("features", []),
        "image_url": product.get("image_url"),
        "price": {
            "amount_minor": int(product["price_minor"]),
            "currency": shop_currency(),
        },
        "availability": {
            "in_stock": (
                stock_count
                if stock_count is not None
                else product.get("stock_count", 0)
            )
            > 0,
            "stock_count": stock_count
            if stock_count is not None
            else product.get("stock_count", 0),
        },
        "delivery": {
            "estimated_date": arrival.isoformat(),
            "estimated_weekday": arrival.strftime("%A"),
            "fee_minor": int((profile.get("shipping") or {}).get("fee_minor", 0)),
            "carrier": (profile.get("shipping") or {}).get("carrier"),
        },
        "warranty": {
            "local": bool(warranty.get("local", False)),
            "months": int(warranty.get("months", 0)),
            "provider": warranty.get("provider"),
            "terms": warranty.get("terms"),
        },
    }
