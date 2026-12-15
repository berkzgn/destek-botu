"""Web sunucusu: sohbet sayfasını ve /api/chat uç noktasını sunar.

Yerelde: uvicorn app.server:app --port 8000  ->  http://localhost:8000
Vercel: app/server.py içindeki `app` otomatik bulunur, ayar gerekmez.
Not: Vercel'de hız sınırı her sunucu örneği için ayrı tutulur (en iyi çaba);
asıl üst sınır Gemini'nin ücretsiz kotasıdır, aşılırsa bot kibarca bekletir.
"""
import time
import uuid
from collections import defaultdict, deque
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.bot import get_store, reply_rich

app = FastAPI(title="Harbor & Pine Support Bot", docs_url=None, redoc_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],              # asıl kontrol /api/chat içinde, mağaza bazında
    allow_methods=["GET", "POST"],
    allow_headers=["content-type"],
)
OWN_ORIGIN = "https://destek-botu.vercel.app"
STATIC = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC), name="static")

# ---- Kötüye kullanım koruması (herkese açık demo, ücretsiz Gemini kotası) ----
PER_MINUTE = 6      # bir IP'den dakikada en fazla mesaj
PER_DAY = 60        # bir IP'den günde en fazla mesaj
GLOBAL_PER_MINUTE = 12  # tüm ziyaretçiler toplamı (Gemini ücretsiz hız sınırının altında)
_hits: dict[str, deque] = defaultdict(deque)
_global: deque = deque()


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    return fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "?")


def _allowed(ip: str) -> bool:
    now = time.time()
    q = _hits[ip]
    while q and now - q[0] > 86400:
        q.popleft()
    while _global and now - _global[0] > 60:
        _global.popleft()
    last_minute = sum(1 for t in q if now - t < 60)
    if last_minute >= PER_MINUTE or len(q) >= PER_DAY or len(_global) >= GLOBAL_PER_MINUTE:
        return False
    q.append(now)
    _global.append(now)
    if len(_hits) > 5000:  # bellek sınırı
        _hits.clear()
    return True


class Turn(BaseModel):
    role: str = Field(pattern="^(user|model)$")
    text: str = Field(max_length=2000)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    session_id: str | None = Field(default=None, max_length=64)
    history: list[Turn] = Field(default_factory=list, max_length=60)
    store_id: str = Field(default="harbor-pine", pattern=r"^[a-z0-9-]{2,40}$")


class ChatOut(BaseModel):
    reply: str
    session_id: str
    cards: list[dict] = Field(default_factory=list)
    order: dict | None = None
    lang: str = "en"


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.post("/api/chat", response_model=ChatOut)
async def chat(body: ChatIn, request: Request):
    text = body.message.strip()
    if not text:
        raise HTTPException(400, "Empty message")
    sid = body.session_id or str(uuid.uuid4())
    if not _allowed(_client_ip(request)):
        return ChatOut(reply="You're sending messages a bit fast. Please wait a minute and try again.",
                       session_id=sid)
    store = await run_in_threadpool(get_store, body.store_id)
    if not store:
        raise HTTPException(404, "Unknown store")
    origin = request.headers.get("origin")
    if origin and origin not in (store["allowed_origins"] or []) + [OWN_ORIGIN] \
       and not origin.startswith("http://localhost"):
        raise HTTPException(403, "Origin not allowed")
    res = await run_in_threadpool(reply_rich, body.store_id, sid, text, [t.model_dump() for t in body.history])
    return ChatOut(reply=res["reply"], session_id=sid, cards=res["cards"], order=res["order"], lang=res["lang"])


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


@app.get("/health")
def health():
    return {"ok": True}
