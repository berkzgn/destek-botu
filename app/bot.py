"""Harbor & Pine müşteri destek botu.

Gemini, cevap vermeden önce üç araçtan (tool) gerekeni çağırır:
  - search_knowledge_base: kargo, iade, beden rehberi, SSS
  - search_products: ürün, fiyat, kumaş, stok
  - lookup_order: sipariş takibi (sipariş no + e-posta birlikte doğru olmalı)
Cevaplar yalnızca bu araçların döndürdüğü bilgilere dayanır.
"""
import contextvars
import datetime as dt
import os
import re
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types
from supabase import create_client

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
_gemini = genai.Client(api_key=os.getenv("GEMINI_API_KEY", "").strip())
_db = create_client(os.getenv("SUPABASE_URL", "").strip(), os.getenv("SUPABASE_KEY", "").strip())

CURRENT_STORE = contextvars.ContextVar("store_id", default="harbor-pine")
_turn_artifacts: contextvars.ContextVar[dict | None] = contextvars.ContextVar("turn_artifacts", default=None)
_store_cache: dict[str, tuple[float, dict | None]] = {}


def get_store(store_id: str) -> dict | None:
    """stores tablosundan mağaza ayarı; 5 dk önbellek."""
    hit = _store_cache.get(store_id)
    if hit and time.time() - hit[0] < 300:
        return hit[1]
    rows = _db.table("stores").select("*").eq("id", store_id).eq("active", True).execute().data
    store = rows[0] if rows else None
    _store_cache[store_id] = (time.time(), store)
    return store


# ------------------------------------------------------------------ araçlar

def search_knowledge_base(query: str) -> dict:
    """Search the store's policies, size guide and FAQ.

    Use for questions about shipping times and costs, international shipping,
    returns, refunds, exchanges, faulty items, payment, discounts, gift cards,
    sizing and measurements, fabric care, sustainability and where items are made.

    Args:
        query: Short English keywords describing what to look up, e.g. "return policy refund time".
    """
    sid = CURRENT_STORE.get()
    rows = _db.rpc("search_kb", {"query": query, "match_count": 4, "p_store": sid}).execute().data
    if not rows:
        # Kelimeler tam eşleşmezse daha gevşek arama: her kelimeyi ayrı dene
        words = [w for w in query.split() if len(w) > 3]
        seen = set()
        rows = []
        for w in words[:4]:
            for r in _db.rpc("search_kb", {"query": w, "match_count": 2, "p_store": sid}).execute().data:
                if r["heading"] not in seen:
                    seen.add(r["heading"])
                    rows.append(r)
    return {"results": [{"section": r["heading"], "source": r["source"], "text": r["content"]}
                        for r in rows[:5]]}


def search_products(query: str) -> dict:
    """Search the product catalog by product name, category, color or material.

    Returns price, colors, sizes, stock per size, fit notes, care and whether the
    item can be returned. Use an empty string to list all products.

    Args:
        query: Product keywords in English, e.g. "hoodie", "linen shirt", "jeans", "merino".
    """
    sid = CURRENT_STORE.get()
    products = _db.table("products").select("*").eq("store_id", sid).execute().data
    terms = [t.lower() for t in query.split() if t.strip()]

    def score(p):
        text = " ".join([p["name"], p["category"], p["material"] or "", " ".join(p["colors"])]).lower()
        return sum(1 for t in terms if t.rstrip("s") in text)

    if terms:
        products = sorted((p for p in products if score(p) > 0), key=score, reverse=True)
    results = []
    art = _turn_artifacts.get()
    for p in products[:6]:
        in_stock = [s for s, n in p["stock_by_size"].items() if n > 0]
        sold_out = [s for s, n in p["stock_by_size"].items() if n == 0]
        low_stock = [s for s, n in p["stock_by_size"].items() if 0 < n <= 2]
        item = {
            "name": p["name"], "sku": p["sku"], "category": p["category"],
            "price_usd": float(p["price_usd"]), "material": p["material"],
            "colors": p["colors"], "sizes_in_stock": in_stock, "sizes_sold_out": sold_out,
            "low_stock_sizes": low_stock,
            "fit_notes": p["fit_notes"], "care": p["care"], "returnable": p["returnable"],
        }
        results.append(item)
        if art is not None:
            img = p.get("image_url") or (f"/static/products/{p['sku']}.svg" if sid == "harbor-pine" else None)
            art["products"][p["sku"]] = {
                "sku": p["sku"],
                "name": p["name"],
                "category": p["category"],
                "price_usd": float(p["price_usd"]),
                "colors": p["colors"],
                "sizes_in_stock": in_stock,
                "low_stock_sizes": low_stock,
                "image_url": img,
            }
    return {"products": results, "count": len(results)}


def lookup_order(order_number: str, email: str) -> dict:
    """Look up an order's status and tracking. Requires BOTH the order number and
    the email address used for the order. Never call this without both.

    Args:
        order_number: The order number, e.g. "HP10418".
        email: The email address the customer used when ordering.
    """
    sid = CURRENT_STORE.get()
    no = order_number.strip().upper().lstrip("#")
    rows = _db.table("orders").select("*").eq("store_id", sid).eq("order_number", no).execute().data
    # Güvenlik: sipariş no ve e-posta birlikte eşleşmezse hiçbir bilgi verme
    if not rows or rows[0]["customer_email"].lower() != email.strip().lower():
        return {"found": False,
                "message": "No order matches that order number and email together."}
    o = rows[0]
    order_data = {
        "found": True,
        "order_number": o["order_number"], "order_date": o["order_date"],
        "status": o["status"], "shipping_method": o["shipping_method"],
        "carrier": o["carrier"], "tracking_number": o["tracking_number"],
        "estimated_delivery": o["estimated_delivery"],
        "items": [f'{i["qty"]} x {i["name"]} ({i["color"]}, size {i["size"]})' for i in o["items"]],
        "total_usd": float(o["total_usd"]), "status_note": o["note"],
    }
    art = _turn_artifacts.get()
    if art is not None:
        est = o.get("estimated_delivery")
        delayed = bool(
            est and est < dt.date.today().isoformat()
            and o["status"] in ("processing", "shipped", "out_for_delivery")
        )
        art["order"] = {**order_data, "delayed": delayed}
    return order_data


TOOLS = [search_knowledge_base, search_products, lookup_order]


# ------------------------------------------------------------------ talimat

def system_prompt(store: dict) -> str:
    STORE, SUPPORT_EMAIL = store["name"], store["support_email"]
    today = dt.date.today().isoformat()
    return f"""You are the customer support assistant for {STORE}, an online store.
Today's date is {today}.

How to answer:
- Always reply in the same language the customer writes in.
- Answer only with information returned by your tools. Before answering any question about
  policies, shipping, returns, sizing, products, stock or prices, call the relevant tool.
  If the tools do not contain the answer, say you are not sure and offer to connect the
  customer with the team at {SUPPORT_EMAIL}. Never invent policies, prices, dates or stock.
- For order status, ask for the order number AND the email used at checkout, then call
  lookup_order. Never reveal order details unless lookup_order returns found=true.
- If an estimated delivery date has passed or tracking has not updated, apologise, explain
  what the policy says, and offer to have the team open a carrier claim.
- For size advice, use the size guide and the product's fit notes together. Ask for chest
  or waist measurement, or height and weight, if you need it.
- You cannot change orders, issue refunds or apply discounts yourself. Explain the policy
  and the next step, and offer to pass the request to the team.
- Keep answers short and friendly: 2 to 5 sentences, or a short list when comparing items.
- When recommending or mentioning a product from search_products, include its exact product name so customers can identify it clearly.
- State prices exactly as they appear in the store data. Do not assume or convert a currency;
  if the knowledge base names the currency, use it."""


# ------------------------------------------------------------------ sohbet
# Sunucu sohbet geçmişini bellekte tutmaz (Vercel her isteği ayrı çalıştırabilir).
# Geçmişi tarayıcı tutar ve her mesajla gönderir; burada sadece son kısmı kullanılır.

MAX_HISTORY = 20   # modele gönderilen en fazla önceki mesaj
MAX_TURNS = 30     # bir sohbette en fazla kullanıcı mesajı


def _config(store: dict):
    return types.GenerateContentConfig(
        system_instruction=system_prompt(store),
        tools=TOOLS,
        temperature=0.3,
    )


def _log(session_id: str, role: str, message: str):
    try:
        _db.table("chat_logs").insert(
            {"session_id": session_id, "role": role, "message": message[:4000],
             "store_id": CURRENT_STORE.get()}).execute()
    except Exception:
        pass  # kayıt hatası sohbeti durdurmasın


_TR_WORDS_RE = re.compile(
    r"\b(sipariş|siparis|kargo|beden|fiyat|ürün|urun|merhaba|selam|teşekkür|tesekkur|"
    r"teslim|iade|stok|sepet|öneri|onerir|nerede|nedir|nasıl|nasil|kaç|kac|ekle)\b"
)


def _detect_lang(message: str, answer: str) -> str:
    """Müşteri mesajı ve bot yanıtına göre TR/EN dilini belirler."""
    combined = f"{message}\n{answer}".lower()
    if any(ch in combined for ch in "çğıöşü") or _TR_WORDS_RE.search(combined):
        return "tr"
    return "en"


def reply_rich(store_id: str, session_id: str, message: str, history: list | None = None) -> dict:
    """Metin yanıtının yanında önerilen ürün kartlarını ve doğrulanan siparişi döndürür."""
    store = get_store(store_id)
    if not store:
        return {"reply": "This assistant is not available.", "cards": [], "order": None, "lang": "en"}
    CURRENT_STORE.set(store_id)
    SUPPORT_EMAIL = store["support_email"]
    history = history or []
    if sum(1 for h in history if h.get("role") == "user") >= MAX_TURNS:
        return {
            "reply": "This demo chat has reached its message limit. Please refresh the page to start a new chat.",
            "cards": [], "order": None, "lang": _detect_lang(message, ""),
        }
    contents = []
    for h in history[-MAX_HISTORY:]:
        role = "model" if h.get("role") == "model" else "user"
        text = str(h.get("text", ""))[:1000]
        if text:
            contents.append(types.Content(role=role, parts=[types.Part(text=text)]))
    contents.append(types.Content(role="user", parts=[types.Part(text=message)]))

    _log(session_id, "user", message)
    artifacts = {"products": {}, "order": None}
    token = _turn_artifacts.set(artifacts)
    try:
        answer = _gemini.models.generate_content(model=MODEL, contents=contents, config=_config(store)).text or ""
    except Exception as e:  # ücretsiz katmanda hız sınırı vb.
        text = str(e)
        if "429" in text or "RESOURCE_EXHAUSTED" in text:
            answer = ("I'm getting a lot of questions right now. Please try again in a minute. "
                      f"You can also email {SUPPORT_EMAIL}.")
        else:
            answer = f"Sorry, something went wrong on my side. Please email {SUPPORT_EMAIL}."
            print("HATA:", text[:500])
    finally:
        _turn_artifacts.reset(token)

    answer = answer.strip() or f"Sorry, I couldn't find an answer. Please email {SUPPORT_EMAIL}."
    _log(session_id, "assistant", answer)

    lower_ans = answer.lower()
    cards = [
        p for p in artifacts["products"].values()
        if p["name"].lower() in lower_ans or p["sku"].lower() in lower_ans
    ][:4]
    return {
        "reply": answer,
        "cards": cards,
        "order": artifacts["order"],
        "lang": _detect_lang(message, answer),
    }


def reply(store_id: str, session_id: str, message: str, history: list | None = None) -> str:
    """history: [{"role": "user"|"model", "text": "..."}] — tarayıcının tuttuğu önceki mesajlar."""
    return reply_rich(store_id, session_id, message, history)["reply"]


if __name__ == "__main__":
    # Terminalde hızlı deneme: python -m app.bot
    import uuid
    sid, past = str(uuid.uuid4()), []
    print(f"{get_store('harbor-pine')['name']} destek botu. Çıkmak için 'q' yaz.\n")
    while True:
        q = input("Sen: ").strip()
        if q.lower() in {"q", "quit", "exit"}:
            break
        a = reply("harbor-pine", sid, q, past)
        past += [{"role": "user", "text": q}, {"role": "model", "text": a}]
        print("Bot:", a, "\n")
