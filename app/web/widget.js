/* Website chat widget.
   <script src="https://YOUR-SERVER/widget.js" data-key="pk_live_..." async></script>
   Runs in a Shadow DOM, so it neither inherits nor changes the host site's styles. */
(() => {
  "use strict";
  const script = document.currentScript;
  const key = script?.dataset.key;
  if (!key || window.__saasChatWidget) return;
  window.__saasChatWidget = true;
  const base = new URL(script.src).origin + "/api/v1/widget";
  const ar = (script.dataset.lang || document.documentElement.lang || "ar").startsWith("ar");
  const T = ar
    ? { open: "افتح المحادثة", close: "إغلاق", send: "إرسال", ask: "اكتب سؤالك", hello: "أهلاً بيك! أقدر أساعدك في إيه؟", sources: "المصدر", error: "حصلت مشكلة. جرّب تاني.", busy: "المساعد مشغول. جرّب بعد دقيقة.", limit: "رسائل كتير. استنى دقيقة وجرّب تاني.", searching: "بدوّر على الإجابة…", waiting: "ثواني وهرد عليك…", loading: "ثواني وهرد عليك…", writing: "بكتب الرد…" }
    : { open: "Open chat", close: "Close", send: "Send", ask: "Type your question", hello: "Hello! How can I help you?", sources: "Source", error: "Something went wrong. Please try again.", busy: "The assistant is busy. Try again in a minute.", limit: "Too many messages. Wait a minute and try again.", searching: "Looking for the answer…", waiting: "One moment…", loading: "One moment…", writing: "Writing…" };

  const css = `
    :host { all: initial; }
    * { box-sizing: border-box; }
    .w { display: flex; flex-direction: column; position: fixed; bottom: 20px; right: 20px; z-index: 2147483000; font: 15px/1.6 "Segoe UI", Tahoma, system-ui, sans-serif; color: #0a1b3d; }
    button { font: inherit; cursor: pointer; border: 0; }
    :focus-visible { outline: 3px solid #2f7bff; outline-offset: 2px; }
    .fab { width: 56px; height: 56px; border-radius: 50%; background: var(--c); color: var(--on); display: grid; place-items: center; box-shadow: 0 4px 14px rgb(0 0 0 / .25); align-self: end; }
    .box { display: none; flex-direction: column; width: 370px; height: min(560px, calc(100vh - 110px)); background: #fff; border: 1px solid #d5e0f0; border-radius: 14px; overflow: hidden; margin-bottom: 12px; box-shadow: 0 10px 30px rgb(0 0 0 / .18); }
    .open .box { display: flex; }
    header { background: var(--c); color: var(--on); padding: 12px 16px; display: flex; justify-content: space-between; align-items: center; font-weight: 600; }
    header button { background: none; color: inherit; font-size: 22px; line-height: 1; padding: 4px 8px; }
    .log { flex: 1; overflow-y: auto; padding: 14px; display: flex; flex-direction: column; gap: 10px; background: #f3f8ff; }
    .m { max-width: 85%; padding: 9px 13px; border-radius: 12px; white-space: pre-wrap; overflow-wrap: anywhere; }
    .u { align-self: flex-start; background: var(--c); color: var(--on); }
    .a { align-self: flex-end; background: #fff; border: 1px solid #d5e0f0; }
    .s { font-size: 12px; color: #52678a; margin-top: 6px; }
    form { display: flex; gap: 8px; padding: 10px; border-top: 1px solid #d5e0f0; }
    input { flex: 1; min-width: 0; font: inherit; font-size: 16px; padding: 8px 12px; border: 1px solid #b9c8de; border-radius: 8px; background: #fff; color: inherit; }
    form button { background: var(--c); color: var(--on); border-radius: 8px; padding: 8px 14px; font-weight: 600; }
    form button:disabled { opacity: .55; }
    @media (max-width: 480px) { .open { inset: 0; } .open .box { width: 100%; height: 100%; margin: 0; border: 0; border-radius: 0; } .open .fab { display: none; } }`;

  const el = (tag, props = {}, ...kids) => {
    const n = Object.assign(document.createElement(tag), props);
    n.append(...kids);
    return n;
  };
  // White or dark text, whichever is readable on the company's colour.
  const readable = hex => {
    const [r, g, b] = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));
    return (r * 299 + g * 587 + b * 114) / 1000 > 150 ? "#0a1b3d" : "#ffffff";
  };
  // "[1]" points at a source list that visitors do not get.
  const clean = text => text.replace(/\s*\[\d+(?:\s*,\s*\d+)*\]/g, "");
  const icon = () => {
    const ns = "http://www.w3.org/2000/svg", s = document.createElementNS(ns, "svg"), p = document.createElementNS(ns, "path");
    for (const [k, v] of Object.entries({ viewBox: "0 0 24 24", width: 26, height: 26, "aria-hidden": "true" })) s.setAttribute(k, v);
    p.setAttribute("fill", "currentColor");
    p.setAttribute("d", "M4 3h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H9l-5 4v-4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z");
    s.append(p);
    return s;
  };

  let token = null, expires = 0, conversation = null, busy = false;

  async function session() {
    if (token && Date.now() < expires) return token;
    const r = await fetch(`${base}/${encodeURIComponent(key)}/session`, { method: "POST" });
    if (!r.ok) throw r.status;
    const d = await r.json();
    token = d.token; conversation = null;
    expires = Date.now() + (d.expires_in - 60) * 1000;
    return token;
  }

  async function ask(question, on, retry = true) {
    const auth = await session();
    const r = await fetch(`${base}/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${auth}` },
      body: JSON.stringify({ question, conversation_id: conversation }),
    });
    if ((r.status === 401 || r.status === 404) && retry) { token = null; return ask(question, on, false); }
    if (!r.ok) throw r.status;
    const reader = r.body.getReader(), decoder = new TextDecoder();
    let buffer = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) return;
      buffer += decoder.decode(value, { stream: true });
      let end;
      while ((end = buffer.indexOf("\n\n")) >= 0) {
        const block = buffer.slice(0, end);
        buffer = buffer.slice(end + 2);
        const event = /^event: (.*)$/m.exec(block)?.[1], data = /^data: (.*)$/m.exec(block)?.[1];
        if (event && data) on(event, JSON.parse(data));
      }
    }
  }

  function build(config) {
    const host = el("div"), shadow = host.attachShadow({ mode: "closed" });
    try {  // not blocked by a strict CSP on the host site
      const sheet = new CSSStyleSheet();
      sheet.replaceSync(css);
      shadow.adoptedStyleSheets = [sheet];
    } catch { shadow.append(el("style", { textContent: css })); }

    const log = el("div", { className: "log" });
    log.setAttribute("aria-live", "polite");
    const add = (cls, text) => {
      const m = el("div", { className: `m ${cls}`, textContent: text, dir: "auto" });
      log.append(m);
      log.scrollTop = log.scrollHeight;
      return m;
    };
    const input = el("input", { placeholder: T.ask, maxLength: 2000, dir: "auto", autocomplete: "off" });
    input.setAttribute("aria-label", T.ask);
    const send = el("button", { textContent: T.send });
    const form = el("form", {}, input, send);
    const x = el("button", { type: "button", textContent: "×" });
    x.setAttribute("aria-label", T.close);
    const box = el("div", { className: "box" }, el("header", {}, el("span", { textContent: config.title }), x), log, form);
    box.dir = ar ? "rtl" : "ltr";
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-label", config.title);
    const fab = el("button", { className: "fab", type: "button" }, icon());
    fab.setAttribute("aria-label", T.open);
    fab.setAttribute("aria-expanded", "false");
    const wrap = el("div", { className: "w", dir: "ltr" }, box, fab);
    wrap.style.setProperty("--c", config.color);
    wrap.style.setProperty("--on", readable(config.color));

    const toggle = open => {
      wrap.classList.toggle("open", open);
      fab.setAttribute("aria-expanded", String(open));
      (open ? input : fab).focus();
    };
    fab.onclick = () => toggle(!wrap.classList.contains("open"));
    x.onclick = () => toggle(false);
    box.onkeydown = e => { if (e.key === "Escape") toggle(false); };

    form.onsubmit = async e => {
      e.preventDefault();
      const question = input.value.trim();
      if (!question || busy) return;
      busy = send.disabled = true;
      input.value = "";
      add("u", question);
      const reply = add("a", "…");
      let text = "";
      try {
        await ask(question, (event, d) => {
          if (event === "status") reply.textContent = T[d.stage] || "…";
          if (event === "token") { text += d.text; reply.textContent = clean(text); }
          if (event === "error") throw d.code;
          if (event === "done") {
            conversation = d.conversation_id;
            reply.textContent = clean(d.answer);
            if (d.sources.length) {
              const names = [...new Set(d.sources.map(s => s.filename + (s.page ? ` (${s.page})` : "")))];
              reply.append(el("div", { className: "s", textContent: `${T.sources}: ${names.join("، ")}` }));
            }
          }
          log.scrollTop = log.scrollHeight;
        });
      } catch (err) {
        reply.textContent = err === "busy" ? T.busy : err === 429 ? T.limit : T.error;
      }
      busy = send.disabled = false;
      input.focus();
    };

    add("a", config.welcome_message || T.hello);
    shadow.append(wrap);
    document.body.append(host);
  }

  const load = () => fetch(`${base}/${encodeURIComponent(key)}/config`)
    .then(r => (r.ok ? r.json() : Promise.reject(r.status)))
    .then(build)
    .catch(e => console.warn("Chat widget could not load:", e));
  document.body ? load() : addEventListener("DOMContentLoaded", load);
})();
