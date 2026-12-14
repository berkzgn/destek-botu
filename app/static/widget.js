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
    .replace(/`([^`\n]+)`/g, "<code>$1</code>")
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
    code{background:rgba(0,0,0,.07);font:12px ui-monospace,SFMono-Regular,Menlo,monospace;padding:1px 5px;border-radius:4px}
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
