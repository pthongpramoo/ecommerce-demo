# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
"""Generate the booth demo shop profiles and placeholder images.

All shops, brands, products, prices, deliveries and warranties are fictional
mock data. Run from the repository root:

    python deploy/shops/generate_shops.py

Writes deploy/shops/shop_{a,b,c,d}.json and deploy/shops/images/*.svg.

The booth script ("wireless noise-cancelling headphones under ฿10,000, by
Friday, local warranty") must match exactly Shop A's AeroSound Q5 and Shop B's
QuietWave 2. Every other over-ear headphone is deliberately ruled out by one
requirement (price, delivery, warranty, features or stock); keep it that way
when editing, and re-run ``tests/merchant/test_shop_profiles.py``.
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Search keywords per product type, so shoppers' own words find the product
# ("smart watch", "earphones", "vacuum cleaner").
KEYWORDS = {
    "over-ear headphones": ["headphone", "headset", "over-ear", "audio"],
    "on-ear headphones": ["headphone", "headset", "on-ear", "audio"],
    "true wireless earbuds": ["earbud", "earphone", "in-ear", "buds", "audio"],
    "portable speaker": ["speaker", "bluetooth speaker", "audio"],
    "smartwatch": ["smart watch", "watch", "wearable"],
    "fitness band": ["fitness tracker", "activity tracker", "band", "wearable"],
    "power bank": ["portable charger", "battery pack", "powerbank"],
    "wall charger": ["charger", "usb-c charger", "adapter", "gan"],
    "wireless keyboard": ["keyboard"],
    "wireless mouse": ["mouse"],
    "tablet": ["tablet", "ipad-style", "pad"],
    "robot vacuum": ["vacuum", "vacuum cleaner", "robot cleaner"],
    "air purifier": ["purifier", "air cleaner", "pm2.5", "dust"],
    "air fryer": ["fryer", "oil-free fryer", "kitchen"],
    "coffee machine": ["coffee maker", "espresso machine", "coffee", "kitchen"],
}

ICON = {
    "over-ear headphones": "headphones",
    "on-ear headphones": "headphones",
    "true wireless earbuds": "earbuds",
    "portable speaker": "speaker",
    "smartwatch": "watch",
    "fitness band": "band",
    "power bank": "powerbank",
    "wall charger": "charger",
    "wireless keyboard": "keyboard",
    "wireless mouse": "mouse",
    "tablet": "tablet",
    "robot vacuum": "vacuum",
    "air purifier": "purifier",
    "air fryer": "fryer",
    "coffee machine": "coffee",
}

SHOPS = {
    "shop_a": {
        "name": "Shop A",
        "tagline": "Mock demo electronics store (Bangkok) · ships every Thursday",
        "carrier": "Mock Express TH",
        "url": "https://shop-a.demo.example",
        "tint": "#eef6e0",
        "delivery": {"weekday": "thursday", "min_lead_days": 1},
    },
    "shop_b": {
        "name": "Shop B",
        "tagline": "Mock demo authorised distributor (Bangkok) · ships every Friday",
        "carrier": "Mock Courier TH",
        "url": "https://shop-b.demo.example",
        "tint": "#e3eef9",
        "delivery": {"weekday": "friday", "min_lead_days": 1},
    },
    "shop_c": {
        "name": "Shop C",
        "tagline": "Mock demo budget marketplace · lowest prices, slower delivery",
        "carrier": "Mock Post TH",
        "url": "https://shop-c.demo.example",
        "tint": "#fdf1de",
        "delivery": {"lead_days": 8},
    },
    "shop_d": {
        "name": "Shop D",
        "tagline": "Mock demo premium store · next-day delivery, extended warranties",
        "carrier": "Mock Premium Courier TH",
        "url": "https://shop-d.demo.example",
        "tint": "#efe6f7",
        "delivery": {"lead_days": 1},
    },
}


# Each shop's own coupon codes. The shop validates every code (unknown,
# expired, wrong product, below the minimum) and prices the discount; the
# platform only keeps the shopper's saved codes. One coupon per order.
AUDIO = ["over-ear headphones", "on-ear headphones", "true wireless earbuds"]
HOME = ["robot vacuum", "air purifier", "air fryer", "coffee machine"]
COUPONS = {
    "shop_a": [
        {
            "code": "AERO300",
            "name": "฿300 off orders from ฿5,000",
            "amount_off_minor": 30000,
            "min_subtotal_minor": 500000,
            "expires": "2026-12-31",
        },
        {
            "code": "BLACKFRIDAY",
            "name": "15% off everything (Black Friday)",
            "percent_off": 15,
            "expires": "2026-11-30",
        },
    ],
    "shop_b": [
        {
            "code": "QW500",
            "name": "฿500 off headphones and earbuds from ฿8,000",
            "amount_off_minor": 50000,
            "min_subtotal_minor": 800000,
            "product_types": AUDIO,
            "expires": "2026-12-31",
        },
    ],
    "shop_c": [
        {
            "code": "CSAVE100",
            "name": "฿100 off orders from ฿1,000",
            "amount_off_minor": 10000,
            "min_subtotal_minor": 100000,
            "expires": "2026-12-31",
        },
    ],
    "shop_d": [
        {
            "code": "HOME10",
            "name": "10% off home appliances",
            "percent_off": 10,
            "product_types": HOME,
            "expires": "2026-12-31",
        },
    ],
}


def local(months: int, provider: str) -> dict:
    years = {12: "1-year", 24: "2-year", 36: "3-year", 6: "6-month"}.get(
        months, f"{months}-month"
    )
    return {
        "local": True,
        "months": months,
        "provider": provider,
        "terms": f"{years} local warranty, service in Thailand",
    }


def overseas(months: int = 12) -> dict:
    return {
        "local": False,
        "months": months,
        "provider": "Overseas seller",
        "terms": f"{months}-month international warranty, no Thai service centre",
    }


# (id, brand, name, product_type, price_thb, features, warranty, overrides)
# overrides may set "delivery", "stock_count" or "description".
P = tuple

SHOP_A = [
    # --- the booth script: these four are unchanged from the original demo ---
    P(
        (
            "a_aerosound_q5",
            "AeroSound",
            "AeroSound Q5 Wireless Noise-Cancelling Headphones",
            "over-ear headphones",
            8990,
            [
                "wireless",
                "bluetooth 5.3",
                "active noise cancelling",
                "30-hour battery",
                "foldable",
                "commuting",
            ],
            {
                **local(12, "AeroSound Thailand"),
                "terms": "1-year local warranty, service centres in Thailand",
            },
            {
                "description": "Over-ear wireless headphones with active noise cancelling, made for commuting "
                "and travel. Foldable with a carry case.",
                "sku": "A-AS-Q5-BLK",
            },
        )
    ),
    P(
        (
            "a_aerosound_q7_pro",
            "AeroSound",
            "AeroSound Q7 Pro Wireless Noise-Cancelling Headphones",
            "over-ear headphones",
            12990,
            [
                "wireless",
                "bluetooth 5.4",
                "adaptive noise cancelling",
                "40-hour battery",
                "spatial audio",
            ],
            {**local(24, "AeroSound Thailand"), "terms": "2-year local warranty"},
            {
                "description": "Flagship over-ear headphones with adaptive noise cancelling and spatial audio."
            },
        )
    ),
    P(
        (
            "a_aerosound_studio_wired",
            "AeroSound",
            "AeroSound Studio Wired Headphones",
            "over-ear headphones",
            3490,
            ["wired", "3.5mm jack", "studio monitoring", "detachable cable"],
            local(12, "AeroSound Thailand"),
            {
                "description": "Wired studio headphones for home recording and monitoring."
            },
        )
    ),
    P(
        (
            "a_aerobuds_anc",
            "AeroSound",
            "AeroBuds ANC Wireless Earbuds",
            "true wireless earbuds",
            4290,
            [
                "wireless",
                "bluetooth 5.3",
                "active noise cancelling",
                "ipx4 water resistant",
                "8-hour battery",
            ],
            local(12, "AeroSound Thailand"),
            {
                "description": "Compact noise-cancelling earbuds with a wireless charging case."
            },
        )
    ),
    # --- wider catalog ---
    P(
        (
            "a_aerobox_go",
            "AeroSound",
            "AeroBox Go Portable Bluetooth Speaker",
            "portable speaker",
            2490,
            [
                "wireless",
                "bluetooth 5.3",
                "ip67 waterproof",
                "12-hour battery",
                "outdoor",
            ],
            local(12, "AeroSound Thailand"),
            {},
        )
    ),
    P(
        (
            "a_aerobox_party",
            "AeroSound",
            "AeroBox Party Speaker with Lights",
            "portable speaker",
            7990,
            [
                "wireless",
                "bluetooth 5.3",
                "party lights",
                "karaoke mic input",
                "20-hour battery",
            ],
            local(12, "AeroSound Thailand"),
            {},
        )
    ),
    P(
        (
            "a_pulse_fit_5",
            "Pulse",
            "Pulse Fit 5 Smartwatch",
            "smartwatch",
            6990,
            [
                "gps",
                "heart rate",
                "spo2",
                "5atm water resistant",
                "7-day battery",
                "running",
                "sleep tracking",
            ],
            local(12, "Pulse Wearables Thailand"),
            {},
        )
    ),
    P(
        (
            "a_pulse_fit_5_pro",
            "Pulse",
            "Pulse Fit 5 Pro Smartwatch with LTE",
            "smartwatch",
            11990,
            [
                "gps",
                "lte",
                "heart rate",
                "ecg",
                "titanium case",
                "5atm water resistant",
                "running",
            ],
            local(24, "Pulse Wearables Thailand"),
            {},
        )
    ),
    P(
        (
            "a_pulse_band_3",
            "Pulse",
            "Pulse Band 3 Fitness Tracker",
            "fitness band",
            1590,
            [
                "heart rate",
                "sleep tracking",
                "5atm water resistant",
                "14-day battery",
                "step counter",
            ],
            local(12, "Pulse Wearables Thailand"),
            {},
        )
    ),
    P(
        (
            "a_voltcell_20k",
            "VoltCell",
            "VoltCell 20,000 mAh Power Bank 65W",
            "power bank",
            1690,
            [
                "20000mah",
                "65w usb-c pd",
                "fast charging",
                "laptop charging",
                "airline safe",
            ],
            local(12, "VoltCell Thailand"),
            {},
        )
    ),
    P(
        (
            "a_voltcell_mag10",
            "VoltCell",
            "VoltCell Mag 10,000 mAh Magnetic Power Bank",
            "power bank",
            1290,
            ["10000mah", "magnetic", "wireless charging", "20w usb-c pd", "slim"],
            local(12, "VoltCell Thailand"),
            {},
        )
    ),
    P(
        (
            "a_voltcell_gan65",
            "VoltCell",
            "VoltCell GaN 65W 3-Port USB-C Charger",
            "wall charger",
            1190,
            ["65w", "gan", "usb-c pd", "3 ports", "foldable plug", "laptop charging"],
            local(12, "VoltCell Thailand"),
            {},
        )
    ),
    P(
        (
            "a_typeease_k3",
            "TypeEase",
            "TypeEase K3 Wireless Keyboard (Thai/English)",
            "wireless keyboard",
            1490,
            [
                "wireless",
                "bluetooth",
                "thai english keycaps",
                "multi-device",
                "quiet keys",
            ],
            local(12, "TypeEase Thailand"),
            {},
        )
    ),
    P(
        (
            "a_typeease_m2",
            "TypeEase",
            "TypeEase M2 Silent Wireless Mouse",
            "wireless mouse",
            590,
            ["wireless", "bluetooth", "silent clicks", "ergonomic", "18-month battery"],
            local(12, "TypeEase Thailand"),
            {},
        )
    ),
    P(
        (
            "a_novatab_11",
            "NovaTab",
            "NovaTab 11 Tablet 128GB Wi-Fi",
            "tablet",
            9990,
            [
                "11-inch display",
                "128gb",
                "wi-fi",
                "stylus support",
                "8000mah battery",
                "for students",
            ],
            local(12, "NovaTab Thailand"),
            {},
        )
    ),
    P(
        (
            "a_homemate_r5",
            "HomeMate",
            "HomeMate R5 Robot Vacuum and Mop",
            "robot vacuum",
            8990,
            [
                "lidar navigation",
                "mopping",
                "app control",
                "4000pa suction",
                "pet hair",
            ],
            local(12, "HomeMate Thailand"),
            {},
        )
    ),
    P(
        (
            "a_homemate_af5",
            "HomeMate",
            "HomeMate 5.5L Digital Air Fryer",
            "air fryer",
            2290,
            ["5.5 litre", "digital touch panel", "8 presets", "dishwasher-safe basket"],
            local(12, "HomeMate Thailand"),
            {},
        )
    ),
    P(
        (
            "a_homemate_p300",
            "HomeMate",
            "HomeMate P300 Air Purifier (40 m²)",
            "air purifier",
            4590,
            [
                "true hepa h13",
                "pm2.5 sensor",
                "40 m2 room",
                "app control",
                "quiet night mode",
            ],
            local(12, "HomeMate Thailand"),
            {},
        )
    ),
]

SHOP_B = [
    P(
        (
            "b_quietwave_2",
            "QuietWave",
            "QuietWave 2 Wireless Noise-Cancelling Headphones",
            "over-ear headphones",
            9490,
            [
                "wireless",
                "bluetooth 5.4",
                "hybrid active noise cancelling",
                "commute mode",
                "35-hour battery",
            ],
            {
                **local(24, "QuietWave Thailand (authorised distributor)"),
                "terms": "2-year local warranty",
            },
            {
                "description": "Over-ear wireless headphones with hybrid active noise cancelling and a "
                "commute mode for trains and buses.",
                "sku": "B-QW2-MNT",
            },
        )
    ),
    P(
        (
            "b_quietwave_max_import",
            "QuietWave",
            "QuietWave Max Wireless Noise-Cancelling Headphones (Import)",
            "over-ear headphones",
            9200,
            ["wireless", "bluetooth 5.4", "active noise cancelling", "40-hour battery"],
            overseas(12),
            {
                "description": "Parallel-import QuietWave Max. Not covered by the Thai distributor."
            },
        )
    ),
    P(
        (
            "b_quietwave_lite",
            "QuietWave",
            "QuietWave Lite Wireless Noise-Cancelling Headphones",
            "on-ear headphones",
            5990,
            [
                "wireless",
                "bluetooth 5.3",
                "active noise cancelling",
                "25-hour battery",
                "lightweight",
            ],
            local(24, "QuietWave Thailand (authorised distributor)"),
            {
                "delivery": {"lead_days": 9},
                "description": "Lightweight on-ear headphones. Back-ordered.",
            },
        )
    ),
    P(
        (
            "b_quietwave_buds_2",
            "QuietWave",
            "QuietWave Buds 2 Noise-Cancelling Earbuds",
            "true wireless earbuds",
            5490,
            [
                "wireless",
                "bluetooth 5.4",
                "active noise cancelling",
                "ipx5 water resistant",
                "multipoint",
            ],
            local(24, "QuietWave Thailand (authorised distributor)"),
            {},
        )
    ),
    P(
        (
            "b_quietwave_sport",
            "QuietWave",
            "QuietWave Sport Open-Ear Earbuds",
            "true wireless earbuds",
            3290,
            ["wireless", "open-ear", "ipx7 waterproof", "running", "ear hooks"],
            local(24, "QuietWave Thailand (authorised distributor)"),
            {},
        )
    ),
    P(
        (
            "b_soundcube_mini",
            "SoundCube",
            "SoundCube Mini Bluetooth Speaker",
            "portable speaker",
            1890,
            ["wireless", "bluetooth 5.3", "ip67 waterproof", "10-hour battery"],
            local(24, "SoundCube Thailand"),
            {},
        )
    ),
    P(
        (
            "b_orbit_watch_s",
            "Orbit",
            "Orbit Watch S Smartwatch",
            "smartwatch",
            8490,
            [
                "gps",
                "heart rate",
                "spo2",
                "amoled display",
                "5atm water resistant",
                "10-day battery",
                "running",
                "sleep tracking",
            ],
            local(24, "Orbit Thailand (authorised distributor)"),
            {},
        )
    ),
    P(
        (
            "b_orbit_watch_kids",
            "Orbit",
            "Orbit Kids Watch with GPS",
            "smartwatch",
            3990,
            ["gps", "4g calling", "sos button", "parent app", "ip68"],
            local(24, "Orbit Thailand (authorised distributor)"),
            {},
        )
    ),
    P(
        (
            "b_orbit_band_pro",
            "Orbit",
            "Orbit Band Pro Fitness Tracker",
            "fitness band",
            2290,
            [
                "gps",
                "heart rate",
                "spo2",
                "5atm water resistant",
                "12-day battery",
                "sleep tracking",
            ],
            local(24, "Orbit Thailand (authorised distributor)"),
            {},
        )
    ),
    P(
        (
            "b_chargelab_25k",
            "ChargeLab",
            "ChargeLab 25,000 mAh Power Bank 100W",
            "power bank",
            2590,
            [
                "25000mah",
                "100w usb-c pd",
                "fast charging",
                "laptop charging",
                "display",
            ],
            local(24, "ChargeLab Thailand"),
            {},
        )
    ),
    P(
        (
            "b_chargelab_gan100",
            "ChargeLab",
            "ChargeLab GaN 100W 4-Port Charger",
            "wall charger",
            1990,
            ["100w", "gan", "usb-c pd", "4 ports", "laptop charging"],
            local(24, "ChargeLab Thailand"),
            {},
        )
    ),
    P(
        (
            "b_keyflow_mx",
            "KeyFlow",
            "KeyFlow MX Mechanical Wireless Keyboard",
            "wireless keyboard",
            3490,
            [
                "wireless",
                "bluetooth",
                "mechanical",
                "backlit",
                "thai english keycaps",
                "multi-device",
            ],
            local(24, "KeyFlow Thailand"),
            {},
        )
    ),
    P(
        (
            "b_keyflow_ergo_mouse",
            "KeyFlow",
            "KeyFlow Ergo Vertical Wireless Mouse",
            "wireless mouse",
            1290,
            ["wireless", "bluetooth", "ergonomic", "vertical", "rechargeable"],
            local(24, "KeyFlow Thailand"),
            {},
        )
    ),
    P(
        (
            "b_cleanair_pro",
            "CleanAir",
            "CleanAir Pro 60 Air Purifier (60 m²)",
            "air purifier",
            7990,
            [
                "true hepa h13",
                "activated carbon",
                "pm2.5 sensor",
                "60 m2 room",
                "app control",
            ],
            local(24, "CleanAir Thailand (authorised distributor)"),
            {},
        )
    ),
    P(
        (
            "b_cleanbot_s8",
            "CleanBot",
            "CleanBot S8 Robot Vacuum with Self-Empty Dock",
            "robot vacuum",
            14990,
            [
                "lidar navigation",
                "self-emptying",
                "mopping",
                "5000pa suction",
                "app control",
                "pet hair",
            ],
            local(24, "CleanBot Thailand (authorised distributor)"),
            {},
        )
    ),
    P(
        (
            "b_brewlab_one",
            "BrewLab",
            "BrewLab One Espresso Machine",
            "coffee machine",
            6490,
            ["15 bar pump", "milk frother", "espresso", "cappuccino", "1.2 litre tank"],
            local(24, "BrewLab Thailand"),
            {},
        )
    ),
]

SHOP_C = [
    # Over-ear headphones: cheap, but none arrives by Friday or has a local warranty.
    P(
        (
            "c_bassline_anc",
            "Bassline",
            "Bassline ANC Wireless Noise-Cancelling Headphones",
            "over-ear headphones",
            3990,
            ["wireless", "bluetooth 5.2", "active noise cancelling", "40-hour battery"],
            local(6, "Bassline Thailand"),
            {},
        )
    ),
    P(
        (
            "c_bassline_anc_import",
            "Bassline",
            "Bassline ANC Max Headphones (Import)",
            "over-ear headphones",
            2990,
            ["wireless", "bluetooth 5.0", "active noise cancelling", "30-hour battery"],
            overseas(6),
            {"delivery": {"lead_days": 3}},
        )
    ),
    P(
        (
            "c_bassline_buds",
            "Bassline",
            "Bassline Buds Wireless Earbuds",
            "true wireless earbuds",
            690,
            ["wireless", "bluetooth 5.3", "ipx4 water resistant", "6-hour battery"],
            local(6, "Bassline Thailand"),
            {},
        )
    ),
    P(
        (
            "c_bassline_buds_anc",
            "Bassline",
            "Bassline Buds ANC Noise-Cancelling Earbuds",
            "true wireless earbuds",
            1290,
            [
                "wireless",
                "bluetooth 5.3",
                "active noise cancelling",
                "ipx4 water resistant",
            ],
            local(6, "Bassline Thailand"),
            {"delivery": {"lead_days": 3}},
        )
    ),
    P(
        (
            "c_boombox_xl",
            "Bassline",
            "Bassline Boombox XL Speaker",
            "portable speaker",
            1490,
            ["wireless", "bluetooth 5.0", "ipx5", "16-hour battery", "party lights"],
            local(6, "Bassline Thailand"),
            {},
        )
    ),
    P(
        (
            "c_tickr_s2",
            "Tickr",
            "Tickr S2 Smartwatch",
            "smartwatch",
            1990,
            ["heart rate", "spo2", "ip68", "10-day battery", "sleep tracking"],
            local(6, "Tickr Thailand"),
            {"delivery": {"lead_days": 3}},
        )
    ),
    P(
        (
            "c_tickr_gps_import",
            "Tickr",
            "Tickr GPS Run Smartwatch (Import)",
            "smartwatch",
            2790,
            ["gps", "heart rate", "5atm water resistant", "running", "14-day battery"],
            overseas(12),
            {},
        )
    ),
    P(
        (
            "c_tickr_band",
            "Tickr",
            "Tickr Band 2 Fitness Tracker",
            "fitness band",
            590,
            ["heart rate", "sleep tracking", "ip68", "20-day battery", "step counter"],
            local(6, "Tickr Thailand"),
            {"delivery": {"lead_days": 3}},
        )
    ),
    P(
        (
            "c_juicepak_20k",
            "JuicePak",
            "JuicePak 20,000 mAh Power Bank 22.5W",
            "power bank",
            590,
            ["20000mah", "22.5w fast charging", "usb-c", "2 usb-a ports"],
            local(6, "JuicePak Thailand"),
            {"delivery": {"lead_days": 3}},
        )
    ),
    P(
        (
            "c_juicepak_30k",
            "JuicePak",
            "JuicePak 30,000 mAh Power Bank 65W",
            "power bank",
            990,
            ["30000mah", "65w usb-c pd", "laptop charging", "fast charging"],
            local(6, "JuicePak Thailand"),
            {},
        )
    ),
    P(
        (
            "c_juicepak_gan45",
            "JuicePak",
            "JuicePak GaN 45W USB-C Charger",
            "wall charger",
            490,
            ["45w", "gan", "usb-c pd", "2 ports"],
            local(6, "JuicePak Thailand"),
            {"delivery": {"lead_days": 3}},
        )
    ),
    P(
        (
            "c_clicky_combo",
            "Clicky",
            "Clicky Wireless Keyboard and Mouse Combo",
            "wireless keyboard",
            690,
            ["wireless", "2.4ghz receiver", "thai english keycaps", "mouse included"],
            local(6, "Clicky Thailand"),
            {},
        )
    ),
    P(
        (
            "c_clicky_mouse",
            "Clicky",
            "Clicky Wireless Mouse",
            "wireless mouse",
            259,
            ["wireless", "2.4ghz receiver", "silent clicks"],
            local(6, "Clicky Thailand"),
            {"delivery": {"lead_days": 3}},
        )
    ),
    P(
        (
            "c_padlite_10",
            "PadLite",
            "PadLite 10 Tablet 64GB Wi-Fi",
            "tablet",
            4290,
            ["10-inch display", "64gb", "wi-fi", "for students", "6000mah battery"],
            local(6, "PadLite Thailand"),
            {},
        )
    ),
    P(
        (
            "c_sweepy_v2",
            "Sweepy",
            "Sweepy V2 Robot Vacuum",
            "robot vacuum",
            3990,
            ["gyro navigation", "2000pa suction", "app control"],
            local(6, "Sweepy Thailand"),
            {},
        )
    ),
    P(
        (
            "c_crispy_4l",
            "Crispy",
            "Crispy 4L Air Fryer",
            "air fryer",
            990,
            ["4 litre", "manual dial", "non-stick basket"],
            local(6, "Crispy Thailand"),
            {"delivery": {"lead_days": 3}},
        )
    ),
    P(
        (
            "c_freshbreeze_mini",
            "FreshBreeze",
            "FreshBreeze Mini Air Purifier (20 m²)",
            "air purifier",
            1890,
            ["hepa filter", "20 m2 room", "pm2.5", "quiet night mode"],
            local(6, "FreshBreeze Thailand"),
            {},
        )
    ),
    P(
        (
            "c_brewy_drip",
            "Brewy",
            "Brewy Drip Coffee Maker 1.2L",
            "coffee machine",
            890,
            ["drip coffee", "1.2 litre", "keep warm plate"],
            local(6, "Brewy Thailand"),
            {"stock_count": 0},
        )
    ),
]

SHOP_D = [
    # Over-ear headphones: next-day and long warranty, but over a ฿10,000 budget.
    P(
        (
            "d_lumen_h1",
            "Lumen",
            "Lumen H1 Wireless Noise-Cancelling Headphones",
            "over-ear headphones",
            13900,
            [
                "wireless",
                "bluetooth 5.4",
                "adaptive noise cancelling",
                "lossless audio",
                "50-hour battery",
            ],
            local(36, "Lumen Thailand (official store)"),
            {},
        )
    ),
    P(
        (
            "d_lumen_h1_studio",
            "Lumen",
            "Lumen H1 Studio Edition Headphones",
            "over-ear headphones",
            10900,
            [
                "wireless",
                "bluetooth 5.4",
                "active noise cancelling",
                "leather headband",
                "45-hour battery",
            ],
            local(36, "Lumen Thailand (official store)"),
            {},
        )
    ),
    P(
        (
            "d_lumen_buds_pro",
            "Lumen",
            "Lumen Buds Pro Noise-Cancelling Earbuds",
            "true wireless earbuds",
            8900,
            [
                "wireless",
                "bluetooth 5.4",
                "adaptive noise cancelling",
                "ipx5",
                "lossless audio",
                "multipoint",
            ],
            local(36, "Lumen Thailand (official store)"),
            {},
        )
    ),
    P(
        (
            "d_lumen_home_speaker",
            "Lumen",
            "Lumen Home 300 Wi-Fi Speaker",
            "portable speaker",
            12900,
            [
                "wi-fi",
                "bluetooth 5.3",
                "multiroom",
                "voice assistant",
                "battery powered",
            ],
            local(36, "Lumen Thailand (official store)"),
            {},
        )
    ),
    P(
        (
            "d_apex_watch_ultra",
            "Apex",
            "Apex Watch Ultra Smartwatch",
            "smartwatch",
            18900,
            [
                "gps",
                "dual-band gps",
                "lte",
                "ecg",
                "10atm water resistant",
                "titanium case",
                "diving",
                "running",
            ],
            local(36, "Apex Thailand (official store)"),
            {},
        )
    ),
    P(
        (
            "d_apex_watch_2",
            "Apex",
            "Apex Watch 2 Smartwatch",
            "smartwatch",
            9900,
            [
                "gps",
                "heart rate",
                "ecg",
                "spo2",
                "5atm water resistant",
                "running",
                "sleep tracking",
            ],
            local(36, "Apex Thailand (official store)"),
            {},
        )
    ),
    P(
        (
            "d_apex_ring",
            "Apex",
            "Apex Smart Ring",
            "fitness band",
            7900,
            ["heart rate", "sleep tracking", "spo2", "titanium", "7-day battery"],
            local(24, "Apex Thailand (official store)"),
            {},
        )
    ),
    P(
        (
            "d_forge_27k",
            "Forge",
            "Forge 27,650 mAh Power Bank 140W",
            "power bank",
            4290,
            [
                "27650mah",
                "140w usb-c pd",
                "laptop charging",
                "smart display",
                "airline safe",
            ],
            local(24, "Forge Thailand"),
            {},
        )
    ),
    P(
        (
            "d_forge_gan140",
            "Forge",
            "Forge GaN 140W Desktop Charger",
            "wall charger",
            3290,
            ["140w", "gan", "usb-c pd", "4 ports", "laptop charging"],
            local(24, "Forge Thailand"),
            {},
        )
    ),
    P(
        (
            "d_atelier_keys",
            "Atelier",
            "Atelier Low-Profile Wireless Keyboard",
            "wireless keyboard",
            4590,
            [
                "wireless",
                "bluetooth",
                "low-profile",
                "backlit",
                "aluminium",
                "thai english keycaps",
            ],
            local(24, "Atelier Thailand"),
            {},
        )
    ),
    P(
        (
            "d_atelier_mouse",
            "Atelier",
            "Atelier Precision Wireless Mouse",
            "wireless mouse",
            3290,
            ["wireless", "bluetooth", "8000 dpi", "ergonomic", "usb-c charging"],
            local(24, "Atelier Thailand"),
            {},
        )
    ),
    P(
        (
            "d_novatab_pro_13",
            "NovaTab",
            "NovaTab Pro 13 Tablet 256GB 5G",
            "tablet",
            29900,
            [
                "13-inch oled display",
                "256gb",
                "5g",
                "stylus included",
                "keyboard cover support",
            ],
            local(24, "NovaTab Thailand"),
            {},
        )
    ),
    P(
        (
            "d_cleanbot_x1",
            "CleanBot",
            "CleanBot X1 Omni Robot Vacuum",
            "robot vacuum",
            32900,
            [
                "lidar navigation",
                "self-emptying",
                "self-washing mop",
                "8000pa suction",
                "pet hair",
                "app control",
            ],
            local(36, "CleanBot Thailand (official store)"),
            {},
        )
    ),
    P(
        (
            "d_purepro_100",
            "PurePro",
            "PurePro 100 Air Purifier (100 m²)",
            "air purifier",
            15900,
            [
                "true hepa h14",
                "activated carbon",
                "pm2.5 sensor",
                "100 m2 room",
                "app control",
                "formaldehyde filter",
            ],
            local(36, "PurePro Thailand"),
            {},
        )
    ),
    P(
        (
            "d_chef_dual_af",
            "ChefLine",
            "ChefLine Dual-Basket 9L Air Fryer",
            "air fryer",
            5490,
            [
                "9 litre",
                "dual basket",
                "digital touch panel",
                "dishwasher-safe basket",
                "sync finish",
            ],
            local(24, "ChefLine Thailand"),
            {},
        )
    ),
    P(
        (
            "d_barista_x",
            "BrewLab",
            "BrewLab Barista X Automatic Espresso Machine",
            "coffee machine",
            24900,
            [
                "bean to cup",
                "built-in grinder",
                "automatic milk frother",
                "espresso",
                "latte",
                "cappuccino",
            ],
            local(36, "BrewLab Thailand"),
            {"stock_count": 0},
        )
    ),
]

CATALOGS = {"shop_a": SHOP_A, "shop_b": SHOP_B, "shop_c": SHOP_C, "shop_d": SHOP_D}


def build_profile(shop_id: str) -> dict:
    meta = SHOPS[shop_id]
    products = []
    for pid, brand, name, ptype, price, features, warranty, extra in CATALOGS[shop_id]:
        extra = dict(extra)
        products.append(
            {
                "id": pid,
                "sku": extra.pop("sku", pid.upper().replace("_", "-")),
                "name": name,
                "brand": brand,
                "product_type": ptype,
                "keywords": KEYWORDS[ptype],
                "price_minor": price * 100,
                "description": extra.pop("description", f"{name}. Mock demo product."),
                "features": features,
                "warranty": warranty,
                "delivery": extra.pop("delivery", meta["delivery"]),
                "stock_count": extra.pop("stock_count", 20),
                "min_margin": 0.12,
                "image_url": f"/shop-images/{pid}.svg",
            }
        )
        assert not extra, f"unknown override for {pid}: {extra}"
    return {
        "shop_id": shop_id,
        "name": meta["name"],
        "tagline": meta["tagline"],
        "currency": "thb",
        "tax_rate": 0.0,
        "promotions_enabled": False,
        "coupons": COUPONS[shop_id],
        "shop_url": meta["url"],
        "shipping": {
            "id": "shipping_standard",
            "title": "Standard Delivery",
            "carrier": meta["carrier"],
            "fee_minor": 0,
        },
        "products": products,
    }


INK, ACCENT = "#1f2a37", "#76b900"

SHAPES = {
    "headphones": (
        f'<path d="M70 150 C70 70 230 70 230 150" fill="none" stroke="{INK}" stroke-width="16" stroke-linecap="round"/>'
        f'<rect x="48" y="140" width="52" height="86" rx="22" fill="{INK}"/>'
        f'<rect x="200" y="140" width="52" height="86" rx="22" fill="{INK}"/>'
        f'<rect x="62" y="152" width="24" height="62" rx="10" fill="{ACCENT}"/>'
        f'<rect x="214" y="152" width="24" height="62" rx="10" fill="{ACCENT}"/>'
    ),
    "earbuds": (
        f'<rect x="70" y="150" width="160" height="80" rx="40" fill="{INK}"/>'
        f'<circle cx="115" cy="115" r="30" fill="{INK}"/><circle cx="185" cy="115" r="30" fill="{INK}"/>'
        f'<circle cx="115" cy="115" r="12" fill="{ACCENT}"/><circle cx="185" cy="115" r="12" fill="{ACCENT}"/>'
    ),
    "speaker": (
        f'<rect x="70" y="70" width="160" height="170" rx="30" fill="{INK}"/>'
        f'<circle cx="150" cy="175" r="45" fill="{ACCENT}"/><circle cx="150" cy="175" r="18" fill="{INK}"/>'
        f'<circle cx="150" cy="105" r="14" fill="{ACCENT}"/>'
    ),
    "watch": (
        f'<rect x="120" y="40" width="60" height="220" rx="16" fill="{INK}"/>'
        f'<rect x="95" y="95" width="110" height="110" rx="28" fill="{INK}"/>'
        f'<rect x="108" y="108" width="84" height="84" rx="20" fill="{ACCENT}"/>'
    ),
    "band": (
        f'<rect x="130" y="40" width="40" height="220" rx="16" fill="{INK}"/>'
        f'<rect x="118" y="105" width="64" height="90" rx="18" fill="{INK}"/>'
        f'<rect x="128" y="118" width="44" height="64" rx="10" fill="{ACCENT}"/>'
    ),
    "powerbank": (
        f'<rect x="90" y="60" width="120" height="180" rx="20" fill="{INK}"/>'
        f'<path d="M160 90 L125 160 H150 L140 210 L180 135 H155 Z" fill="{ACCENT}"/>'
    ),
    "charger": (
        f'<rect x="95" y="100" width="110" height="130" rx="20" fill="{INK}"/>'
        f'<rect x="120" y="60" width="14" height="45" rx="4" fill="{INK}"/><rect x="166" y="60" width="14" height="45" rx="4" fill="{INK}"/>'
        f'<rect x="125" y="150" width="50" height="14" rx="7" fill="{ACCENT}"/><rect x="125" y="180" width="50" height="14" rx="7" fill="{ACCENT}"/>'
    ),
    "keyboard": (
        f'<rect x="40" y="110" width="220" height="100" rx="14" fill="{INK}"/>'
        + "".join(
            f'<rect x="{55 + c * 25}" y="{125 + r * 22}" width="18" height="14" rx="3" fill="{ACCENT}"/>'
            for r in range(3)
            for c in range(8)
        )
    ),
    "mouse": (
        f'<rect x="105" y="70" width="90" height="160" rx="45" fill="{INK}"/>'
        f'<rect x="145" y="90" width="10" height="40" rx="5" fill="{ACCENT}"/>'
    ),
    "tablet": (
        f'<rect x="70" y="50" width="160" height="210" rx="18" fill="{INK}"/>'
        f'<rect x="84" y="66" width="132" height="170" rx="8" fill="{ACCENT}"/>'
    ),
    "vacuum": (
        f'<circle cx="150" cy="150" r="95" fill="{INK}"/><circle cx="150" cy="150" r="40" fill="{ACCENT}"/>'
        f'<circle cx="150" cy="80" r="10" fill="{ACCENT}"/>'
    ),
    "purifier": (
        f'<rect x="95" y="40" width="110" height="220" rx="26" fill="{INK}"/>'
        + "".join(
            f'<rect x="115" y="{90 + i * 22}" width="70" height="8" rx="4" fill="{ACCENT}"/>'
            for i in range(6)
        )
    ),
    "fryer": (
        f'<rect x="80" y="70" width="140" height="170" rx="40" fill="{INK}"/>'
        f'<rect x="100" y="150" width="100" height="70" rx="14" fill="{ACCENT}"/>'
        f'<rect x="135" y="175" width="30" height="10" rx="5" fill="{INK}"/>'
    ),
    "coffee": (
        f'<rect x="80" y="50" width="140" height="200" rx="18" fill="{INK}"/>'
        f'<rect x="100" y="70" width="100" height="40" rx="8" fill="{ACCENT}"/>'
        f'<rect x="125" y="175" width="50" height="50" rx="8" fill="{ACCENT}"/>'
    ),
}


def svg(product: dict, tint: str) -> str:
    shape = SHAPES[ICON[product["product_type"]]]
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 300">'
        f'<rect width="300" height="300" rx="24" fill="{tint}"/>{shape}'
        f'<text x="150" y="285" font-family="Helvetica,Arial" font-size="18" text-anchor="middle" '
        f'fill="#555">{product["brand"]} · mock</text></svg>\n'
    )


def main() -> None:
    images = HERE / "images"
    images.mkdir(exist_ok=True)
    for shop_id in SHOPS:
        profile = build_profile(shop_id)
        (HERE / f"{shop_id}.json").write_text(
            json.dumps(profile, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        for product in profile["products"]:
            (images / f"{product['id']}.svg").write_text(
                svg(product, SHOPS[shop_id]["tint"]), encoding="utf-8"
            )
        print(f"{shop_id}: {len(profile['products'])} products")


if __name__ == "__main__":
    main()
