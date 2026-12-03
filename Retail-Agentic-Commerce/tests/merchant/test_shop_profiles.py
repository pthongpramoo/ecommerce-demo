# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
"""The booth demo shop profiles (deploy/shops/shop_*.json).

The scripted booth request must match exactly Shop A's AeroSound Q5 and Shop
B's QuietWave 2 across all four shops, and free-form shopper words must find
the right products.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from src.merchant.shop_profile import (
    estimated_delivery_date,
    get_shop_profile,
    search_profile_catalog,
)

SHOPS_DIR = Path(__file__).resolve().parents[2] / "deploy" / "shops"
SHOP_IDS = ("shop_a", "shop_b", "shop_c", "shop_d")
DEMO_MONDAY = date(2026, 12, 7)


def _use_shop(monkeypatch: pytest.MonkeyPatch, shop_id: str) -> dict:
    path = SHOPS_DIR / f"{shop_id}.json"
    monkeypatch.setenv("SHOP_PROFILE_PATH", str(path))
    monkeypatch.setenv("DEMO_TODAY", DEMO_MONDAY.isoformat())
    get_shop_profile.cache_clear()
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def _fresh_profile_cache():
    yield
    get_shop_profile.cache_clear()


def _names(results: list[dict]) -> list[str]:
    return [p["name"] for p in results]


@pytest.mark.parametrize("shop_id", SHOP_IDS)
def test_profile_is_well_formed(monkeypatch: pytest.MonkeyPatch, shop_id: str) -> None:
    profile = _use_shop(monkeypatch, shop_id)
    ids = [p["id"] for p in profile["products"]]

    assert len(ids) == len(set(ids)), "product ids must be unique"
    for product in profile["products"]:
        assert product["id"].startswith(shop_id[-1] + "_")
        assert product["price_minor"] > 0
        assert (SHOPS_DIR / "images" / f"{product['id']}.svg").is_file()


def test_the_booth_script_matches_exactly_two_offers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Wireless noise-cancelling headphones, under ฿10,000, by Friday, local warranty."""

    friday = date(2026, 12, 11)
    matches = []
    for shop_id in SHOP_IDS:
        _use_shop(monkeypatch, shop_id)
        for product in search_profile_catalog(
            "wireless noise-cancelling headphones commuting", product_type="headphones"
        ):
            text = " ".join([product["name"], *product["features"]]).lower()
            if (
                product["stock_count"] > 0
                and product["price_minor"] <= 10_000 * 100
                and estimated_delivery_date(product, DEMO_MONDAY) <= friday
                and product["warranty"]["local"]
                and "wireless" in text
                and "noise cancelling" in text.replace("-", " ")
            ):
                matches.append(product["id"])

    assert sorted(matches) == ["a_aerosound_q5", "b_quietwave_2"]


@pytest.mark.parametrize(
    ("query", "product_type", "expected_type"),
    [
        ("smart watch for running", "smart watch", "smartwatch"),
        ("earphones", "earphones", "true wireless earbuds"),
        ("vacuum cleaner for pet hair", "vacuum", "robot vacuum"),
        ("portable charger for laptop", "portable charger", "power bank"),
        ("air purifier pm2.5", None, "air purifier"),
    ],
)
def test_shopper_words_find_the_product_type(
    monkeypatch: pytest.MonkeyPatch,
    query: str,
    product_type: str | None,
    expected_type: str,
) -> None:
    found = []
    for shop_id in SHOP_IDS:
        _use_shop(monkeypatch, shop_id)
        found += search_profile_catalog(query, product_type=product_type)

    assert found, f"nothing found for {query!r}"
    assert {p["product_type"] for p in found} == {expected_type}, _names(found)


def test_an_untyped_search_keeps_to_strong_matches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """'wireless' alone must not pull every mouse and keyboard into a headphones search."""

    _use_shop(monkeypatch, "shop_a")
    found = search_profile_catalog("wireless noise cancelling headphones")

    assert "AeroSound Q5 Wireless Noise-Cancelling Headphones" in _names(found)
    assert not any(
        "mouse" in p["product_type"] or "keyboard" in p["product_type"] for p in found
    )


def test_a_shop_without_the_type_offers_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Shop B sells no air fryer; its air purifier is not a substitute."""

    _use_shop(monkeypatch, "shop_b")

    assert search_profile_catalog("air fryer", product_type="air fryer") == []


# --- coupons -------------------------------------------------------------


def _cart_line(monkeypatch: pytest.MonkeyPatch, shop_id: str, product_id: str):
    """One line of a shop's cart, as the checkout service builds it."""

    from src.merchant.db.models import Product

    profile = _use_shop(monkeypatch, shop_id)
    item = next(p for p in profile["products"] if p["id"] == product_id)
    product = Product(
        id=item["id"],
        sku=item["sku"],
        name=item["name"],
        base_price=item["price_minor"],
        stock_count=item["stock_count"],
        min_margin=item["min_margin"],
        image_url=item["image_url"],
    )
    line = {
        "id": "li_1",
        "item": {"id": item["id"], "quantity": 1},
        "base_amount": item["price_minor"],
        "promotion_discount": 0,
        "coupon_discount": 0,
        "discount": 0,
        "subtotal": item["price_minor"],
        "tax": 0,
        "total": item["price_minor"],
    }
    return [line], {product.id: product}


def _apply(monkeypatch, shop_id, product_id, codes):
    from src.merchant.domain.checkout.calculations import apply_discount_codes

    lines, products = _cart_line(monkeypatch, shop_id, product_id)
    lines, discounts, _ = apply_discount_codes(lines, products, codes)
    applied = {d["code"]: d["amount"] for d in discounts["applied"] if d.get("code")}
    rejected = {d["code"]: d["reason"] for d in discounts["rejected"]}
    return lines[0]["total"], applied, rejected


def test_the_booth_coupon_takes_500_baht_off_shop_b_headphones(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    total, applied, rejected = _apply(monkeypatch, "shop_b", "b_quietwave_2", ["qw500"])

    assert applied == {"QW500": 500_00}
    assert rejected == {}
    assert total == 8_990_00


def test_an_expired_coupon_is_rejected_by_the_shop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    total, applied, rejected = _apply(
        monkeypatch, "shop_a", "a_aerosound_q5", ["BLACKFRIDAY", "AERO300"]
    )

    assert rejected == {"BLACKFRIDAY": "discount_code_expired"}
    assert applied == {"AERO300": 300_00}
    assert total == 8_690_00


def test_one_coupon_per_order_and_unknown_codes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, applied, rejected = _apply(
        monkeypatch, "shop_a", "a_aerosound_q5", ["AERO300", "SAVE10", "AERO300"]
    )

    assert applied == {"AERO300": 300_00}
    assert rejected == {
        "SAVE10": "discount_code_invalid",
        "AERO300": "discount_code_combination_disallowed",
    }


def test_a_coupon_for_other_products_does_not_apply(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = _use_shop(monkeypatch, "shop_d")
    headphones = next(
        p for p in profile["products"] if "headphones" in p["product_type"]
    )
    appliance = next(p for p in profile["products"] if p["product_type"] == "air fryer")

    _, applied, rejected = _apply(monkeypatch, "shop_d", headphones["id"], ["HOME10"])
    assert applied == {} and rejected == {"HOME10": "discount_code_not_applicable"}

    total, applied, _ = _apply(monkeypatch, "shop_d", appliance["id"], ["HOME10"])
    expected = appliance["price_minor"] // 10 // 100 * 100
    assert applied == {"HOME10": expected}
    assert total == appliance["price_minor"] - expected


def test_a_coupon_below_its_minimum_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = _use_shop(monkeypatch, "shop_c")
    cheap = min(profile["products"], key=lambda p: p["price_minor"])
    assert cheap["price_minor"] < 1_000_00, (
        "Shop C needs an item under ฿1,000 for this test"
    )

    _, applied, rejected = _apply(monkeypatch, "shop_c", cheap["id"], ["CSAVE100"])

    assert applied == {}
    assert rejected == {"CSAVE100": "discount_code_minimum_not_met"}
