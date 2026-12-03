# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Coupon evidence from the multi-shop tools: what the model may say comes
only from the shop's answer, applied or rejected."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from orchestrator.src.tools import shops

CART = {
    "shop_name": "Shop B",
    "acp_session_id": "checkout_1",
    "acp_status": "ready_for_payment",
    "line_items": [
        {"quantity": 1, "name": "QuietWave 2 Wireless Noise-Cancelling Headphones", "total": "฿8,990"}
    ],
    "items_base": "฿9,490",
    "coupon": {"code": "QW500", "name": "฿500 off headphones", "amount": "฿500", "amount_minor": 50000},
    "subtotal": "฿8,990",
    "tax": "฿0",
    "shipping": "฿0",
    "total": "฿8,990",
    "coupon_attempts": [
        {"code": "QW500", "applied": True, "amount": "฿500", "amount_minor": 50000},
    ],
}


def _tools(monkeypatch: pytest.MonkeyPatch, post=None, get=None):
    if post is not None:
        monkeypatch.setattr(shops, "_post", post)
    if get is not None:
        monkeypatch.setattr(shops, "_get", get)
    identity = SimpleNamespace(conversation_id="conv-1", request_id="req-2")
    return {t.name: t for t in shops.build_shop_tools(None, identity)}


def test_cart_lines_show_the_shop_applied_coupon_and_totals() -> None:
    text = "\n".join(shops._checkout_lines(CART))

    assert "Coupon QW500 applied by the shop" in text
    assert "-฿500 (price before coupon ฿9,490)" in text
    assert "TOTAL ฿8,990" in text


def test_a_rejected_coupon_carries_the_shops_reason(monkeypatch: pytest.MonkeyPatch) -> None:
    cart = {**CART, "coupon": None, "total": "฿9,490"}
    sent: dict = {}

    def post(path, body):
        sent.update(path=path, body=body)
        return 200, {
            "checkout": cart,
            "result": {
                "code": "BLACKFRIDAY",
                "applied": False,
                "reason": "discount_code_expired",
                "message": "Code 'BLACKFRIDAY' expired on 2026-11-30.",
            },
        }

    text = _tools(monkeypatch, post=post)["apply_shop_coupon_tool"].invoke({"code": "blackfriday"})

    assert sent["path"] == "/checkouts/current/coupon"
    assert sent["body"] == {"conversation_id": "conv-1", "request_id": "req-2", "code": "blackfriday"}
    assert "COUPON BLACKFRIDAY REJECTED BY SHOP B" in text
    assert "expired on 2026-11-30" in text
    assert "the cart is unchanged; no order placed" in text
    assert "APPROVAL REQUIRED" in text


def test_an_applied_coupon_still_needs_approval(monkeypatch: pytest.MonkeyPatch) -> None:
    def post(path, body):
        return 200, {"checkout": CART, "result": {"code": "QW500", "applied": True, "amount": "฿500"}}

    text = _tools(monkeypatch, post=post)["apply_shop_coupon_tool"].invoke({"code": "QW500"})

    assert "COUPON QW500 APPLIED BY SHOP B: -฿500 (no order placed)" in text
    assert "TOTAL ฿8,990" in text
    assert "Checkout cannot run in this turn" in text


def test_saved_coupons_list_their_shop(monkeypatch: pytest.MonkeyPatch) -> None:
    def get(path):
        assert path == "/coupons"
        return 200, {
            "coupons": [
                {"code": "QW500", "shop_name": "Shop B", "label": "฿500 off headphones", "label_th": "ลด ฿500"}
            ]
        }

    text = _tools(monkeypatch, get=get)["list_saved_coupons_tool"].invoke({})

    assert "SAVED COUPONS" in text
    assert "- QW500 for Shop B: ฿500 off headphones" in text


def test_a_refused_coupon_call_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    def post(path, body):
        return 409, {"detail": {"code": "CHECKOUT_NOT_OPEN", "message": "this one is completed."}}

    text = _tools(monkeypatch, post=post)["apply_shop_coupon_tool"].invoke({"code": "QW500"})

    assert text.startswith(f"{shops.SHOP_EVIDENCE_PREFIX} — REFUSED (CHECKOUT_NOT_OPEN, HTTP 409)")
