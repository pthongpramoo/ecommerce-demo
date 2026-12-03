# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Multi-shop commerce tools: search participating shops, prepare a shop's
cart, and check out only after the shopper approves.

Each tool is a thin client of the platform commerce connector. The connector
talks ACP to the independent shops and owns the approval gate: a checkout can
only complete in a later turn than the one that prepared it, so nothing the
model says in the turn that builds the cart can place the order.

Results are plain text the model and the grounding editor both read. Every
line is a fact the selected shop or the connector returned this turn.
"""

from __future__ import annotations

import os
from datetime import date
from typing import TYPE_CHECKING, Any

import httpx
from pydantic import BaseModel, Field

if TYPE_CHECKING:
    from ..agenttypes import State
    from ..runtime.identity import RequestIdentity

#: Prefix that marks a shop tool result as grounding evidence.
SHOP_EVIDENCE_PREFIX = "MULTI_SHOP_EVIDENCE"

SHOP_TOOL_NAMES = (
    "search_shop_offers_tool",
    "prepare_shop_cart_tool",
    "complete_shop_checkout_tool",
    "cancel_shop_checkout_tool",
    "list_saved_coupons_tool",
    "apply_shop_coupon_tool",
)


def _connector_url() -> str:
    return os.environ.get(
        "COMMERCE_CONNECTOR_URL", "http://commerce-connector:8020"
    ).rstrip("/")


def _post(path: str, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    try:
        with httpx.Client(timeout=httpx.Timeout(30.0)) as client:
            response = client.post(f"{_connector_url()}{path}", json=body)
    except httpx.HTTPError as exc:
        return 0, {"detail": {"code": "CONNECTOR_UNREACHABLE", "message": type(exc).__name__}}
    try:
        payload = response.json()
    except ValueError:
        payload = {"detail": {"code": "BAD_RESPONSE", "message": response.text[:200]}}
    return response.status_code, payload


def _get(path: str) -> tuple[int, dict[str, Any]]:
    try:
        with httpx.Client(timeout=httpx.Timeout(30.0)) as client:
            response = client.get(f"{_connector_url()}{path}")
    except httpx.HTTPError as exc:
        return 0, {"detail": {"code": "CONNECTOR_UNREACHABLE", "message": type(exc).__name__}}
    try:
        return response.status_code, response.json()
    except ValueError:
        return response.status_code, {"detail": {"code": "BAD_RESPONSE", "message": response.text[:200]}}


def _error_text(status: int, payload: dict[str, Any]) -> str:
    detail = payload.get("detail")
    if isinstance(detail, dict):
        code, message = detail.get("code", "ERROR"), detail.get("message", "")
    else:
        code, message = "ERROR", str(detail or "")
    return f"{SHOP_EVIDENCE_PREFIX} — REFUSED ({code}, HTTP {status}): {message}"


class _SearchShopOffersInput(BaseModel):
    query: str = Field(
        description=(
            "Short product search text in English (translate a Thai request), "
            "e.g. 'wireless noise cancelling headphones commuting'."
        ),
        max_length=200,
    )
    product_type: str | None = Field(
        default=None,
        description=(
            "The product noun the shopper asked for, e.g. 'headphones', 'earbuds', "
            "'speaker', 'smartwatch', 'fitness band', 'power bank', 'charger', "
            "'keyboard', 'mouse', 'tablet', 'robot vacuum', 'air purifier', "
            "'air fryer', 'coffee machine'."
        ),
        max_length=60,
    )
    max_price_thb: float | None = Field(
        default=None,
        description="The shopper's stated maximum price per item in Thai baht. Null if none was stated.",
        ge=0,
    )
    deliver_by: date | None = Field(
        default=None,
        description=(
            "Latest acceptable delivery date (ISO YYYY-MM-DD), resolved from the "
            "shopper's words against TODAY, e.g. 'by Friday' is the coming Friday. "
            "Null if no deadline was stated."
        ),
    )
    require_local_warranty: bool = Field(
        default=False,
        description="True only if the shopper asked for a local (Thai) warranty.",
    )
    required_features: list[str] = Field(
        default_factory=list,
        description=(
            "Features the shopper explicitly required, as short English phrases such as "
            "'wireless' or 'noise cancelling'. At most 6."
        ),
        max_length=6,
    )


class _PrepareShopCartInput(BaseModel):
    shop: str = Field(
        description="The shop the shopper chose, as named in the comparison, e.g. 'Shop B'.",
        max_length=60,
    )
    product_name: str | None = Field(
        default=None,
        description=(
            "The chosen product's name from the comparison. Needed only when "
            "that shop had more than one offer; otherwise null."
        ),
        max_length=200,
    )
    quantity: int = Field(default=1, ge=1, le=5)


class _ApplyShopCouponInput(BaseModel):
    code: str = Field(
        description=(
            "The coupon code to apply to the prepared cart, exactly as the shopper "
            "typed it or as listed in their saved coupons, e.g. 'QW500'."
        ),
        min_length=1,
        max_length=40,
    )


def _offer_line(offer: dict[str, Any]) -> str:
    price = f"฿{offer['price_minor'] / 100:,.0f}"
    warranty = (
        f"{offer['warranty_months']}-month "
        f"{'local' if offer['warranty_local'] else 'NON-local'} warranty"
        + (f" ({offer['warranty_provider']})" if offer.get("warranty_provider") else "")
    )
    return (
        f"- {offer['shop_name']} | {offer['name']} | "
        f"{price} | arrives {offer['delivery_weekday']} {offer['delivery_date']}"
        f"{' (free delivery)' if not offer.get('delivery_fee_minor') else ''} | {warranty} | "
        f"features: {', '.join(offer.get('features') or [])}"
    )


def _checkout_lines(checkout: dict[str, Any]) -> list[str]:
    delivery = checkout.get("delivery") or {}
    lines = [
        f"Shop: {checkout.get('shop_name')} (ACP checkout session {checkout.get('acp_session_id')}, "
        f"shop status {checkout.get('acp_status')})",
        "Items:",
        *[
            f"- {li['quantity']} x {li['name']} — {li.get('base') or li['total']}"
            for li in checkout.get("line_items") or []
        ],
    ]
    coupon = checkout.get("coupon")
    if coupon:
        lines.append(
            f"Coupon {coupon['code']} applied by the shop ({coupon.get('name')}): "
            f"-{coupon['amount']} (price before coupon {checkout.get('items_base')})"
        )
    lines.append(
        f"Subtotal {checkout.get('subtotal')}, tax {checkout.get('tax')}, "
        f"shipping {checkout.get('shipping')}, TOTAL {checkout.get('total')}"
    )
    for attempt in checkout.get("coupon_attempts") or []:
        if not attempt.get("applied"):
            lines.append(
                f"Coupon {attempt['code']} rejected by the shop: {attempt.get('message')}"
            )
    if delivery:
        lines.append(
            f"Delivery: {delivery.get('title')} via {delivery.get('carrier')}, "
            f"{delivery.get('arrives')}"
        )
    if checkout.get("warranty"):
        lines.append(f"Warranty: {checkout['warranty']}")
    return lines


def build_shop_tools(state: State, identity: RequestIdentity):
    """The multi-shop tools for one turn."""

    from langchain_core.tools import tool

    ids = {
        "conversation_id": identity.conversation_id,
        "request_id": identity.request_id,
    }

    @tool(args_schema=_SearchShopOffersInput, return_direct=False)
    def search_shop_offers_tool(
        query: str,
        product_type: str | None = None,
        max_price_thb: float | None = None,
        deliver_by: date | None = None,
        require_local_warranty: bool = False,
        required_features: list[str] | None = None,
    ) -> str:
        """Search every participating partner shop on the platform and compare
        their offers against the shopper's budget, delivery deadline, warranty
        and feature requirements. Returns the offers that meet every stated
        requirement and the ones that do not, each with the reason. Use for
        requests that ask to compare shops or that state price, delivery-date
        or warranty requirements across shops. Call once per request.
        """

        status, payload = _post(
            "/offers/search",
            {
                **ids,
                "query": query,
                "product_type": product_type,
                "max_price_minor": (
                    int(round(max_price_thb * 100)) if max_price_thb is not None else None
                ),
                "deliver_by": deliver_by.isoformat() if deliver_by else None,
                "require_local_warranty": require_local_warranty,
                "required_features": required_features or [],
            },
        )
        if status != 200:
            return _error_text(status, payload)
        shops = payload.get("shops") or []
        matches = payload.get("matches") or []
        excluded = payload.get("excluded") or []
        lines = [
            f"{SHOP_EVIDENCE_PREFIX} — SHOP OFFER COMPARISON (today {payload.get('today')})",
            "Shops searched: "
            + "; ".join(
                f"{s['shop_name']} ({'returned ' + str(s['offers_returned']) + ' offers' if s['reachable'] else 'UNREACHABLE'})"
                for s in shops
            ),
            f"Offers meeting every stated requirement ({len(matches)}), cheapest first:",
            *([_offer_line(o) for o in matches] or ["- none"]),
            f"Offers ruled out ({len(excluded)}):",
            *(
                [
                    f"- {o['shop_name']} | {o['name']} | ruled out: {'; '.join(o['excluded_because'])}"
                    for o in excluded
                ]
                or ["- none"]
            ),
            "Prices, delivery dates and warranties are as published by each shop "
            "(mock demo shops). Nothing has been added to any cart.",
        ]
        return "\n".join(lines)

    @tool(args_schema=_PrepareShopCartInput, return_direct=False)
    def prepare_shop_cart_tool(
        shop: str, product_name: str | None = None, quantity: int = 1
    ) -> str:
        """Create or replace the shopper's cart at the shop they chose from the
        latest shop offer comparison in this conversation. The shop returns
        the authoritative items, total and delivery. Use only after the
        shopper has chosen a shop's offer. This never places an order: after
        it, show the shop's total and ask whether to continue to checkout.
        """

        status, payload = _post(
            "/carts",
            {**ids, "shop": shop, "product_name": product_name, "quantity": quantity},
        )
        if status != 200:
            return _error_text(status, payload)
        checkout = payload["checkout"]
        return "\n".join(
            [
                f"{SHOP_EVIDENCE_PREFIX} — CART PREPARED AT {checkout.get('shop_name', '').upper()} (no order placed)",
                *_checkout_lines(checkout),
                "Saved coupons for this shop were tried automatically; the shop "
                "applied at most one, shown above with its discount."
                if checkout.get("coupon_attempts")
                else "The shopper has no saved coupon for this shop.",
                "APPROVAL REQUIRED: the order has NOT been placed. Tell the shopper the "
                "shop, item, any coupon discount, total, delivery and warranty above and "
                "ask whether to continue to checkout. Checkout cannot run in this turn.",
            ]
        )

    @tool(return_direct=False)
    def complete_shop_checkout_tool() -> str:
        """Place the order for the cart prepared earlier in this conversation.
        Call ONLY when the shopper's current message explicitly approves
        continuing to checkout (for example "yes, continue" or "place the
        order"). Never call it in the turn the cart was prepared, and never on
        an ambiguous or unrelated message. The platform refuses it unless
        approval was asked for in an earlier turn.
        """

        status, payload = _post("/checkouts/current/complete", ids)
        if status != 200:
            return _error_text(status, payload)
        checkout = payload["checkout"]
        order = checkout.get("order") or {}
        return "\n".join(
            [
                f"{SHOP_EVIDENCE_PREFIX} — ORDER CONFIRMED BY {checkout.get('shop_name', '').upper()} (demo)",
                f"Order ID: {order.get('id')}",
                *_checkout_lines(checkout),
                "This is a mock order at a demo shop; no real payment was taken.",
                "The order is placed: the assistant cannot cancel or change it. "
                "Cancellations and returns go to the shop directly.",
            ]
        )

    @tool(return_direct=False)
    def cancel_shop_checkout_tool() -> str:
        """Cancel the prepared, unsubmitted cart in this conversation when the
        shopper declines to continue to checkout. No order is placed.
        """

        status, payload = _post("/checkouts/current/cancel", ids)
        if status != 200:
            return _error_text(status, payload)
        checkout = payload["checkout"]
        return "\n".join(
            [
                f"{SHOP_EVIDENCE_PREFIX} — CHECKOUT CANCELLED AT {checkout.get('shop_name', '').upper()}",
                "The cart was not submitted. No order was placed and nothing was charged.",
            ]
        )

    @tool(return_direct=False)
    def list_saved_coupons_tool() -> str:
        """List the coupons the shopper has saved on the platform, with the shop
        each one is for. Use when the shopper asks which coupons or discounts
        they have. Whether a coupon is valid for a cart is decided by the shop
        when it is applied.
        """

        status, payload = _get("/coupons")
        if status != 200:
            return _error_text(status, payload)
        coupons = payload.get("coupons") or []
        if not coupons:
            return f"{SHOP_EVIDENCE_PREFIX} — SAVED COUPONS: the shopper has none."
        return "\n".join(
            [
                f"{SHOP_EVIDENCE_PREFIX} — SAVED COUPONS (the shop decides validity when applied)",
                *[
                    f"- {c['code']} for {c.get('shop_name')}: {c.get('label')} "
                    f"(Thai card text: {c.get('label_th')})"
                    for c in coupons
                ],
            ]
        )

    @tool(args_schema=_ApplyShopCouponInput, return_direct=False)
    def apply_shop_coupon_tool(code: str) -> str:
        """Apply a coupon code to the cart prepared in this conversation. The
        shop accepts or rejects it and returns the new total; a cart holds one
        coupon. Use when the shopper gives a code or asks to use one of their
        saved coupons. Never places an order: after it, show the new total and
        ask again whether to continue to checkout.
        """

        status, payload = _post("/checkouts/current/coupon", {**ids, "code": code})
        if status != 200:
            return _error_text(status, payload)
        checkout = payload["checkout"]
        result = payload.get("result") or {}
        if result.get("applied"):
            head = (
                f"{SHOP_EVIDENCE_PREFIX} — COUPON {result.get('code')} APPLIED BY "
                f"{checkout.get('shop_name', '').upper()}: -{result.get('amount')} (no order placed)"
            )
        else:
            head = (
                f"{SHOP_EVIDENCE_PREFIX} — COUPON {result.get('code')} REJECTED BY "
                f"{checkout.get('shop_name', '').upper()}: {result.get('message')} "
                "(the cart is unchanged; no order placed)"
            )
        return "\n".join(
            [
                head,
                *_checkout_lines(checkout),
                "APPROVAL REQUIRED: tell the shopper the result and the cart total above "
                "and ask whether to continue to checkout. Checkout cannot run in this turn.",
            ]
        )

    return (
        search_shop_offers_tool,
        prepare_shop_cart_tool,
        complete_shop_checkout_tool,
        cancel_shop_checkout_tool,
        list_saved_coupons_tool,
        apply_shop_coupon_tool,
    )
