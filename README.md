# Harbor & Pine — AI Customer Support Bot (Demo)

An AI support assistant for a (fictional) online clothing store. It answers from the store's own data instead of making things up.

**What it does**
- Answers product questions: price, fabric, colors, stock by size, fit and care
- Recommends a size from the size guide and each product's fit notes
- Explains shipping, international delivery, returns, exchanges and payment policies
- Tracks orders securely: order details are shown only when the order number **and** the email match
- Replies in the customer's language
- Logs every conversation for review

**How it works**
- **Gemini** with tool calling decides which tool to use: knowledge-base search, product search or order lookup
- **Supabase (Postgres)** stores products, orders, the knowledge base (full-text search) and chat logs; row-level security is on for every table and only the server can read them
- **FastAPI** serves the chat API and a lightweight chat widget that can be embedded in any site (Shopify, WooCommerce, Webflow)
- Stateless server (chat history kept in the browser), deployable on Vercel with zero configuration
- Rate limiting per visitor protects the API quota

**Try it** — test orders: `HP10418` + `liam.nguyen@example.com`, or `HP10412` + `lucas.garcia@example.com` (a delayed shipment).

## Run locally
```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill in GEMINI_API_KEY, SUPABASE_URL, SUPABASE_KEY
# run schema.sql in the Supabase SQL editor, then:
python yukle.py
uvicorn app.server:app --port 8000
```

All store data, customers and orders in this repository are fictional.
