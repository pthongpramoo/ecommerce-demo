# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Platform commerce connector: one shopping assistant, many agent-ready shops.

The connector sits between the platform shopping assistant and independent
shop endpoints. It owns no product, price, cart or checkout data of its own:

* search fans out to every participating shop's catalog endpoint and
  normalizes the offers it gets back, checking each against the shopper's
  stated budget, delivery deadline and warranty requirement;
* a cart is an ACP checkout session created at the selected shop, so the shop
  returns the authoritative line items and total;
* checkout delegates a payment token to that shop's PSP and completes the ACP
  session -- and is refused unless the shopper was asked to approve it in an
  earlier turn. The approval gate lives here, server-side, so no prompt can
  talk its way past it.

Every protocol call is published as an activity event for the demo UI.
All shops, products and payment details involved are mock demo data.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
import uuid
from collections import defaultdict
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

import httpx
import yaml
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

logger = logging.getLogger("commerce_connector")
logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))

ACP_API_VERSION = "2026-01-16"
CONFIG_PATH = Path(
    os.environ.get(
        "COMMERCE_CONNECTOR_CONFIG",
        "/app/configs/commerce_connector/shops.yaml",
    )
)
TIMEOUT = httpx.Timeout(float(os.environ.get("SHOP_TIMEOUT_SECONDS", "10")))


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ShopConfig:
    shop_id: str
    name: str
    base_url: str
    api_key: str
    psp_url: str
    psp_api_key: str


def _expand(value: Any) -> str:
    return os.path.expandvars(str(value)) if value is not None else ""


def load_config() -> tuple[list[ShopConfig], dict[str, Any], list[dict[str, Any]]]:
    raw = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    shops = [
        ShopConfig(
            shop_id=str(s["shop_id"]),
            name=str(s["name"]),
            base_url=_expand(s["base_url"]).rstrip("/"),
            api_key=_expand(s["api_key"]),
            psp_url=_expand(s["psp_url"]).rstrip("/"),
            psp_api_key=_expand(s["psp_api_key"]),
        )
        for s in raw["shops"]
    ]
    return shops, raw.get("demo_buyer") or {}, list(raw.get("saved_coupons") or [])


SHOPS, DEMO_BUYER, SAVED_COUPONS = load_config()
SHOPS_BY_ID = {shop.shop_id: shop for shop in SHOPS}


def demo_today() -> date:
    pinned = os.environ.get("DEMO_TODAY", "").strip()
    if pinned:
        return date.fromisoformat(pinned)
    offset = float(os.environ.get("SHOP_TZ_OFFSET_HOURS", "7"))
    return (datetime.now(UTC) + timedelta(hours=offset)).date()


# ---------------------------------------------------------------------------
# Conversation state and activity events (in-memory; one demo process)
# ---------------------------------------------------------------------------

ApprovalState = Literal["pending", "approved", "declined", "superseded"]


@dataclass
class Checkout:
    checkout_ref: str
    shop_id: str
    session_id: str
    offer_ref: str
    prepared_in_request: str
    approval: ApprovalState = "pending"
    status: str = "open"
    summary: dict[str, Any] = field(default_factory=dict)
    order: dict[str, Any] | None = None
    #: Every coupon tried on this cart and the shop's answer, newest last.
    coupon_attempts: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class Conversation:
    offers: dict[str, dict[str, Any]] = field(default_factory=dict)
    last_search: list[str] = field(default_factory=list)
    checkouts: dict[str, Checkout] = field(default_factory=dict)
    events: list[dict[str, Any]] = field(default_factory=list)


CONVERSATIONS: dict[str, Conversation] = defaultdict(Conversation)
SUBSCRIBERS: dict[str, set[asyncio.Queue]] = defaultdict(set)
LOCK = asyncio.Lock()


def emit(conversation_id: str, kind: str, **payload: Any) -> None:
    event = {
        "id": uuid.uuid4().hex[:12],
        "ts": time.time(),
        "conversation_id": conversation_id,
        "kind": kind,
        **payload,
    }
    CONVERSATIONS[conversation_id].events.append(event)
    for queue in list(SUBSCRIBERS.get(conversation_id, ())):
        queue.put_nowait(event)
    logger.info("activity %s %s", kind, json.dumps(payload, default=str)[:300])


async def shop_call(
    conversation_id: str,
    shop: ShopConfig,
    method: str,
    path: str,
    *,
    psp: bool = False,
    json_body: dict[str, Any] | None = None,
    params: dict[str, Any] | None = None,
    label: str,
) -> httpx.Response:
    """One HTTP call to a shop (or its PSP), published as a protocol event."""

    base = shop.psp_url if psp else shop.base_url
    headers = {
        "API-Version": ACP_API_VERSION,
        "Request-Id": f"req_{uuid.uuid4().hex[:12]}",
    }
    if psp:
        headers["Authorization"] = f"Bearer {shop.psp_api_key}"
    else:
        headers["X-API-Key"] = shop.api_key
    if method != "GET":
        headers["Idempotency-Key"] = f"idem_{uuid.uuid4().hex}"
    started = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            response = await client.request(
                method, f"{base}{path}", headers=headers, json=json_body, params=params
            )
    except httpx.HTTPError as exc:
        emit(
            conversation_id,
            "protocol",
            target=shop.shop_id,
            target_name=f"{shop.name} PSP" if psp else shop.name,
            method=method,
            path=path,
            status=0,
            label=label,
            error=type(exc).__name__,
            ms=round((time.monotonic() - started) * 1000),
        )
        raise
    emit(
        conversation_id,
        "protocol",
        target=shop.shop_id,
        target_name=f"{shop.name} PSP" if psp else shop.name,
        method=method,
        path=path,
        status=response.status_code,
        label=label,
        ms=round((time.monotonic() - started) * 1000),
    )
    return response


# ---------------------------------------------------------------------------
# Offer normalization and criteria checks
# ---------------------------------------------------------------------------


def _image_url(shop_id: str, raw: str | None) -> str | None:
    if not raw:
        return None
    if raw.startswith("http"):
        return raw
    public_prefix = os.environ.get("CONNECTOR_PUBLIC_PREFIX", "/api/commerce")
    return f"{public_prefix}/images/{shop_id}/{raw.rsplit('/', 1)[-1]}"


def normalize_offer(shop: ShopConfig, raw: dict[str, Any], offer_ref: str) -> dict[str, Any]:
    price = raw.get("price") or {}
    delivery = raw.get("delivery") or {}
    warranty = raw.get("warranty") or {}
    return {
        "offer_ref": offer_ref,
        "shop_id": shop.shop_id,
        "shop_name": shop.name,
        "product_id": raw["product_id"],
        "name": raw["name"],
        "brand": raw.get("brand"),
        "product_type": raw.get("product_type"),
        "features": raw.get("features") or [],
        "image_url": _image_url(shop.shop_id, raw.get("image_url")),
        "price_minor": int(price.get("amount_minor", 0)),
        "currency": str(price.get("currency", "thb")).upper(),
        "in_stock": bool((raw.get("availability") or {}).get("in_stock")),
        "delivery_date": delivery.get("estimated_date"),
        "delivery_weekday": delivery.get("estimated_weekday"),
        "delivery_fee_minor": int(delivery.get("fee_minor") or 0),
        "warranty_local": bool(warranty.get("local")),
        "warranty_months": int(warranty.get("months") or 0),
        "warranty_provider": warranty.get("provider"),
        "warranty_terms": warranty.get("terms"),
    }


def short_date(value: date) -> str:
    """'Wed 16 Dec': how a shopper reads a delivery date at a glance."""

    return f"{value:%a} {value.day} {value:%b}"


_TH_WEEKDAYS = ("จ.", "อ.", "พ.", "พฤ.", "ศ.", "ส.", "อา.")
_TH_MONTHS = (
    "ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.",
    "ก.ค.", "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค.",
)


def short_date_th(value: date) -> str:
    """'พ. 16 ธ.ค.': the Thai panel's short date."""

    return f"{_TH_WEEKDAYS[value.weekday()]} {value.day} {_TH_MONTHS[value.month - 1]}"


def _reasons(offer: dict[str, Any], criteria: SearchRequest) -> list[tuple[str, str]]:
    """Why an offer misses the shopper's requirements, as (English, Thai)."""

    reasons: list[tuple[str, str]] = []
    if not offer["in_stock"]:
        reasons.append(("out of stock", "สินค้าหมด"))
    if criteria.max_price_minor is not None and offer["price_minor"] > criteria.max_price_minor:
        price = money(offer["price_minor"], offer["currency"])
        budget = money(criteria.max_price_minor, offer["currency"])
        reasons.append((f"over budget ({price} > {budget})", f"เกินงบ ({price} > {budget})"))
    if (
        criteria.deliver_by
        and offer["delivery_date"]
        and date.fromisoformat(offer["delivery_date"]) > criteria.deliver_by
    ):
        arrives = date.fromisoformat(offer["delivery_date"])
        reasons.append(
            (
                f"arrives {short_date(arrives)}, after {short_date(criteria.deliver_by)}",
                f"ส่งถึง {short_date_th(arrives)} ช้ากว่า {short_date_th(criteria.deliver_by)}",
            )
        )
    if criteria.require_local_warranty and not offer["warranty_local"]:
        reasons.append(("no local warranty", "ไม่มีประกันศูนย์ไทย"))
    missing = [
        feature
        for feature in criteria.required_features
        if not any(feature.lower() in f.lower() for f in offer["features"])
        and feature.lower() not in offer["name"].lower()
    ]
    if missing:
        reasons.append(("missing " + ", ".join(missing), "ไม่มีคุณสมบัติ: " + ", ".join(missing)))
    return reasons


def exclusion_reasons(offer: dict[str, Any], criteria: SearchRequest) -> list[str]:
    return [en for en, _ in _reasons(offer, criteria)]


def exclusion_reasons_th(offer: dict[str, Any], criteria: SearchRequest) -> list[str]:
    return [th for _, th in _reasons(offer, criteria)]


def money(minor: int, currency: str = "THB") -> str:
    symbol = "฿" if currency.upper() == "THB" else f"{currency.upper()} "
    major = minor / 100
    return f"{symbol}{major:,.0f}" if major == int(major) else f"{symbol}{major:,.2f}"


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

app = FastAPI(title="Platform Commerce Connector (demo)")


class SearchRequest(BaseModel):
    conversation_id: str
    request_id: str
    query: str = Field(max_length=200)
    product_type: str | None = Field(default=None, max_length=60)
    max_price_minor: int | None = Field(default=None, ge=0)
    deliver_by: date | None = None
    require_local_warranty: bool = False
    required_features: list[str] = Field(default_factory=list, max_length=6)
    shop_ids: list[str] | None = None


class CartRequest(BaseModel):
    conversation_id: str
    request_id: str
    offer_ref: str | None = None
    shop: str | None = Field(default=None, max_length=60)
    product_name: str | None = Field(default=None, max_length=200)
    quantity: int = Field(default=1, ge=1, le=5)


class CheckoutActionRequest(BaseModel):
    conversation_id: str
    request_id: str


@app.get("/health")
async def health() -> dict[str, Any]:
    return {"status": "ok", "shops": [s.shop_id for s in SHOPS], "today": demo_today().isoformat()}


@app.get("/shops")
async def list_shops() -> dict[str, Any]:
    return {"shops": [{"shop_id": s.shop_id, "name": s.name, "protocol": "acp"} for s in SHOPS]}


@app.post("/offers/search")
async def search_offers(req: SearchRequest) -> dict[str, Any]:
    cid = req.conversation_id
    shops = [SHOPS_BY_ID[s] for s in (req.shop_ids or SHOPS_BY_ID) if s in SHOPS_BY_ID]
    emit(
        cid,
        "stage",
        stage="searching_shops",
        label=f"Searching {len(shops)} participating shops",
        label_th=f"กำลังค้นหาใน {len(shops)} ร้านค้าที่ร่วมรายการ",
        criteria=req.model_dump(mode="json", exclude={"conversation_id", "request_id"}),
    )

    async def one(shop: ShopConfig) -> tuple[ShopConfig, list[dict[str, Any]] | None]:
        try:
            response = await shop_call(
                cid,
                shop,
                "GET",
                "/catalog/search",
                params={
                    "q": req.query,
                    **({"product_type": req.product_type} if req.product_type else {}),
                    "limit": 10,
                },
                label="Catalog search",
            )
            response.raise_for_status()
            return shop, response.json().get("offers", [])
        except Exception:  # noqa: BLE001 - one shop failing must not sink the search.
            logger.exception("Shop %s search failed", shop.shop_id)
            return shop, None

    results = await asyncio.gather(*(one(shop) for shop in shops))
    conversation = CONVERSATIONS[cid]
    matches: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    shop_status: list[dict[str, Any]] = []
    async with LOCK:
        for shop, raw_offers in results:
            shop_status.append(
                {
                    "shop_id": shop.shop_id,
                    "shop_name": shop.name,
                    "reachable": raw_offers is not None,
                    "offers_returned": len(raw_offers or []),
                }
            )
            for raw in raw_offers or []:
                offer_ref = f"OFFER-{shop.shop_id.upper().replace('SHOP_', '')}-{len(conversation.offers) + 1}"
                offer = normalize_offer(shop, raw, offer_ref)
                conversation.offers[offer_ref] = offer
                reasons = exclusion_reasons(offer, req)
                offer["_excluded_because"] = reasons
                offer["_excluded_because_th"] = exclusion_reasons_th(offer, req)
                (excluded if reasons else matches).append(
                    {
                        **{k: v for k, v in offer.items() if not k.startswith("_")},
                        "excluded_because": reasons,
                        "excluded_because_th": offer["_excluded_because_th"],
                    }
                )
    matches.sort(key=lambda o: (o["price_minor"], o["delivery_date"] or ""))
    conversation.last_search = [o["offer_ref"] for o in matches] + [
        o["offer_ref"] for o in excluded
    ]
    emit(
        cid,
        "stage",
        stage="comparing_offers",
        label=f"Compared {len(matches) + len(excluded)} offers: {len(matches)} meet every requirement",
        label_th=f"เปรียบเทียบ {len(matches) + len(excluded)} ข้อเสนอ: ตรงทุกเงื่อนไข {len(matches)} รายการ",
        matches=[_offer_brief(o) for o in matches],
        excluded=[
            {**_offer_brief(o), "reasons": o["excluded_because"], "reasons_th": o["excluded_because_th"]}
            for o in excluded
        ],
    )
    return {
        "today": demo_today().isoformat(),
        "shops": shop_status,
        "matches": matches,
        "excluded": excluded,
    }


def _offer_brief(offer: dict[str, Any]) -> dict[str, Any]:
    return {
        "offer_ref": offer["offer_ref"],
        "shop_name": offer["shop_name"],
        "name": offer["name"],
        "price": money(offer["price_minor"], offer["currency"]),
        "delivery": f"{offer['delivery_weekday']} {offer['delivery_date']}",
        "delivery_th": (
            short_date_th(date.fromisoformat(offer["delivery_date"])) if offer["delivery_date"] else ""
        ),
        "warranty": (
            f"{offer['warranty_months']} months {'local' if offer['warranty_local'] else 'non-local'}"
        ),
        "warranty_th": warranty_th(offer),
        "image_url": offer["image_url"],
    }


def warranty_th(offer: dict[str, Any]) -> str:
    """'ประกันศูนย์ไทย 24 เดือน' or 'ประกันต่างประเทศ 12 เดือน'."""

    kind = "ประกันศูนย์ไทย" if offer["warranty_local"] else "ประกันต่างประเทศ"
    return f"{kind} {offer['warranty_months']} เดือน"


def _session_summary(shop: ShopConfig, session: dict[str, Any]) -> dict[str, Any]:
    totals = {t["type"]: int(t["amount"]) for t in session.get("totals") or []}
    currency = str(session.get("currency", "thb")).upper()
    options = session.get("fulfillment_options") or []
    selected = next(
        (o for o in options if o.get("id") == session.get("fulfillment_option_id")),
        options[0] if options else None,
    )
    return {
        "shop_id": shop.shop_id,
        "shop_name": shop.name,
        "acp_session_id": session.get("id"),
        "acp_status": session.get("status"),
        "currency": currency,
        "line_items": [
            {
                "name": li.get("name"),
                "product_id": (li.get("item") or {}).get("id"),
                "quantity": (li.get("item") or {}).get("quantity"),
                "total": money(int(li.get("total", 0)), currency),
                "base": money(int(li.get("base_amount", li.get("total", 0))), currency),
            }
            for li in session.get("line_items") or []
        ],
        "items_base": money(totals.get("items_base_amount", 0), currency),
        "discount": money(totals.get("items_discount", 0), currency),
        "discount_minor": totals.get("items_discount", 0),
        "coupon": _applied_coupon(session, currency),
        "subtotal": money(totals.get("subtotal", 0), currency),
        "tax": money(totals.get("tax", 0), currency),
        "shipping": money(totals.get("fulfillment", 0), currency),
        "total": money(totals.get("total", 0), currency),
        "total_minor": totals.get("total", 0),
        "delivery": (
            {
                "title": selected.get("title"),
                "carrier": selected.get("carrier_info"),
                "arrives": selected.get("subtitle"),
                "latest": selected.get("latest_delivery_time"),
            }
            if selected
            else None
        ),
    }


#: Why a shop refused a coupon, as the shopper reads it in Thai.
COUPON_REASONS_TH = {
    "discount_code_invalid": "ร้านไม่รู้จักโค้ดนี้",
    "discount_code_expired": "คูปองหมดอายุแล้ว",
    "discount_code_not_applicable": "ใช้กับสินค้าในตะกร้านี้ไม่ได้",
    "discount_code_minimum_not_met": "ยอดซื้อยังไม่ถึงขั้นต่ำ",
    "discount_code_combination_disallowed": "ใช้ได้ครั้งละหนึ่งคูปอง",
}


def _applied_coupon(session: dict[str, Any], currency: str) -> dict[str, Any] | None:
    for applied in (session.get("discounts") or {}).get("applied") or []:
        if applied.get("code"):
            return {
                "code": applied["code"],
                "name": (applied.get("coupon") or {}).get("name"),
                "amount": money(int(applied.get("amount", 0)), currency),
                "amount_minor": int(applied.get("amount", 0)),
            }
    return None


def _coupon_answer(session: dict[str, Any], code: str) -> dict[str, Any]:
    """The shop's answer for one submitted code: applied with its amount, or rejected with why."""

    currency = str(session.get("currency", "thb")).upper()
    discounts = session.get("discounts") or {}
    for applied in discounts.get("applied") or []:
        if applied.get("code") == code:
            amount = int(applied.get("amount", 0))
            return {"code": code, "applied": True, "amount": money(amount, currency), "amount_minor": amount}
    for rejected in discounts.get("rejected") or []:
        if rejected.get("code") == code:
            reason = str(rejected.get("reason", ""))
            return {
                "code": code,
                "applied": False,
                "reason": reason,
                "message": rejected.get("message"),
                "reason_th": COUPON_REASONS_TH.get(reason, "ร้านไม่รับคูปองนี้"),
            }
    return {"code": code, "applied": False, "reason": "no_answer", "message": "The shop did not answer for this code.", "reason_th": "ร้านไม่ได้ตอบกลับเรื่องคูปองนี้"}


def _saved_coupon(code: str) -> dict[str, Any] | None:
    return next((c for c in SAVED_COUPONS if str(c["code"]).upper() == code.upper()), None)


async def _submit_codes(cid: str, shop: ShopConfig, session_id: str, codes: list[str], label: str) -> dict[str, Any] | None:
    """Set the cart's coupon codes at the shop (ACP discount extension); the updated session, or None."""

    response = await shop_call(
        cid, shop, "POST", f"/checkout_sessions/{session_id}",
        json_body={"discounts": {"codes": codes}}, label=label,
    )
    return response.json() if response.status_code < 300 else None


async def _apply_best_saved_coupon(cid: str, shop: ShopConfig, checkout: Checkout, session: dict[str, Any]) -> dict[str, Any]:
    """Try each of the shopper's saved coupons for this shop and keep the one that saves most."""

    saved = [str(c["code"]).upper() for c in SAVED_COUPONS if c.get("shop_id") == shop.shop_id]
    if not saved:
        return session
    best: tuple[int, str, dict[str, Any]] | None = None
    last: str | None = None
    for code in saved:
        updated = await _submit_codes(cid, shop, checkout.session_id, [code], f"ACP try saved coupon {code}")
        if updated is None:
            continue
        last = code
        answer = _coupon_answer(updated, code)
        answer["source"] = "saved"
        checkout.coupon_attempts.append(answer)
        if answer["applied"] and (best is None or answer["amount_minor"] > best[0]):
            best = (answer["amount_minor"], code, updated)
    if best is None:
        if last is not None:
            cleared = await _submit_codes(cid, shop, checkout.session_id, [], "ACP remove rejected coupons")
            return cleared or session
        return session
    if best[1] != last:
        kept = await _submit_codes(cid, shop, checkout.session_id, [best[1]], f"ACP apply saved coupon {best[1]}")
        return kept or best[2]
    return best[2]


def _checkout_view(checkout: Checkout, offer: dict[str, Any] | None) -> dict[str, Any]:
    return {
        "checkout_ref": checkout.checkout_ref,
        "status": checkout.status,
        "approval": checkout.approval,
        "warranty": (
            f"{offer['warranty_months']}-month "
            f"{'local' if offer['warranty_local'] else 'non-local'} warranty"
            + (f" ({offer['warranty_provider']})" if offer.get("warranty_provider") else "")
            if offer
            else None
        ),
        "warranty_th": warranty_th(offer) if offer else None,
        "arrives_th": (
            f"ส่งถึงภายใน {short_date_th(date.fromisoformat(offer['delivery_date']))}"
            if offer and offer.get("delivery_date")
            else None
        ),
        **checkout.summary,
        "coupon_attempts": checkout.coupon_attempts,
        "order": checkout.order,
    }


def _words(text: str) -> set[str]:
    return {w for w in "".join(c.lower() if c.isalnum() else " " for c in text).split() if w}


def resolve_offer(conversation: Conversation, req: CartRequest) -> dict[str, Any]:
    """The offer the shopper chose, from this conversation's latest comparison.

    Accepts the exact OFFER_REF, or the shop the shopper named plus (when that
    shop had more than one qualifying offer) the product. Prefers offers that
    met every requirement; an excluded offer is only chosen when named.
    """

    if req.offer_ref:
        offer = conversation.offers.get(req.offer_ref)
        if offer is None:
            raise HTTPException(404, detail={"code": "UNKNOWN_OFFER", "message": f"{req.offer_ref} was not returned by a search in this conversation."})
        return offer
    if not conversation.last_search:
        raise HTTPException(404, detail={"code": "NO_SEARCH_YET", "message": "Search the shops before preparing a cart."})
    candidates = [conversation.offers[ref] for ref in conversation.last_search]
    if req.shop:
        wanted = _words(req.shop)
        candidates = [
            o for o in candidates
            if wanted <= _words(o["shop_name"]) | _words(o["shop_id"])
            or _words(o["shop_name"]) <= wanted
        ]
        if not candidates:
            raise HTTPException(404, detail={"code": "UNKNOWN_SHOP", "message": f"No offer from '{req.shop}' in the latest comparison."})
    if req.product_name:
        wanted = _words(req.product_name) - {"the", "a", "headphones", "headphone"}
        named = [o for o in candidates if wanted and wanted <= _words(o["name"])]
        candidates = named or candidates
    qualifying = [o for o in candidates if not o.get("_excluded_because")]
    pool = qualifying if (qualifying and not req.product_name) else candidates
    if len(pool) > 1:
        names = "; ".join(f"{o['shop_name']}: {o['name']}" for o in pool)
        raise HTTPException(409, detail={"code": "AMBIGUOUS_OFFER", "message": f"More than one offer fits. Ask the shopper which one: {names}"})
    return pool[0]


@app.post("/carts")
async def prepare_cart(req: CartRequest) -> dict[str, Any]:
    cid = req.conversation_id
    conversation = CONVERSATIONS[cid]
    offer = resolve_offer(conversation, req)
    shop = SHOPS_BY_ID[offer["shop_id"]]
    emit(cid, "stage", stage="preparing_cart", label=f"Preparing {shop.name}'s cart",
         label_th=f"กำลังเตรียมตะกร้าที่ {shop.name}", offer=_offer_brief(offer))

    # One purchase in flight per conversation: any earlier unsubmitted cart is
    # cancelled at its shop so it can never be completed by mistake.
    for earlier in conversation.checkouts.values():
        if earlier.status == "open":
            await _cancel_at_shop(cid, earlier, reason="superseded")

    buyer = DEMO_BUYER.get("buyer") or {"first_name": "Demo", "last_name": "Shopper", "email": "demo.shopper@example.com"}
    address = DEMO_BUYER.get("address") or {
        "name": "Demo Shopper", "line_one": "1 Demo Road", "city": "Bangkok",
        "state": "TH-10", "country": "TH", "postal_code": "10110",
    }
    created = await shop_call(
        cid, shop, "POST", "/checkout_sessions",
        json_body={
            "items": [{"id": offer["product_id"], "quantity": req.quantity}],
            "buyer": buyer,
            "fulfillment_address": address,
        },
        label="ACP create checkout session",
    )
    if created.status_code >= 300:
        raise HTTPException(502, detail={"code": "SHOP_REJECTED_CART", "message": created.text[:300]})
    session = created.json()
    option_id = session.get("fulfillment_option_id") or next(
        (o["id"] for o in session.get("fulfillment_options") or []), None
    )
    if option_id:
        updated = await shop_call(
            cid, shop, "POST", f"/checkout_sessions/{session['id']}",
            json_body={"fulfillment_option_id": option_id},
            label="ACP select delivery option",
        )
        if updated.status_code < 300:
            session = updated.json()

    checkout = Checkout(
        checkout_ref=f"CHECKOUT-{uuid.uuid4().hex[:6].upper()}",
        shop_id=shop.shop_id,
        session_id=session["id"],
        offer_ref=offer["offer_ref"],
        prepared_in_request=req.request_id,
    )
    session = await _apply_best_saved_coupon(cid, shop, checkout, session)
    checkout.summary = _session_summary(shop, session)
    conversation.checkouts[checkout.checkout_ref] = checkout
    view = _checkout_view(checkout, offer)
    emit(cid, "stage", stage="awaiting_approval",
         label=f"Waiting for the shopper to approve checkout at {shop.name}",
         label_th=f"รอผู้ซื้อยืนยันการชำระเงินที่ {shop.name}", checkout=view)
    return {"checkout": view, "approval_required": True}


@app.get("/checkouts")
async def list_checkouts(conversation_id: str = Query(...)) -> dict[str, Any]:
    conversation = CONVERSATIONS[conversation_id]
    return {
        "checkouts": [
            _checkout_view(c, conversation.offers.get(c.offer_ref))
            for c in conversation.checkouts.values()
        ]
    }


@app.post("/checkouts/{checkout_ref}/complete")
async def complete_checkout(checkout_ref: str, req: CheckoutActionRequest) -> dict[str, Any]:
    cid = req.conversation_id
    conversation = CONVERSATIONS[cid]
    checkout = _find_checkout(conversation, checkout_ref)
    # The approval gate. A checkout can only be completed in a later turn than
    # the one that prepared it and asked the shopper for approval, and only
    # while that approval request is still open.
    if checkout.status != "open" or checkout.approval != "pending":
        raise HTTPException(409, detail={"code": "CHECKOUT_NOT_OPEN", "message": f"This checkout is {checkout.status} ({checkout.approval})."})
    if checkout.prepared_in_request == req.request_id:
        emit(cid, "gate", label="Checkout blocked: the shopper has not yet been asked to approve",
             label_th="ระงับการชำระเงิน: ยังไม่ได้ขอความยืนยันจากผู้ซื้อ", checkout_ref=checkout_ref)
        raise HTTPException(409, detail={"code": "APPROVAL_REQUIRED", "message": "The shopper has not seen this cart yet. Show the total and ask for explicit approval; checkout can only run in a later turn."})

    shop = SHOPS_BY_ID[checkout.shop_id]
    checkout.approval = "approved"
    emit(cid, "stage", stage="checking_out", label=f"Shopper approved: checking out at {shop.name}",
         label_th=f"ผู้ซื้อยืนยันแล้ว: กำลังชำระเงินที่ {shop.name}")
    card = DEMO_BUYER.get("card") or {}
    total_minor = int(checkout.summary.get("total_minor") or 0)
    delegated = await shop_call(
        cid, shop, "POST", "/agentic_commerce/delegate_payment", psp=True,
        json_body={
            "payment_method": {
                "type": "card",
                "card_number_type": "fpan",
                "number": str(card.get("number", "4242424242424242")),
                "exp_month": str(card.get("exp_month", "12")),
                "exp_year": str(card.get("exp_year", "2030")),
                "display_card_funding_type": "credit",
                "display_last4": str(card.get("number", "4242424242424242"))[-4:],
            },
            "allowance": {
                "reason": "one_time",
                "max_amount": max(total_minor, 1),
                "currency": str(checkout.summary.get("currency", "THB")).lower(),
                "checkout_session_id": checkout.session_id,
                "merchant_id": shop.shop_id,
                "expires_at": (datetime.now(UTC) + timedelta(minutes=15)).isoformat(),
            },
            "risk_signals": [{"type": "card_testing", "action": "authorized"}],
        },
        label="Delegate payment (mock PSP vault token)",
    )
    if delegated.status_code >= 300:
        checkout.approval = "pending"
        raise HTTPException(502, detail={"code": "PAYMENT_DELEGATION_FAILED", "message": delegated.text[:300]})
    token = delegated.json().get("id")
    completed = await shop_call(
        cid, shop, "POST", f"/checkout_sessions/{checkout.session_id}/complete",
        json_body={"payment_data": {"token": token, "provider": "stripe"}},
        label="ACP complete checkout",
    )
    if completed.status_code >= 300:
        checkout.approval = "pending"
        raise HTTPException(502, detail={"code": "SHOP_REJECTED_CHECKOUT", "message": completed.text[:300]})
    session = completed.json()
    checkout.status = "completed"
    checkout.summary = _session_summary(shop, session)
    checkout.order = session.get("order")
    view = _checkout_view(checkout, conversation.offers.get(checkout.offer_ref))
    emit(cid, "stage", stage="order_confirmed", label=f"{shop.name} confirmed order {(checkout.order or {}).get('id')} (demo)",
         label_th=f"{shop.name} ยืนยันคำสั่งซื้อ {(checkout.order or {}).get('id')} (เดโม)", checkout=view)
    return {"checkout": view, "demo_notice": "Mock order at a demo shop. No real payment was taken."}


def _find_checkout(conversation: Conversation, checkout_ref: str) -> Checkout:
    """A checkout by ref, or with ``current`` the conversation's latest one."""

    if checkout_ref == "current":
        if not conversation.checkouts:
            raise HTTPException(404, detail={"code": "NO_CART", "message": "There is no prepared cart in this conversation."})
        return list(conversation.checkouts.values())[-1]
    checkout = conversation.checkouts.get(checkout_ref)
    if checkout is None:
        raise HTTPException(404, detail={"code": "UNKNOWN_CHECKOUT", "message": "No such checkout in this conversation."})
    return checkout


async def _cancel_at_shop(cid: str, checkout: Checkout, *, reason: ApprovalState) -> None:
    shop = SHOPS_BY_ID[checkout.shop_id]
    response = await shop_call(
        cid, shop, "POST", f"/checkout_sessions/{checkout.session_id}/cancel",
        json_body={}, label="ACP cancel checkout session",
    )
    if response.status_code < 300:
        checkout.summary = _session_summary(shop, response.json())
    checkout.status = "canceled"
    checkout.approval = reason


@app.post("/checkouts/{checkout_ref}/cancel")
async def cancel_checkout(checkout_ref: str, req: CheckoutActionRequest) -> dict[str, Any]:
    cid = req.conversation_id
    checkout = _find_checkout(CONVERSATIONS[cid], checkout_ref)
    if checkout.status != "open":
        raise HTTPException(409, detail={"code": "CHECKOUT_NOT_OPEN", "message": f"This checkout is already {checkout.status}."})
    await _cancel_at_shop(cid, checkout, reason="declined")
    view = _checkout_view(checkout, CONVERSATIONS[cid].offers.get(checkout.offer_ref))
    emit(cid, "stage", stage="checkout_declined", label="Shopper declined: checkout cancelled, no order placed",
         label_th="ผู้ซื้อปฏิเสธ: ยกเลิกการชำระเงิน ไม่มีคำสั่งซื้อ", checkout=view)
    return {"checkout": view}


@app.get("/coupons")
async def saved_coupons() -> dict[str, Any]:
    """The demo shopper's saved coupons (codes and card text; shops decide validity)."""

    return {
        "coupons": [
            {
                "code": str(c["code"]).upper(),
                "shop_id": c.get("shop_id"),
                "shop_name": SHOPS_BY_ID[c["shop_id"]].name if c.get("shop_id") in SHOPS_BY_ID else None,
                "label": c.get("label"),
                "label_th": c.get("label_th"),
            }
            for c in SAVED_COUPONS
        ]
    }


class CouponRequest(CheckoutActionRequest):
    code: str = Field(min_length=1, max_length=40)


@app.post("/checkouts/{checkout_ref}/coupon")
async def apply_coupon(checkout_ref: str, req: CouponRequest) -> dict[str, Any]:
    """Apply one coupon code to an open cart; the shop accepts or rejects it.

    A cart holds one coupon: an accepted code replaces the current one, a
    rejected code leaves the cart as it was. Any change to the cart's total
    restarts the approval: checkout can then only run in a later turn, after
    the shopper has seen the new total.
    """

    cid = req.conversation_id
    conversation = CONVERSATIONS[cid]
    checkout = _find_checkout(conversation, checkout_ref)
    if checkout.status != "open" or checkout.approval != "pending":
        raise HTTPException(409, detail={"code": "CHECKOUT_NOT_OPEN", "message": f"Coupons can only be applied to an open cart; this one is {checkout.status}."})
    shop = SHOPS_BY_ID[checkout.shop_id]
    code = req.code.strip().upper()
    previous = (checkout.summary.get("coupon") or {}).get("code")
    if previous == code:
        answer = {"code": code, "applied": True, "amount": checkout.summary["coupon"]["amount"],
                  "amount_minor": checkout.summary["coupon"]["amount_minor"], "already_applied": True}
        return {"checkout": _checkout_view(checkout, conversation.offers.get(checkout.offer_ref)), "result": answer}

    updated = await _submit_codes(cid, shop, checkout.session_id, [code], f"ACP apply coupon {code}")
    if updated is None:
        raise HTTPException(502, detail={"code": "SHOP_REJECTED_UPDATE", "message": "The shop did not accept the cart update."})
    answer = _coupon_answer(updated, code)
    answer["source"] = "saved" if _saved_coupon(code) else "typed"
    checkout.coupon_attempts.append(answer)
    if answer["applied"]:
        checkout.summary = _session_summary(shop, updated)
        checkout.prepared_in_request = req.request_id
    else:
        restored = await _submit_codes(
            cid, shop, checkout.session_id, [previous] if previous else [],
            f"ACP keep coupon {previous}" if previous else "ACP remove rejected coupon",
        )
        if restored is not None:
            checkout.summary = _session_summary(shop, restored)
    view = _checkout_view(checkout, conversation.offers.get(checkout.offer_ref))
    if answer["applied"]:
        emit(cid, "stage", stage="awaiting_approval",
             label=f"Coupon {code} applied at {shop.name}: −{answer['amount']}. Waiting for the shopper to approve the new total",
             label_th=f"ใช้คูปอง {code} ที่ {shop.name}: ลด {answer['amount']} รอผู้ซื้อยืนยันยอดใหม่", checkout=view)
    else:
        emit(cid, "stage", stage="awaiting_approval",
             label=f"{shop.name} rejected coupon {code}: {answer.get('message')}",
             label_th=f"{shop.name} ไม่รับคูปอง {code}: {answer['reason_th']}", checkout=view)
    return {"checkout": view, "result": answer}


@app.get("/events")
async def events(conversation_id: str = Query(...)) -> StreamingResponse:
    """Server-sent activity events for one conversation, replaying history first."""

    queue: asyncio.Queue = asyncio.Queue()
    SUBSCRIBERS[conversation_id].add(queue)
    history = list(CONVERSATIONS[conversation_id].events)

    async def stream() -> AsyncIterator[str]:
        try:
            for event in history:
                yield f"data: {json.dumps(event, default=str)}\n\n"
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15)
                    yield f"data: {json.dumps(event, default=str)}\n\n"
                except TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            SUBSCRIBERS[conversation_id].discard(queue)

    return StreamingResponse(stream(), media_type="text/event-stream")


@app.get("/images/{shop_id}/{filename}")
async def image(shop_id: str, filename: str) -> Response:
    shop = SHOPS_BY_ID.get(shop_id)
    if shop is None or "/" in filename or ".." in filename:
        raise HTTPException(404)
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        upstream = await client.get(f"{shop.base_url}/shop-images/{filename}")
    if upstream.status_code != 200:
        raise HTTPException(404)
    return Response(
        upstream.content,
        media_type=upstream.headers.get("content-type", "image/svg+xml"),
        headers={"Cache-Control": "public, max-age=3600"},
    )
