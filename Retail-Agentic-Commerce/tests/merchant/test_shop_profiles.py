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
