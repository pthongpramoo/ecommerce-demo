# Multi-Shop Agentic Commerce Demo (booth)

One platform shopping assistant coordinates a purchase across four independent,
agent-ready shops. The shopper asks in natural language; the assistant searches
both shops, compares their offers, prepares the chosen shop's cart, and checks
out **only after the shopper approves**.

All shops, products, prices, delivery dates, warranties, buyers and payments
are **mock demo data**. No real payment is taken.

## What runs

| Component | From | Role |
|---|---|---|
| Shopping assistant (orchestrator + UI) | this repo | Conversation, decisions, explanation. New `multi-shop-commerce` skill with four tools. |
| Commerce connector | `commerce_connector/` (new) | Fans search out to the shops, normalizes and checks offers, runs the cart and checkout over ACP, **enforces the approval gate**, streams activity to the UI. |
| Shop A–D | `../Retail-Agentic-Commerce` merchant API | Four independent instances of one image, each with its own catalog profile (`deploy/shops/shop_*.json`), database and ACP checkout. No LLM needed. |
| Shop A–D PSP | `../Retail-Agentic-Commerce` payment service | Mock delegated-payment vault tokens. |

```
Shopper ─► Assistant (Deep Agents + Nemotron) ─► Connector ─┬─► Shop A  (GET /catalog/search, ACP /checkout_sessions…)
                                                            ├─► Shop B  (same contract)
                                                            ├─► Shop C
                                                            └─► Shop D
UI ◄── SSE activity (/api/commerce/events) ◄── Connector
```

The approval gate lives in the connector, not the prompt: a checkout can only
complete in a **later turn** than the one that prepared the cart, and only while
that cart is still awaiting approval. "No" cancels the ACP session at the shop.

## Run it

Prerequisites: Docker Desktop running, an `NVIDIA_API_KEY` from build.nvidia.com,
and this repository cloned, which holds both projects side by side:

```
ecommerce-demo/
├── Retail-Agentic-Commerce/      (the partner shops)
└── retail-shopping-assistant/    (the assistant, connector and UI)
```

```bash
cd retail-shopping-assistant
cp .env.example .env            # set NVIDIA_API_KEY
echo 'export DEMO_TODAY=2026-12-07' >> .env   # pin the demo calendar (see below)
source .env
python scripts/model_config.py deploy --build --multishop
```

Open http://localhost:3000. The partner-shop panel is on the right.

Equivalent raw command:
`docker compose -f docker-compose.yaml -f docker-compose.multishop.yaml up -d --build`

### Pin the calendar with `DEMO_TODAY`

Shop A delivers on Thursdays and Shop B on Fridays. On a Thursday or Friday
"by Friday" no longer fits Shop A. Set `DEMO_TODAY` to a Monday–Wednesday
(ISO date) so both offers qualify. The assistant, shops and connector all read
the same value. Leave it unset to use the real date (Bangkok time).

## The shops

68 fictional products across audio, wearables, phone and laptop gear, and small
home appliances. Each shop has a character, so free-form requests produce real
trade-offs:

| Shop | Character | Delivery | Warranty |
|---|---|---|---|
| Shop A | Electronics store, mid prices | Every Thursday | 12 months local (24 on flagships) |
| Shop B | Authorised distributor | Every Friday | 24 months local; one parallel import |
| Shop C | Budget marketplace, lowest prices | 3–8 days | 6 months local; some imports with no local warranty |
| Shop D | Premium store, highest prices | Next day | 24–36 months local |

Categories: over-ear and on-ear headphones, earbuds, portable speakers,
smartwatches, fitness bands, power banks, wall chargers, keyboards, mice,
tablets, robot vacuums, air purifiers, air fryers, coffee machines.

Visitor requests that work well:

- "I need a power bank that can charge my laptop, under 3,000 baht."
- "Compare smartwatches for running with GPS, budget 10,000 baht, local warranty."
- "Which shop has the cheapest air fryer that arrives this week?"
- "Robot vacuum for pet hair under 15000, delivered by Wednesday." (nothing
  qualifies, so the assistant asks which requirement to relax)

### Changing the catalogs

Edit `deploy/shops/generate_shops.py` in Retail-Agentic-Commerce and run it to
rewrite the profiles and images. Keep the booth script true:
`tests/merchant/test_shop_profiles.py` checks that it still matches exactly
AeroSound Q5 and QuietWave 2. A shop's database is seeded only once, so after a
catalog change remove the shop volumes (`docker compose … down -v`, or
`docker volume rm retail-shopping-assistant_shop-a-data …`) before `up`.

To add a shop: a profile in `deploy/shops/`, a shop + PSP pair in
`docker-compose.multishop.yaml`, and an entry in
`shared/configs/commerce_connector/shops.yaml`. The panel lists shops from the
connector, so the UI needs no change.

## Coupons

The demo shopper has five coupons saved on the platform
(`saved_coupons` in `shared/configs/commerce_connector/shops.yaml`). Each shop
holds its own codes in its profile (`coupons` in `deploy/shops/shop_*.json`,
generated by `generate_shops.py`) and is the only judge of a code, through the
ACP discount extension (`discounts.codes` on the checkout session):

| Code | Shop | Shop's rule |
|---|---|---|
| AERO300 | Shop A | ฿300 off orders from ฿5,000 |
| BLACKFRIDAY | Shop A | 15% off, **expired 30 Nov 2026** (rejected, to show a refusal) |
| QW500 | Shop B | ฿500 off headphones and earbuds from ฿8,000 |
| CSAVE100 | Shop C | ฿100 off orders from ฿1,000 |
| HOME10 | Shop D | 10% off robot vacuums, air purifiers, air fryers, coffee machines |

- When a cart is prepared, the connector tries the shopper's saved coupons for
  that shop and keeps the one that saves most. The panel shows the coupon
  line and any code the shop refused, with its reason.
- The shopper can give a code ("ใช้โค้ด …"); the shop accepts it (it replaces
  the current coupon) or rejects it and the cart stays as it was. One coupon
  per order.
- A coupon that changes the total restarts the approval: checkout can only run
  in a later turn, after the shopper has seen the new total.
- Comparisons use the shops' list prices; coupons apply at the cart.

## Thai

- The assistant answers in the visitor's language. Thai requests are searched
  in English behind the scenes; shop, brand and product names, order IDs and ฿
  amounts stay as the shops wrote them. "ใช่ ดำเนินการต่อ" / "ยืนยัน" approve
  checkout; "ไม่" / "ยกเลิก" decline.
- The whole booth screen is Thai: "DEMO" brand (no catalogue category tabs),
  chat header, welcome, Thai-only starter prompts (headphones scenario, laptop
  power bank, cheapest air fryer, running smartwatch), progress lines, the
  partner-shop panel, cart and footer. Text lives in `ui/src/config/booth.ts`.
  `VITE_MULTISHOP_DEMO=false` restores the original English storefront.

## Demo script

1. **Shopper:** "Find me wireless noise-cancelling headphones for commuting.
   Keep it under ฿10,000, deliver by Friday, and include a local warranty.
   Compare a couple of shops." (the first suggested prompt is the same request
   in Thai)
   - Expect: Shop A AeroSound Q5 ฿8,990, Thursday, 1-year local warranty;
     Shop B QuietWave 2 ฿9,490, Friday, 2-year local warranty. Eight other
     offers are ruled out (over budget, wired, arrives after Friday, no local
     warranty), including every Shop C and Shop D headphone.
2. **Shopper:** "Choose Shop B and add it to my cart."
   - Expect: Shop B's ACP checkout session. The shopper's saved coupon QW500
     is applied by Shop B: ฿9,490 − ฿500 = **฿8,990**, delivery by Friday,
     2-year local warranty, and "continue to checkout?". Panel: *Awaiting
     shopper approval*, with the coupon line in the cart.
   - Optional: "ใช้โค้ด BLACKFRIDAY ได้ไหม" → Shop B rejects the code and the
     cart keeps QW500; "มีคูปองอะไรบ้าง" lists the saved coupons.
3. **Shopper:** "Yes, continue."
   - Expect: delegated payment token, ACP complete, order ID. Panel: *Order …
     confirmed (demo)*.
   - Alternative: "No" → session cancelled at Shop B, "no order was placed".

Use **เริ่มใหม่** (Reset) in the top bar between visitors.

## Changes by repository

**Retail-Agentic-Commerce** (all inert unless `SHOP_PROFILE_PATH` is set; stock
demo unchanged, 406 tests pass):
- `src/merchant/shop_profile.py` — per-shop catalog, THB, tax rate, promotions
  off, weekday-based delivery estimates, warranty, `DEMO_TODAY`.
- `src/merchant/api/routes/catalog.py` — `GET /catalog/info|search|offers/{id}`.
- `calculations.py`, `service.py`, `database.py`, `main.py` — read the profile.
- `deploy/shops/` — Shop A/B profiles and placeholder images.

**retail-shopping-assistant:**
- `commerce_connector/` + `shared/configs/commerce_connector/shops.yaml`.
- `orchestrator/src/tools/shops.py`, `orchestrator/skills/shopper/multi-shop-commerce/SKILL.md`,
  policy/runtime/progress registration, a partner-shop evidence lane for the
  grounding editor, `DEMO_TODAY` in the prompt date.
- `ui/src/components/CommercePanel.tsx`, `ui/src/commerce.css`, demo starter prompt.
- `docker-compose.multishop.yaml`, `nginx.multishop.conf`, `--multishop` deploy flag.
- Unit tests and `docs/TOOLS.md` / `docs/SKILLS.md` updated for the new skill.

## Troubleshooting

- **Panel stays idle:** it connects after the first message. Check
  `curl localhost:8020/health` and `docker logs commerce-connector`.
- **Shop shows t-shirts / "Product not found":** a shop database was seeded
  without its profile. `docker compose … down -v` removes the shop volumes.
- **Shop A missing from matches:** set `DEMO_TODAY` (see above).
- **Every reply refuses:** the NVIDIA API key; see `docs/DEPLOYMENT.md`.
- **"Bad Gateway" in the UI after restarting the orchestrator:** it got a new
  container IP; `docker restart nginx-proxy`.
- **`up` fails with "has dependent containers" for the orchestrator:** the
  relay collector shares its network; `docker rm -f relay-collector orchestrator`
  and run `up -d` again.
- **On Podman:** `export DOCKER_CONTEXT=podman` and `source .env` before every
  `docker compose` command (`.env` sets `COMPOSE_DISABLE_ENV_FILE=1`).
