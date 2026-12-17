# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

Multi-store AI customer-support bot (demo store: fictional "Harbor & Pine"). Gemini with tool calling answers from data in Supabase; FastAPI serves the chat API and an embeddable widget. Code comments, docstrings and helper scripts are in Turkish; user-facing bot text and the README are English. `TESLIM_PLANI.md` is the (Turkish) plan for the multi-store/widget/Shopify-import work, including the Supabase SQL.

## Commands

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # GEMINI_API_KEY, SUPABASE_URL, SUPABASE_KEY, optional GEMINI_MODEL
# run schema.sql (and the stores SQL from TESLIM_PLANI.md) in the Supabase SQL editor, then:
python yukle.py                 # load veri/ into Supabase (idempotent: upserts products/orders, rewrites KB)
python yukle.py --store <id> --dir musteriler/<id>   # load another store's data
uvicorn app.server:app --port 8000   # or ./baslat.command (opens Safari)
python -m app.bot               # terminal chat with the bot
python -m unittest tests.test_widget_api              # all tests (no network; Gemini/Supabase are mocked)
python -m unittest tests.test_widget_api.RichWidgetTests.<test_name>   # single test
python import_shopify.py products_export.csv musteriler/<id>   # Shopify CSV -> products.json format
python test_gemini.py / python test_supabase.py        # live connectivity checks (via ./test.command)
```

The `*.command` files are macOS double-click wrappers around the commands above. No linter is configured.

## Architecture

- `app/bot.py` — core logic. `reply_rich()` builds history, calls `generate_content` with three plain-Python tool functions (`search_knowledge_base`, `search_products`, `lookup_order`; Gemini auto-calls them from their docstrings/signatures, so docstrings are effectively prompts). Returns reply text plus structured `cards` (products whose name/SKU appears in the reply) and `order`.
- Per-request state flows through `contextvars` (`CURRENT_STORE` for multi-tenancy, `_turn_artifacts` for collecting product/order data the tools touched during a turn) — tools take no store argument, so always go through `reply_rich` or set `CURRENT_STORE` yourself.
- Every DB query is scoped by `store_id`; store config (`stores` table: name, support email, brand color, greeting, chips, `allowed_origins`) is cached 5 min in `get_store`. The system prompt is generated per store in `system_prompt()`.
- `lookup_order` only returns data when order number AND email both match; keep that invariant (the prompt also forbids revealing otherwise).
- The server is stateless (Vercel-friendly): the browser keeps chat history and sends it with each request; `MAX_HISTORY`/`MAX_TURNS` cap it. Chat logs go to `chat_logs` (failures swallowed).
- `app/server.py` — FastAPI: `POST /api/chat`, `GET /api/store/{id}`, `/widget.js`, `/health`, static files. CORS is wide open at the middleware level; the real check is the per-store `allowed_origins` in `/api/chat` (plus `OWN_ORIGIN` and localhost). In-memory per-IP and global rate limits are best-effort (per instance).
- `app/static/widget.js` — embeddable chat widget (`<script src=".../widget.js" data-store="ID" defer>`), keeps history in sessionStorage; `app/static/index.html` is the demo shop page. Product images live in `app/static/products/<SKU>.svg` (harbor-pine only; other stores use `image_url`).
- `veri/` — demo data (products, orders, policies/FAQ/size guide markdown) loaded by `yukle.py`; `schema.sql` defines tables with RLS (server-only access) and the `search_kb` full-text RPC.
