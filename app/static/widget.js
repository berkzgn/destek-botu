(() => {
  const me = document.currentScript;
  const STORE = me.dataset.store || "harbor-pine";
  const API = new URL(me.src).origin;
  const defaultChips = (() => { try { const a = JSON.parse(me.dataset.chips || "[]"); return Array.isArray(a) ? a : []; } catch { return []; } })();
  const KEY = "aichat_" + STORE;
  const store = {
    get: (k, d) => { try { return JSON.parse(sessionStorage.getItem(KEY + k)) ?? d; } catch { return d; } },
    set: (k, v) => { try { sessionStorage.setItem(KEY + k, JSON.stringify(v)); } catch {} },
  };
  let history = store.get("h", []);
  let sid = store.get("s", null);
  let cart = store.get("c", []);
  let cfg = { name: "Support", brand_color: "#34483a", greeting: "Hi! How can I help you today?", chips: defaultChips };

  const I18N = {
    tr: {
      addToCart: "Sepete Ekle",
      added: "Eklendi ✓",
      outOfStock: "Stokta yok",
      cartTitle: "Sepetim",
      cartEmpty: "Sepetiniz henüz boş.",
      total: "Toplam",
      clear: "Temizle",
      back: "Sohbete dön",
      steps: ["Sipariş Alındı", "Hazırlanıyor", "Kargoda", "Teslim Edildi"],
      outForDelivery: "Dağıtımda",
      cancelled: "İptal Edildi",
      returnInProgress: "İade Sürecinde",
      refunded: "İade Edildi",
      delayed: "Tahmini teslimat tarihi geçti",
      estDelivery: "Tahmini Teslimat",
      orderLabel: "Sipariş",
    },
    en: {
      addToCart: "Add to Cart",
      added: "Added ✓",
      outOfStock: "Out of stock",
      cartTitle: "Your Cart",
      cartEmpty: "Your cart is empty.",
      total: "Total",
      clear: "Clear",
      back: "Back to chat",
      steps: ["Order Placed", "Processing", "Shipped", "Delivered"],
      outForDelivery: "Out for delivery",
      cancelled: "Cancelled",
      returnInProgress: "Return in progress",
      refunded: "Refunded",
      delayed: "Estimated delivery date passed",
      estDelivery: "Est. Delivery",
      orderLabel: "Order",
    },
  };

  const guessLang = text => {
    const s = (text || "").toLowerCase();
    if (/[çğıöşü]/.test(s) || /\b(sipariş|siparis|kargo|beden|fiyat|ürün|urun|merhaba|teslim|iade|stok|sepet|ekle)\b/.test(s)) return "tr";
    return "en";
  };
  let lastLang = (history.length && history[history.length - 1].lang) || (navigator.language.startsWith("tr") ? "tr" : "en");

  const esc = t => String(t ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const render = t => esc(t)
    .replace(/`([^`\n]+)`/g, "<code>$1</code>")
    .replace(/\*\*(.+?)\*\*/g, "<b>$1</b>")
    .replace(/^[-*] (.+)$/gm, "• $1")
    .replace(/\n/g, "<br>");
  const safeImgUrl = u => {
    if (!u || typeof u !== "string") return "";
    if (u.startsWith("/")) return API + u;
    if (/^https?:\/\//i.test(u)) return u;
    return "";
  };
  const fmtPrice = n => "$" + (Number(n || 0) % 1 === 0 ? Number(n || 0).toFixed(0) : Number(n || 0).toFixed(2));
  const FALLBACK_SVG = "data:image/svg+xml;utf8," + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 90"><rect width="120" height="90" rx="10" fill="#f3f1eb"/><path d="M40 28 L52 22 Q60 28 68 22 L80 28 L76 40 L70 36 L70 68 L50 68 L50 36 L44 40 Z" fill="#dcd9d0" stroke="#a6a298" stroke-width="2"/></svg>');

  const host = document.createElement("div");
  host.style.cssText = "position:fixed;right:20px;bottom:20px;z-index:2147483000";
  document.body.appendChild(host);
  const root = host.attachShadow({ mode: "open" });
  root.innerHTML = `
  <style>
    :host{--c:#34483a;font:14px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
    *{box-sizing:border-box}
    .fab{background:var(--c);color:#fff;border:0;border-radius:999px;padding:12px 18px;font:600 14px system-ui;cursor:pointer;box-shadow:0 6px 20px rgba(0,0,0,.2)}
    .panel{position:absolute;right:0;bottom:56px;width:min(380px,calc(100vw - 32px));height:min(560px,74vh);background:#fff;border-radius:16px;box-shadow:0 12px 40px rgba(0,0,0,.22);display:flex;flex-direction:column;overflow:hidden}
    .panel[hidden]{display:none}
    .hd{background:var(--c);color:#fff;padding:13px 15px;display:flex;justify-content:space-between;align-items:center;gap:8px}
    .hd b{display:block;font-size:14px}.hd small{opacity:.85;font-size:12px}
    .hd-act{display:flex;align-items:center;gap:6px}
    .cbtn{background:rgba(255,255,255,.16);color:#fff;border:0;border-radius:999px;padding:5px 10px;font:600 12px system-ui;cursor:pointer;display:flex;align-items:center;gap:5px}
    .cbtn:hover{background:rgba(255,255,255,.26)}
    .x{background:none;border:0;color:#fff;font-size:21px;line-height:1;cursor:pointer;padding:2px 4px}
    .log{flex:1;overflow:auto;padding:14px;display:flex;flex-direction:column;gap:8px;background:#fafaf8}
    .m{max-width:85%;padding:9px 12px;border-radius:12px;color:#1c1e1c;background:#eeeeea;align-self:flex-start;word-wrap:break-word}
    .m.u{background:var(--c);color:#fff;align-self:flex-end}
    code{background:rgba(0,0,0,.07);font:12px ui-monospace,SFMono-Regular,Menlo,monospace;padding:1px 5px;border-radius:4px}
    .rich{width:100%;display:flex;flex-direction:column;gap:8px;align-self:flex-start}
    .cards{display:flex;gap:8px;overflow-x:auto;padding:2px 2px 6px;scroll-snap-type:x mandatory}
    .cards::-webkit-scrollbar{height:5px}
    .cards::-webkit-scrollbar-thumb{background:#d4d2ca;border-radius:99px}
    .pcard{flex:0 0 158px;scroll-snap-align:start;background:#fff;border:1px solid #e5e3dc;border-radius:12px;overflow:hidden;display:flex;flex-direction:column;box-shadow:0 2px 6px rgba(0,0,0,.04)}
    .pimg{width:100%;height:108px;object-fit:contain;background:#f3f1eb;display:block;padding:6px}
    .pbody{padding:8px 10px 10px;display:flex;flex-direction:column;gap:6px;flex:1}
    .pname{font:600 12.5px/1.3 system-ui;color:#1c1e1c;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;min-height:32px}
    .prow{display:flex;align-items:center;justify-content:space-between;gap:6px}
    .pprice{font:700 13px system-ui;color:var(--c)}
    .psz{border:1px solid #d9d7cf;border-radius:6px;padding:3px 5px;font:11.5px system-ui;background:#fff;color:#1c1e1c;max-width:74px}
    .padd{margin-top:auto;width:100%;background:var(--c);color:#fff;border:0;border-radius:8px;padding:7px 8px;font:600 12px system-ui;cursor:pointer;transition:opacity .15s}
    .padd:hover:not(:disabled){opacity:.9}
    .padd:disabled{background:#c5c3bb;cursor:not-allowed}
    .otrack{background:#fff;border:1px solid #e5e3dc;border-radius:12px;padding:11px 12px;box-shadow:0 2px 6px rgba(0,0,0,.04)}
    .ohd{display:flex;justify-content:space-between;align-items:center;gap:6px;margin-bottom:4px}
    .ohd b{font-size:13px;color:#1c1e1c}
    .obadge{font:600 11px system-ui;padding:2px 8px;border-radius:999px;background:#eef2ee;color:var(--c)}
    .obadge.cancel{background:#fdecea;color:#b42318}
    .obadge.warn{background:#fef3c7;color:#92400e}
    .ometa{font-size:11.5px;color:#62655f;margin-bottom:10px;line-height:1.4}
    .owarn{margin-top:6px;font:600 11.5px system-ui;color:#b45309;background:#fffbeb;border:1px solid #fde68a;border-radius:8px;padding:5px 8px}
    .tl{display:flex;align-items:flex-start;justify-content:space-between;position:relative;gap:2px;margin-top:4px}
    .tl-step{flex:1;display:flex;flex-direction:column;align-items:center;text-align:center;position:relative;z-index:1}
    .tl-step:not(:last-child)::after{content:"";position:absolute;top:10px;left:50%;width:100%;height:2px;background:#e0ded6;z-index:-1}
    .tl-step.done:not(:last-child)::after{background:var(--c)}
    .tl-dot{width:20px;height:20px;border-radius:999px;background:#e8e6df;color:#7a7d76;font:700 11px/20px system-ui;display:flex;align-items:center;justify-content:center;border:2px solid #fff;box-shadow:0 0 0 1.5px #d4d2ca}
    .tl-step.done .tl-dot{background:var(--c);color:#fff;box-shadow:0 0 0 1.5px var(--c)}
    .tl-step.active .tl-dot{background:#fff;color:var(--c);box-shadow:0 0 0 2.5px var(--c)}
    .tl-step.cancel .tl-dot{background:#b42318;color:#fff;box-shadow:0 0 0 1.5px #b42318}
    .tl-lbl{margin-top:5px;font:500 10.5px/1.25 system-ui;color:#6e716a}
    .tl-step.done .tl-lbl,.tl-step.active .tl-lbl{color:#1c1e1c;font-weight:600}
    .tl-sub{display:block;font-size:9.5px;color:var(--c);font-weight:600;margin-top:1px}
    .cartbox{flex:1;display:flex;flex-direction:column;background:#fafaf8;padding:14px;overflow:auto;gap:10px}
    .cartbox[hidden]{display:none}
    .cart-top{display:flex;justify-content:space-between;align-items:center}
    .cart-top b{font-size:14px;color:#1c1e1c}
    .cart-back{background:none;border:1px solid #d4d2ca;border-radius:8px;padding:4px 9px;font:600 12px system-ui;cursor:pointer;color:#1c1e1c}
    .citem{background:#fff;border:1px solid #e5e3dc;border-radius:10px;padding:9px 10px;display:flex;justify-content:space-between;align-items:center;gap:8px}
    .citem-info b{display:block;font-size:12.5px;color:#1c1e1c}
    .citem-info small{font-size:11.5px;color:#62655f}
    .cqty{display:flex;align-items:center;gap:5px}
    .cqty button{width:22px;height:22px;border-radius:6px;border:1px solid #d4d2ca;background:#fff;cursor:pointer;font:600 13px/1 system-ui}
    .cqty span{font:600 12.5px system-ui;min-width:16px;text-align:center}
    .cart-ft{margin-top:auto;border-top:1px solid #e5e3dc;padding-top:10px;display:flex;justify-content:space-between;align-items:center}
    .cart-clr{background:none;border:0;color:#b42318;font:600 12px system-ui;cursor:pointer}
    .chips{display:flex;flex-wrap:wrap;gap:6px;padding:0 14px 8px;background:#fafaf8}
    .chips button{border:1px solid #ddd;background:#fff;border-radius:999px;padding:5px 10px;cursor:pointer;font:12px system-ui}
    form{display:flex;border-top:1px solid #eee}
    input{flex:1;border:0;padding:13px 14px;font:14px system-ui;outline:none}
    .send{border:0;background:none;color:var(--c);font:600 14px system-ui;padding:0 16px;cursor:pointer}
    .foot{font:11px system-ui;color:#999;text-align:center;padding:4px 0 6px}
  </style>
  <div class="panel" hidden role="dialog" aria-label="Customer support chat">
    <div class="hd">
      <div><b class="nm"></b><small>AI assistant · replies instantly</small></div>
      <div class="hd-act">
        <button type="button" class="cbtn" aria-label="Cart">🛒 <span class="ccnt">0</span></button>
        <button type="button" class="x" aria-label="Close">×</button>
      </div>
    </div>
    <div class="log"></div>
    <div class="cartbox" hidden></div>
    <div class="chips"></div>
    <form><input placeholder="Type your question…" maxlength="1000" aria-label="Type your question"><button class="send">Send</button></form>
    <div class="foot">AI assistant · may make mistakes</div>
  </div>
  <button class="fab">Chat with us</button>`;

  const $ = s => root.querySelector(s);
  const log = $(".log"), panel = $(".panel"), input = $("input"), chips = $(".chips");
  const cartbox = $(".cartbox"), form = $("form"), ccnt = $(".ccnt");

  const updateCartBadge = () => {
    ccnt.textContent = cart.reduce((sum, i) => sum + (i.qty || 1), 0);
  };

  const renderCart = () => {
    const t = I18N[lastLang] || I18N.en;
    cartbox.innerHTML = "";
    const top = document.createElement("div");
    top.className = "cart-top";
    const title = document.createElement("b");
    title.textContent = t.cartTitle;
    const back = document.createElement("button");
    back.type = "button";
    back.className = "cart-back";
    back.textContent = t.back;
    back.onclick = () => toggleCart(false);
    top.append(title, back);
    cartbox.appendChild(top);

    if (!cart.length) {
      const emp = document.createElement("div");
      emp.style.cssText = "color:#6e716a;font-size:13px;padding:24px 0;text-align:center";
      emp.textContent = t.cartEmpty;
      cartbox.appendChild(emp);
      return;
    }

    cart.forEach((item, idx) => {
      const row = document.createElement("div");
      row.className = "citem";
      const info = document.createElement("div");
      info.className = "citem-info";
      const nm = document.createElement("b");
      nm.textContent = item.name;
      const sm = document.createElement("small");
      sm.textContent = `${item.size ? item.size + " · " : ""}${fmtPrice(item.price_usd)}`;
      info.append(nm, sm);

      const qty = document.createElement("div");
      qty.className = "cqty";
      const minus = document.createElement("button");
      minus.type = "button";
      minus.textContent = "−";
      minus.onclick = () => {
        if (item.qty > 1) item.qty -= 1;
        else cart.splice(idx, 1);
        store.set("c", cart); updateCartBadge(); renderCart();
      };
      const num = document.createElement("span");
      num.textContent = String(item.qty);
      const plus = document.createElement("button");
      plus.type = "button";
      plus.textContent = "+";
      plus.onclick = () => {
        item.qty += 1;
        store.set("c", cart); updateCartBadge(); renderCart();
      };
      qty.append(minus, num, plus);
      row.append(info, qty);
      cartbox.appendChild(row);
    });

    const total = cart.reduce((s, i) => s + Number(i.price_usd || 0) * (i.qty || 1), 0);
    const ft = document.createElement("div");
    ft.className = "cart-ft";
    const clr = document.createElement("button");
    clr.type = "button";
    clr.className = "cart-clr";
    clr.textContent = t.clear;
    clr.onclick = () => { cart = []; store.set("c", cart); updateCartBadge(); renderCart(); };
    const tot = document.createElement("b");
    tot.textContent = `${t.total}: ${fmtPrice(total)}`;
    ft.append(clr, tot);
    cartbox.appendChild(ft);
  };

  const toggleCart = show => {
    const open = show === undefined ? cartbox.hidden : show;
    cartbox.hidden = !open;
    log.hidden = open;
    chips.hidden = open;
    form.hidden = open;
    if (open) renderCart();
  };

  const addToCart = (product, size) => {
    const chosen = size || (product.sizes_in_stock && product.sizes_in_stock[0]) || "One Size";
    const existing = cart.find(i => i.sku === product.sku && i.size === chosen);
    if (existing) existing.qty += 1;
    else cart.push({ sku: product.sku, name: product.name, price_usd: product.price_usd, size: chosen, qty: 1 });
    store.set("c", cart);
    updateCartBadge();
    window.dispatchEvent(new CustomEvent("destekbot:add-to-cart", {
      detail: {
        store_id: STORE,
        sku: product.sku,
        name: product.name,
        price_usd: product.price_usd,
        size: chosen,
        color: (product.colors && product.colors[0]) || null,
        qty: 1,
        cart: cart.map(i => ({ ...i })),
      },
    }));
  };

  const buildCards = (cards, lang) => {
    const t = I18N[lang] || I18N.en;
    const wrap = document.createElement("div");
    wrap.className = "cards";
    cards.forEach(p => {
      const card = document.createElement("div");
      card.className = "pcard";

      const img = document.createElement("img");
      img.className = "pimg";
      img.loading = "lazy";
      img.alt = p.name || "";
      img.src = safeImgUrl(p.image_url) || FALLBACK_SVG;
      img.onerror = () => { img.onerror = null; img.src = FALLBACK_SVG; };

      const body = document.createElement("div");
      body.className = "pbody";

      const name = document.createElement("div");
      name.className = "pname";
      name.textContent = p.name || "";

      const row = document.createElement("div");
      row.className = "prow";
      const price = document.createElement("span");
      price.className = "pprice";
      price.textContent = fmtPrice(p.price_usd);
      row.appendChild(price);

      const sizes = Array.isArray(p.sizes_in_stock) ? p.sizes_in_stock : [];
      let sel = null;
      if (sizes.length) {
        sel = document.createElement("select");
        sel.className = "psz";
        sel.setAttribute("aria-label", p.name + " size");
        sizes.forEach(s => {
          const o = document.createElement("option");
          o.value = s; o.textContent = s; sel.appendChild(o);
        });
        row.appendChild(sel);
      }

      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "padd";
      if (!sizes.length) {
        btn.disabled = true;
        btn.textContent = t.outOfStock;
      } else {
        btn.textContent = t.addToCart;
        btn.onclick = () => {
          addToCart(p, sel ? sel.value : sizes[0]);
          btn.textContent = t.added;
          setTimeout(() => { btn.textContent = t.addToCart; }, 1400);
        };
      }

      body.append(name, row, btn);
      card.append(img, body);
      wrap.appendChild(card);
    });
    return wrap;
  };

  const buildOrderTimeline = (order, lang) => {
    const t = I18N[lang] || I18N.en;
    const box = document.createElement("div");
    box.className = "otrack";

    const st = order.status || "processing";
    const hd = document.createElement("div");
    hd.className = "ohd";
    const title = document.createElement("b");
    title.textContent = `${t.orderLabel} #${order.order_number || ""}`;
    hd.appendChild(title);

    let badgeText = t.steps[1];
    let badgeCls = "obadge";
    if (st === "shipped") badgeText = t.steps[2];
    else if (st === "out_for_delivery") badgeText = `${t.steps[2]} · ${t.outForDelivery}`;
    else if (st === "delivered") badgeText = t.steps[3];
    else if (st === "cancelled") { badgeText = t.cancelled; badgeCls += " cancel"; }
    else if (st === "return_in_progress") { badgeText = t.returnInProgress; badgeCls += " warn"; }
    else if (st === "refunded") { badgeText = t.refunded; badgeCls += " warn"; }

    const badge = document.createElement("span");
    badge.className = badgeCls;
    badge.textContent = badgeText;
    hd.appendChild(badge);
    box.appendChild(hd);

    const metaParts = [];
    if (order.carrier && order.tracking_number) metaParts.push(`${order.carrier} · ${order.tracking_number}`);
    else if (order.carrier) metaParts.push(order.carrier);
    if (order.estimated_delivery && st !== "delivered" && st !== "cancelled") {
      metaParts.push(`${t.estDelivery}: ${order.estimated_delivery}`);
    }
    if (metaParts.length) {
      const meta = document.createElement("div");
      meta.className = "ometa";
      meta.textContent = metaParts.join(" · ");
      box.appendChild(meta);
    }

    const tl = document.createElement("div");
    tl.className = "tl";
    let doneUpTo = -1;
    let activeIdx = -1;
    if (st === "processing") { doneUpTo = 0; activeIdx = 1; }
    else if (st === "shipped" || st === "out_for_delivery") { doneUpTo = 1; activeIdx = 2; }
    else if (st === "delivered" || st === "return_in_progress" || st === "refunded") { doneUpTo = 3; }

    t.steps.forEach((label, idx) => {
      const step = document.createElement("div");
      step.className = "tl-step";
      let icon = String(idx + 1);
      if (st === "cancelled") {
        if (idx === 0) { step.classList.add("cancel"); icon = "×"; }
      } else if (idx <= doneUpTo) {
        step.classList.add("done"); icon = "✓";
      } else if (idx === activeIdx) {
        step.classList.add("active"); icon = "•";
      }
      const dot = document.createElement("div");
      dot.className = "tl-dot";
      dot.textContent = icon;
      const lbl = document.createElement("div");
      lbl.className = "tl-lbl";
      lbl.textContent = label;
      if (st === "out_for_delivery" && idx === 2) {
        const sub = document.createElement("span");
        sub.className = "tl-sub";
        sub.textContent = t.outForDelivery;
        lbl.appendChild(sub);
      }
      step.append(dot, lbl);
      tl.appendChild(step);
    });
    box.appendChild(tl);

    if (order.delayed) {
      const warn = document.createElement("div");
      warn.className = "owarn";
      warn.textContent = t.delayed;
      box.appendChild(warn);
    }
    return box;
  };

  const attachRich = (anchor, cards, order, lang) => {
    const hasCards = Array.isArray(cards) && cards.length > 0;
    const hasOrder = order && order.order_number;
    if (!hasCards && !hasOrder) return;
    const rich = document.createElement("div");
    rich.className = "rich";
    if (hasOrder) rich.appendChild(buildOrderTimeline(order, lang));
    if (hasCards) rich.appendChild(buildCards(cards, lang));
    anchor.insertAdjacentElement("afterend", rich);
    log.scrollTop = log.scrollHeight;
  };

  const add = (text, user, extra) => {
    const d = document.createElement("div");
    d.className = "m" + (user ? " u" : "");
    d.innerHTML = user ? esc(text) : render(text);
    log.appendChild(d);
    if (!user && extra) {
      attachRich(d, extra.cards, extra.order, extra.lang || guessLang(text));
    }
    log.scrollTop = log.scrollHeight;
    return d;
  };

  const paint = () => {
    host.style.setProperty("--c", cfg.brand_color);
    $(".nm").textContent = cfg.name;
    updateCartBadge();
    log.innerHTML = ""; add(cfg.greeting, false);
    history.forEach(h => add(h.text, h.role === "user", h));
    chips.innerHTML = "";
    if (!history.length) cfg.chips.forEach(c => {
      const b = document.createElement("button"); b.type = "button"; b.textContent = c;
      b.onclick = () => send(c); chips.appendChild(b);
    });
  };

  async function send(text) {
    text = text.trim(); if (!text) return;
    toggleCart(false);
    chips.innerHTML = ""; add(text, true); input.value = "";
    const wait = add("…", false);
    try {
      const apiHist = history.slice(-20).map(h => ({ role: h.role, text: h.text }));
      const r = await fetch(API + "/api/chat", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ store_id: STORE, message: text, session_id: sid, history: apiHist }),
      });
      const data = await r.json();
      const answer = data.reply || "Sorry, something went wrong. Please try again.";
      const lang = data.lang || guessLang(text + "\n" + answer);
      lastLang = lang;
      sid = data.session_id || sid;
      wait.innerHTML = render(answer);
      const cards = Array.isArray(data.cards) ? data.cards : [];
      const order = data.order || null;
      attachRich(wait, cards, order, lang);
      history.push(
        { role: "user", text: text.slice(0, 1000) },
        { role: "model", text: answer.slice(0, 2000), cards, order, lang }
      );
      store.set("h", history.slice(-40)); store.set("s", sid);
    } catch { wait.textContent = "Connection problem. Please try again."; }
  }

  $(".fab").onclick = () => { panel.hidden = !panel.hidden; if (!panel.hidden && cartbox.hidden) input.focus(); };
  $(".x").onclick = () => { panel.hidden = true; };
  $(".cbtn").onclick = () => toggleCart();
  form.onsubmit = e => { e.preventDefault(); send(input.value); };

  fetch(API + "/api/store/" + encodeURIComponent(STORE))
    .then(r => r.ok ? r.json() : null)
    .then(c => { if (c) cfg = { ...cfg, ...c, chips: (c.chips && c.chips.length) ? c.chips : cfg.chips }; paint(); })
    .catch(paint);
})();
