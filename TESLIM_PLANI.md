# Teslime hazırlık: çoklu mağaza + siteye eklenebilir sohbet + Shopify içe aktarma

Amaç: Yeni bir müşteri geldiğinde aynı gün kurulum yapabilmek.

1. Her mağazanın verisi ayrı tutulur (`store_id`).
2. Müşteri sitesine tek satır kod eklenir:
   `<script src="https://destek-botu.vercel.app/widget.js" data-store="MAGAZA-ID" defer></script>`
3. Shopify ürün CSV'si tek komutla yüklenir.

Sıra: Adım 1 (SQL) → 2 (bot.py) → 3 (server.py) → 4 (widget.js) → 5 (yukle.py) → 6 (import_shopify.py) → 7 (test ve yayın).
Mevcut demo (`harbor-pine`) her adımdan sonra çalışmaya devam eder.

---

## Adım 1: Supabase SQL (SQL Editor'de bir kez çalıştır)

```sql
-- 1) Mağazalar tablosu
create table if not exists public.stores (
  id              text primary key,                 -- ör. 'harbor-pine'
  name            text not null,
  support_email   text not null,
  brand_color     text not null default '#34483a',
  greeting        text not null default 'Hi! How can I help you today?',
  chips           text[] not null default '{}',     -- hızlı soru düğmeleri
  allowed_origins text[] not null default '{}',     -- ör. {'https://magaza.com','https://www.magaza.com'}
  active          boolean not null default true,
  created_at      timestamptz not null default now()
);
alter table public.stores enable row level security;
grant select, insert, update, delete on public.stores to service_role;

insert into public.stores (id, name, support_email, greeting, chips, allowed_origins) values (
  'harbor-pine', 'Harbor & Pine', 'support@harborandpine.example',
  'Hi! I''m the Harbor & Pine assistant. I can help with sizing, products, shipping, returns and order tracking.',
  array['Where is my order?','What size hoodie should I get?','What is your return policy?','Do you ship to the UK?'],
  array['https://destek-botu.vercel.app']
) on conflict (id) do nothing;

-- 2) Diğer tablolara store_id (mevcut satırlar otomatik 'harbor-pine' olur)
alter table public.products  add column if not exists store_id text not null default 'harbor-pine' references public.stores(id);
alter table public.orders    add column if not exists store_id text not null default 'harbor-pine' references public.stores(id);
alter table public.kb_chunks add column if not exists store_id text not null default 'harbor-pine' references public.stores(id);
alter table public.chat_logs add column if not exists store_id text not null default 'harbor-pine' references public.stores(id);

-- 3) Aynı SKU / sipariş no farklı mağazalarda olabilsin
alter table public.products drop constraint if exists products_pkey;
alter table public.products add primary key (store_id, sku);
alter table public.orders   drop constraint if exists orders_pkey;
alter table public.orders   add primary key (store_id, order_number);
create index if not exists kb_chunks_store_idx on public.kb_chunks (store_id);
create index if not exists chat_logs_store_idx on public.chat_logs (store_id, created_at);

-- 4) Arama fonksiyonu mağazaya göre filtrelesin
drop function if exists public.search_kb(text, int);
create or replace function public.search_kb(query text, match_count int default 5, p_store text default 'harbor-pine')
returns table (source text, heading text, content text, rank real)
language sql stable
set search_path = public
as $$
  select k.source, k.heading, k.content,
         ts_rank(k.fts, websearch_to_tsquery('english', query)) as rank
  from public.kb_chunks k
  where k.store_id = p_store
    and k.fts @@ websearch_to_tsquery('english', query)
  order by rank desc
  limit match_count;
$$;
revoke execute on function public.search_kb(text, int, text) from public, anon, authenticated;
grant  execute on function public.search_kb(text, int, text) to service_role;
```

Not: Eski `search_kb`'de `order by` / `limit` satırları farklıysa onları koru. Değişen tek şey `p_store` parametresi ve `where k.store_id = p_store` satırı.

---

## Adım 2: `app/bot.py`

**2a. En üste (import'ların altına) ekle:**

```python
import contextvars, time

CURRENT_STORE = contextvars.ContextVar("store_id", default="harbor-pine")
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
```

**2b.** `STORE = ...` ve `SUPPORT_EMAIL = ...` sabitlerini sil.

**2c. Araçlar (tool) mağazaya göre filtrelesin.** Her araç fonksiyonunun başına `sid = CURRENT_STORE.get()` ekle, sonra:

| Yer | Eski | Yeni |
|---|---|---|
| `search_knowledge_base` (2 yer) | `{"query": ..., "match_count": N}` | `{"query": ..., "match_count": N, "p_store": sid}` |
| `search_products` | `.table("products").select("*").execute()` | `.table("products").select("*").eq("store_id", sid).execute()` |
| `lookup_order` | `.eq("order_number", no)` | `.eq("store_id", sid).eq("order_number", no)` |

`store_id` araçların parametresi olmamalı (Gemini görmesin). Bu yüzden `contextvars` kullanıyoruz.

**2d. `system_prompt` ve `_config` mağazayı alsın:**

```python
def system_prompt(store: dict) -> str:
    STORE, SUPPORT_EMAIL = store["name"], store["support_email"]
    today = dt.date.today().isoformat()
    return f"""...(mevcut metin aynen kalsın)..."""

def _config(store: dict):
    return types.GenerateContentConfig(
        system_instruction=system_prompt(store),
        tools=TOOLS,
        temperature=0.3,
    )
```

"an online clothing store" ifadesini "an online store" yap, çünkü her müşteri giyim satmayabilir.

**2e. `_log` store_id yazsın:** insert sözlüğüne `"store_id": CURRENT_STORE.get()` ekle.

**2f. `reply` imzası:**

```python
def reply(store_id: str, session_id: str, message: str, history: list | None = None) -> str:
    store = get_store(store_id)
    if not store:
        return "This assistant is not available."
    CURRENT_STORE.set(store_id)
    # ... mevcut gövde aynı; _config() → _config(store)
    # 429 mesajındaki SUPPORT_EMAIL → store["support_email"]
```

---

## Adım 3: `app/server.py`

**3a. Import ve CORS** (`app = FastAPI(...)` satırının hemen altına):

```python
from fastapi import HTTPException
from fastapi.middleware.cors import CORSMiddleware
from .bot import reply, get_store   # mevcut import'u buna çevir

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],              # asıl kontrol aşağıda, mağaza bazında
    allow_methods=["GET", "POST"],
    allow_headers=["content-type"],
)
OWN_ORIGIN = "https://destek-botu.vercel.app"
```

**3b. `ChatIn`'e alan ekle:**

```python
    store_id: str = Field(default="harbor-pine", pattern=r"^[a-z0-9-]{2,40}$")
```

**3c. `chat` fonksiyonunda, `reply` çağrısından önce:**

```python
    store = await run_in_threadpool(get_store, body.store_id)
    if not store:
        raise HTTPException(404, "Unknown store")
    origin = request.headers.get("origin")
    if origin and origin not in (store["allowed_origins"] or []) + [OWN_ORIGIN] \
       and not origin.startswith("http://localhost"):
        raise HTTPException(403, "Origin not allowed")
```

`reply` çağrısını şöyle değiştir:
`await run_in_threadpool(reply, body.store_id, sid, text, [t.model_dump() for t in body.history])`

**3d. İki yeni uç nokta:**

```python
@app.get("/api/store/{store_id}")
async def store_config(store_id: str):
    s = await run_in_threadpool(get_store, store_id)
    if not s:
        raise HTTPException(404, "Unknown store")
    return {k: s[k] for k in ("name", "brand_color", "greeting", "chips")}

@app.get("/widget.js")
def widget():
    return FileResponse(STATIC / "widget.js", media_type="application/javascript",
                        headers={"Cache-Control": "public, max-age=3600"})
```

---

## Adım 4: Yeni dosya `app/static/widget.js`

Shadow DOM kullanır, böylece müşteri sitesinin CSS'i pencereyi bozmaz, pencere de siteyi bozmaz.

```js
(() => {
  const me = document.currentScript;
  const STORE = me.dataset.store || "harbor-pine";
  const API = new URL(me.src).origin;
  const KEY = "aichat_" + STORE;
  const store = {
    get: (k, d) => { try { return JSON.parse(sessionStorage.getItem(KEY + k)) ?? d; } catch { return d; } },
    set: (k, v) => { try { sessionStorage.setItem(KEY + k, JSON.stringify(v)); } catch {} },
  };
  let history = store.get("h", []);
  let sid = store.get("s", null);
  let cfg = { name: "Support", brand_color: "#34483a", greeting: "Hi! How can I help you today?", chips: [] };

  const esc = t => t.replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const render = t => esc(t)
    .replace(/\*\*(.+?)\*\*/g, "<b>$1</b>")
    .replace(/^[-*] (.+)$/gm, "• $1")
    .replace(/\n/g, "<br>");

  const host = document.createElement("div");
  host.style.cssText = "position:fixed;right:20px;bottom:20px;z-index:2147483000";
  document.body.appendChild(host);
  const root = host.attachShadow({ mode: "open" });
  root.innerHTML = `
  <style>
    :host{--c:#34483a;font:14px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
    .fab{background:var(--c);color:#fff;border:0;border-radius:999px;padding:12px 18px;font:600 14px system-ui;cursor:pointer;box-shadow:0 6px 20px rgba(0,0,0,.2)}
    .panel{position:absolute;right:0;bottom:56px;width:min(370px,calc(100vw - 40px));height:min(540px,72vh);background:#fff;border-radius:16px;box-shadow:0 12px 40px rgba(0,0,0,.22);display:flex;flex-direction:column;overflow:hidden}
    .panel[hidden]{display:none}
    .hd{background:var(--c);color:#fff;padding:14px 16px;display:flex;justify-content:space-between;align-items:center}
    .hd b{display:block}.hd small{opacity:.85}
    .x{background:none;border:0;color:#fff;font-size:20px;cursor:pointer}
    .log{flex:1;overflow:auto;padding:14px;display:flex;flex-direction:column;gap:8px;background:#fafaf8}
    .m{max-width:85%;padding:9px 12px;border-radius:12px;color:#1c1e1c;background:#eeeeea;align-self:flex-start;word-wrap:break-word}
    .m.u{background:var(--c);color:#fff;align-self:flex-end}
    .chips{display:flex;flex-wrap:wrap;gap:6px;padding:0 14px 8px;background:#fafaf8}
    .chips button{border:1px solid #ddd;background:#fff;border-radius:999px;padding:5px 10px;cursor:pointer;font:12px system-ui}
    form{display:flex;border-top:1px solid #eee}
    input{flex:1;border:0;padding:13px 14px;font:14px system-ui;outline:none}
    .send{border:0;background:none;color:var(--c);font:600 14px system-ui;padding:0 16px;cursor:pointer}
    .foot{font:11px system-ui;color:#999;text-align:center;padding:4px 0 6px}
  </style>
  <div class="panel" hidden role="dialog" aria-label="Customer support chat">
    <div class="hd"><div><b class="nm"></b><small>AI assistant · replies instantly</small></div><button class="x" aria-label="Close">×</button></div>
    <div class="log"></div><div class="chips"></div>
    <form><input placeholder="Type your question…" maxlength="1000" aria-label="Type your question"><button class="send">Send</button></form>
    <div class="foot">AI assistant · may make mistakes</div>
  </div>
  <button class="fab">Chat with us</button>`;

  const $ = s => root.querySelector(s);
  const log = $(".log"), panel = $(".panel"), input = $("input"), chips = $(".chips");
  const add = (text, user) => {
    const d = document.createElement("div");
    d.className = "m" + (user ? " u" : "");
    d.innerHTML = user ? esc(text) : render(text);
    log.appendChild(d); log.scrollTop = log.scrollHeight; return d;
  };
  const paint = () => {
    host.style.setProperty("--c", cfg.brand_color);
    $(".nm").textContent = cfg.name;
    log.innerHTML = ""; add(cfg.greeting, false);
    history.forEach(h => add(h.text, h.role === "user"));
    chips.innerHTML = "";
    if (!history.length) cfg.chips.forEach(c => {
      const b = document.createElement("button"); b.type = "button"; b.textContent = c;
      b.onclick = () => send(c); chips.appendChild(b);
    });
  };
  async function send(text) {
    text = text.trim(); if (!text) return;
    chips.innerHTML = ""; add(text, true); input.value = "";
    const wait = add("…", false);
    try {
      const r = await fetch(API + "/api/chat", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ store_id: STORE, message: text, session_id: sid, history: history.slice(-20) }),
      });
      const data = await r.json();
      const answer = data.reply || "Sorry, something went wrong. Please try again.";
      sid = data.session_id || sid;
      wait.innerHTML = render(answer);
      history.push({ role: "user", text: text.slice(0, 1000) }, { role: "model", text: answer.slice(0, 2000) });
      store.set("h", history.slice(-40)); store.set("s", sid);
    } catch { wait.textContent = "Connection problem. Please try again."; }
  }

  $(".fab").onclick = () => { panel.hidden = !panel.hidden; if (!panel.hidden) input.focus(); };
  $(".x").onclick = () => { panel.hidden = true; };
  $("form").onsubmit = e => { e.preventDefault(); send(input.value); };

  fetch(API + "/api/store/" + encodeURIComponent(STORE))
    .then(r => r.ok ? r.json() : null).then(c => { if (c) cfg = { ...cfg, ...c }; paint(); })
    .catch(paint);
})();
```

Demo sayfasında da (`index.html`) bu widget'ı kullanmak istersen eski sohbet kodunu sil, `</body>`'den önce şunu koy:
`<script src="/widget.js" data-store="harbor-pine" defer></script>`
İstemezsen dokunma, ikisi ayrı çalışır.

---

## Adım 5: `yukle.py`, mağaza parametresi

Dosyanın başına:

```python
import argparse
ap = argparse.ArgumentParser()
ap.add_argument("--store", default="harbor-pine")
ap.add_argument("--dir", default="veri")        # mağaza verisinin klasörü
ARGS = ap.parse_args()
```

`main()` içinde:
- Dosya yolları: `"veri/..."` yerine `f"{ARGS.dir}/..."`.
- Her ürün, sipariş ve bilgi parçasına `store_id` ekle:
  `for x in urunler: x["store_id"] = ARGS.store` (siparisler ve parcalar için de aynı).
- KB silme satırını sadece o mağazayı silecek şekilde değiştir:
  `db.table("kb_chunks").delete().eq("store_id", ARGS.store).execute()`
- Test aramasına `"p_store": ARGS.store` ekle.
- Siparişler dosyası yoksa atla: `if os.path.exists(f"{ARGS.dir}/orders.json"):`

Kullanım: `python yukle.py --store magaza-adi --dir musteriler/magaza-adi`

---

## Adım 6: Yeni dosya `import_shopify.py`

Shopify panelinde: **Products › Export › All products › CSV for Excel**. Çıkan dosyayı bu script `products.json` formatına çevirir, sonra `yukle.py` ile yüklenir.

```python
"""Shopify ürün CSV'sini products.json formatına çevirir.
Kullanım: python import_shopify.py products_export.csv musteriler/magaza-adi
"""
import csv, html, json, os, re, sys
from collections import OrderedDict

def temiz(h: str) -> str:
    t = re.sub(r"<(br|/p|/li)\s*/?>", "\n", h or "", flags=re.I)
    t = re.sub(r"<[^>]+>", "", t)
    return re.sub(r"\n{3,}", "\n\n", html.unescape(t)).strip()

def main(csv_yolu: str, cikis: str):
    urunler: "OrderedDict[str, dict]" = OrderedDict()
    with open(csv_yolu, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            h = r.get("Handle", "").strip()
            if not h:
                continue
            u = urunler.get(h)
            if u is None:
                if r.get("Status", "active").lower() not in ("active", ""):
                    continue
                u = urunler[h] = {
                    "sku": h, "name": r.get("Title", "").strip(),
                    "category": r.get("Type") or r.get("Product Category") or "General",
                    "price_usd": float(r.get("Variant Price") or 0),
                    "material": None, "colors": [], "sizes": [], "stock_by_size": {},
                    "fit_notes": temiz(r.get("Body (HTML)", ""))[:1500] or None,
                    "care": None, "returnable": True, "_opts": {},
                }
                for i in (1, 2, 3):
                    ad = (r.get(f"Option{i} Name") or "").strip().lower()
                    if ad:
                        u["_opts"][i] = ad
            for i, ad in u["_opts"].items():
                deger = (r.get(f"Option{i} Value") or "").strip()
                if not deger:
                    continue
                if ad in ("size", "beden"):
                    if deger not in u["sizes"]:
                        u["sizes"].append(deger)
                    try:
                        stok = int(float(r.get("Variant Inventory Qty") or 0))
                    except ValueError:
                        stok = 0
                    u["stock_by_size"][deger] = u["stock_by_size"].get(deger, 0) + max(stok, 0)
                elif ad in ("color", "colour", "renk") and deger not in u["colors"]:
                    u["colors"].append(deger)
            if r.get("Variant Price"):
                u["price_usd"] = min(u["price_usd"] or 1e9, float(r["Variant Price"]))
    for u in urunler.values():
        u.pop("_opts")
    os.makedirs(cikis, exist_ok=True)
    with open(f"{cikis}/products.json", "w", encoding="utf-8") as f:
        json.dump(list(urunler.values()), f, ensure_ascii=False, indent=1)
    print(f"{len(urunler)} ürün → {cikis}/products.json")

if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
```

Not: Fiyat müşterinin para biriminde gelir. `price_usd` alanının adı aynı kalsa da bot fiyatı olduğu gibi okur. Para birimi USD değilse mağazanın SSS dosyasına "Prices are in EUR" gibi bir satır ekle.

---

## Adım 7: Yeni müşteri kurulumu (kontrol listesi) ve test

**Yeni müşteri geldiğinde:**
1. `musteriler/<magaza-id>/` klasörü aç. İçine `policies.md`, `faq.md`, `size_guide.md` koy (müşterinin metinleri, `## Başlık` bölümleriyle). Sipariş takibi Premium'da Shopify bağlantısıyla gelecek, şimdilik `orders.json` yok.
2. `python import_shopify.py products_export.csv musteriler/<magaza-id>`
3. Supabase SQL Editor:
   ```sql
   insert into public.stores (id, name, support_email, brand_color, greeting, chips, allowed_origins)
   values ('<magaza-id>', '<Mağaza Adı>', '<destek@magaza.com>', '#RRGGBB',
           'Hi! I''m the <Mağaza Adı> assistant. How can I help?',
           array['Where is my order?','What is your return policy?'],
           array['https://<magaza.com>','https://www.<magaza.com>']);
   ```
4. `python yukle.py --store <magaza-id> --dir musteriler/<magaza-id>`
5. Müşteriye gönderilecek kod:
   `<script src="https://destek-botu.vercel.app/widget.js" data-store="<magaza-id>" defer></script>`
   Shopify: **Online Store › Themes › Edit code › theme.liquid**, `</body>` satırından hemen önce.

**Bu değişikliklerden sonra test:**
1. `baslat.command` ile yerelde çalıştır, `http://localhost:8000` aç. Demo eskisi gibi çalışmalı (hoodie bedeni, HP10418 sipariş takibi).
2. `http://localhost:8000/api/store/harbor-pine` adresi JSON döndürmeli.
3. Masaüstünde `test-widget.html` oluştur, içine sadece şunu yaz, sonra tarayıcıda aç:
   `<script src="http://localhost:8000/widget.js" data-store="harbor-pine" defer></script>`
   Sağ altta "Chat with us" düğmesi çıkmalı ve sohbet çalışmalı.
4. Sorun yoksa `guncelle.command` ile GitHub'a gönder. Vercel otomatik yayınlar.
5. Canlıda `https://destek-botu.vercel.app/widget.js` adresi kodu göstermeli.

Güvenlik hatırlatması: İlk gerçek müşteri verisini yüklemeden önce Supabase gizli anahtarını yenile (Supabase › Project Settings › API keys) ve yeni anahtarı `.env` ile Vercel ortam değişkenlerine koy.
