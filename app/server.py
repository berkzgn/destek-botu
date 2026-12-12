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
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.bot import reply

app = FastAPI(title="Harbor & Pine Support Bot", docs_url=None, redoc_url=None)
STATIC = Path(__file__).parent / "static"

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


class ChatOut(BaseModel):
    reply: str
    session_id: str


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
    answer = await run_in_threadpool(reply, sid, text, [t.model_dump() for t in body.history])
    return ChatOut(reply=answer, session_id=sid)


@app.get("/health")
def health():
    return {"ok": True}
