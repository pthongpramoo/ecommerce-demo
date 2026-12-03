# Multi-Shop Agentic Commerce Demo

One platform shopping assistant searches, compares and buys from several
partner shops on the shopper's behalf, and checks out only after the shopper
approves. The booth UI is in Thai.

This repository holds two projects side by side, each based on an NVIDIA AI
Blueprint (Apache-2.0, see each folder's `LICENSE`):

| Folder | Based on | Role in the demo |
|---|---|---|
| `retail-shopping-assistant/` | [retail-shopping-assistant](https://github.com/NVIDIA-AI-Blueprints/retail-shopping-assistant) | The assistant (Deep Agents + Nemotron), the commerce connector with the approval gate, and the UI |
| `Retail-Agentic-Commerce/` | [Retail-Agentic-Commerce](https://github.com/NVIDIA-AI-Blueprints/Retail-Agentic-Commerce) | The partner shops: four mock merchants and payment services speaking ACP |

All shops, products, prices and payments are mock data. No real money moves.

## Run it

See [retail-shopping-assistant/docs/MULTISHOP_DEMO.md](retail-shopping-assistant/docs/MULTISHOP_DEMO.md)
for prerequisites, the run command, the demo script and troubleshooting.
