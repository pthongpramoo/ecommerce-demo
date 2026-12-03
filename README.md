# Multi-Shop Agentic Commerce Demo

One platform shopping assistant searches, compares and buys from four partner
shops on the shopper's behalf, and checks out **only after the shopper
approves**. The booth screen is in Thai; the assistant answers in Thai or
English, whichever the shopper writes.

All shops, products, prices, delivery dates, payments and orders are **mock
data**. No real money moves.

This repository holds two projects side by side, each based on an NVIDIA AI
Blueprint (Apache-2.0, see each folder's `LICENSE`):

| Folder | Based on | Role in the demo |
|---|---|---|
| `retail-shopping-assistant/` | [retail-shopping-assistant](https://github.com/NVIDIA-AI-Blueprints/retail-shopping-assistant) | The assistant (LangChain Deep Agents + Nemotron), the commerce connector with the approval gate, and the web UI |
| `Retail-Agentic-Commerce/` | [Retail-Agentic-Commerce](https://github.com/NVIDIA-AI-Blueprints/Retail-Agentic-Commerce) | The partner shops: four mock merchants and their mock payment services, speaking the Agentic Commerce Protocol (ACP) |

```
Shopper ─► Web UI ─► Assistant (Nemotron) ─► Commerce connector ─┬─► Shop A  merchant + payment
                ▲                                                ├─► Shop B
                └──────── live activity (SSE) ◄──────────────────┤   Shop C
                                                                 └─► Shop D
```

The models run on NVIDIA's hosted API, so **no GPU is needed**. Everything else
runs in containers on your machine.

---

## 1. What you need

| | |
|---|---|
| **A container engine** | [Docker Desktop](https://www.docker.com/products/docker-desktop/) (macOS, Windows, Linux) or [Podman](https://podman.io/) with `podman compose`/`docker compose`. On macOS or Windows, give the Docker/Podman VM as much memory as you can; the blueprint lists 32 GB of system memory and 50 GB of free disk. |
| **Git** | To clone this repository. |
| **An NVIDIA API key** | Free: sign in at [build.nvidia.com](https://build.nvidia.com) and generate an API key (from your account's API keys page, or **Get API Key** on any model page). It starts with `nvapi-`. |
| **Internet access** | The containers pull images and Python/Node packages on the first build, and call NVIDIA's hosted models while running. |

Check the container engine is running:

```bash
docker version
docker compose version
```

Both should print a version without errors. (On Podman, see
[Using Podman](#using-podman) first.)

## 2. Get the code

```bash
git clone https://github.com/pthongpramoo/ecommerce-demo.git
cd ecommerce-demo/retail-shopping-assistant
```

Keep both folders side by side as they are in this repository: the shops are
built from `../Retail-Agentic-Commerce`.

**Every command from here on runs inside `ecommerce-demo/retail-shopping-assistant`.**

## 3. Add your API key

Copy the template to `.env` (it is gitignored, so your key stays out of git):

```bash
cp .env.example .env
```

Open `.env` in any editor and find this line:

```bash
export NVIDIA_API_KEY="${NVIDIA_API_KEY:-}"
```

Change it to your key:

```bash
export NVIDIA_API_KEY="nvapi-...your key..."
```

Then add the demo date to the end of the file, so the demo calendar is the same
every day (see [Why `DEMO_TODAY`](#why-demo_today)):

```bash
echo 'export DEMO_TODAY=2026-12-07' >> .env
```

Load it into your terminal. **Do this in every new terminal window** before
running `docker compose`:

```bash
source .env
```

## 4. Build and start

```bash
docker compose -f docker-compose.yaml -f docker-compose.multishop.yaml up -d --build
```

The first build downloads and builds a lot and can take a while; later starts
take a minute or two. When it finishes, check that everything is up:

```bash
docker compose -f docker-compose.yaml -f docker-compose.multishop.yaml ps
```

Every container should be `Up` (or `running` / `healthy`). Then check the four
shops answer:

```bash
curl -s localhost:8020/shops
```

It should list `Shop A`, `Shop B`, `Shop C` and `Shop D`.

> Alternative: the blueprint's deploy helper does the same and validates the
> model settings first. It needs Python with PyYAML
> (`python -m pip install --user -r requirements-deploy.txt`), then
> `python scripts/model_config.py deploy --build --multishop`.

## 5. Open the demo

Go to **http://localhost:3000**.

- Middle: the chat with the assistant (ผู้ช่วยช้อปปิ้ง).
- Right: the partner-shop panel, which shows every step live: searching the
  shops, comparing offers, the shop's cart, approval, payment, and every
  protocol call.
- Top right: **เริ่มใหม่** starts a fresh conversation. Use it before each run.

The first reply after a start can be slow while things warm up. Do one full
run before showing it to anyone.

## 6. Run the demo script

Type each line as its own message and wait for the reply.

| # | Type | What you should see |
|---|---|---|
| 1 | Click the first suggested prompt (headphones), or type: *หาหูฟังไร้สายตัดเสียงรบกวนสำหรับเดินทาง งบไม่เกิน ฿10,000 ส่งถึงภายในวันศุกร์ และต้องมีประกันศูนย์ไทย เปรียบเทียบหลายร้าน* | Two offers qualify: **Shop A** AeroSound Q5 ฿8,990, arrives Thu 10 Dec, 12-month local warranty; **Shop B** QuietWave 2 ฿9,490, arrives Fri 11 Dec, 24-month local warranty. The panel lists 8 ruled-out offers with the reason for each. |
| 2 | *เลือกร้าน B แล้วใส่ตะกร้าให้หน่อย* | A cart at Shop B. The shopper's saved coupon **QW500** is applied by the shop: ฿9,490 − ฿500 = **฿8,990**, Friday delivery, 24-month warranty. The assistant says nothing is ordered yet and asks whether to continue. Panel: **รอผู้ซื้อยืนยัน** (awaiting approval) and the coupon line in the cart. |
| 2b (optional) | *ใช้โค้ด BLACKFRIDAY ได้ไหม*, then *มีคูปองอะไรบ้าง* | Shop B rejects the code (the cart keeps QW500 at ฿8,990); then the five saved coupons are listed. |
| 3 | *ใช่ ดำเนินการต่อ* | Payment of ฿8,990 and checkout at Shop B; an order ID; the panel shows **คำสั่งซื้อ order_… ยืนยันแล้ว (เดโม)**. |
| 3 (alt) | *ไม่* | The cart is cancelled at Shop B; no order, no charge. |

The same works in English: *"Find me wireless noise-cancelling headphones for
commuting. Keep it under ฿10,000, deliver by Friday, and include a local
warranty. Compare a couple of shops."*, then *"Choose Shop B and add it to my
cart."*, then *"Yes, continue."*

Visitors can also ask freely. The four shops carry 68 fictional products:
headphones, earbuds, speakers, smartwatches, fitness bands, power banks,
chargers, keyboards, mice, tablets, robot vacuums, air purifiers, air fryers and
coffee machines. For example:

- *"I need a power bank that can charge my laptop, under 3,000 baht."*
- *"Which shop has the cheapest air fryer that arrives this week?"*
- *"Compare smartwatches for running with GPS, budget 10,000 baht, local warranty."*

**Coupons:** the demo shopper has five saved coupons, one per shop plus an
expired one at Shop A (AERO300, BLACKFRIDAY, QW500, CSAVE100, HOME10). When a
cart is prepared, the shop applies the best saved coupon for it; the shopper
can also give a code. Each shop decides whether a code is valid, using the ACP
discount extension. See the runbook's Coupons section.

**The approval gate:** the assistant can never buy on its own. The commerce
connector only completes a checkout in a later message than the one that
prepared the cart, after the shopper says yes. This is enforced in code, not
by the model.

## 7. Stop, restart, reset

```bash
# stop everything (keeps data)
docker compose -f docker-compose.yaml -f docker-compose.multishop.yaml down

# start again later (remember: source .env first)
source .env
docker compose -f docker-compose.yaml -f docker-compose.multishop.yaml up -d

# stop and wipe all data, including the shops' orders
docker compose -f docker-compose.yaml -f docker-compose.multishop.yaml down -v
```

After pulling new code, add `--build` to the `up` command.

---

## Using Podman

Run these once per terminal, before the steps above:

```bash
podman machine start
export DOCKER_CONTEXT=podman
```

`docker compose` then talks to Podman. If you have only the `podman` CLI, use
`podman compose` in place of `docker compose` in every command.

On macOS, give the Podman machine enough memory and disk, for example
`podman machine stop`, then `podman machine set --memory 16384 --disk-size 100`,
then `podman machine start`.

## Why `DEMO_TODAY`

The shops' delivery dates are counted from "today": Shop A ships on Thursdays,
Shop B on Fridays. Pinning today to Monday 7 December 2026 makes the script's
"by Friday" always mean Friday 11 December, so both Shop A and Shop B qualify
whatever the real date is. Remove the line from `.env` to use the real date.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `docker compose` says the `.env` variables are empty, or replies refuse to answer | You forgot `source .env` in this terminal, or the API key in `.env` is wrong. Fix the key, `source .env`, run `up -d` again. |
| Build fails with `i/o timeout` or cannot pull images | The container engine has no internet. Check your network/VPN, restart Docker Desktop or `podman machine stop` / `start`, and run the command again. |
| UI shows **Bad Gateway** | The assistant restarted and the web proxy lost it: `docker restart nginx-proxy`, then refresh. |
| `up` fails with *"has dependent containers"* | `docker rm -f relay-collector orchestrator`, then run `up -d` again. |
| Only Shop B qualifies, or Shop A arrives "too late" | `DEMO_TODAY` is not set: add it to `.env`, `source .env`, `up -d` again. |
| Right-hand panel stays empty | It connects after the first message; refresh the page. Check `curl localhost:8020/health` and `docker logs commerce-connector`. |
| A shop shows unrelated products | Its database was created without its catalog: `down -v`, then `up -d`. |
| Containers keep restarting | Not enough memory. Give Docker/Podman more memory or close other apps. |

To see what a service is doing: `docker logs -f orchestrator` (the
assistant), `docker logs -f commerce-connector`, `docker logs -f shop-b`.

## More detail

- [retail-shopping-assistant/docs/MULTISHOP_DEMO.md](retail-shopping-assistant/docs/MULTISHOP_DEMO.md):
  how the demo is built, the four shops' characters, changing the catalogs,
  adding a shop.
- [retail-shopping-assistant/docs/DEPLOYMENT.md](retail-shopping-assistant/docs/DEPLOYMENT.md):
  the blueprint's own deployment guide, including running the models locally on
  GPUs.
