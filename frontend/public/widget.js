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
    ? { good: "مفيد", bad: "غير مفيد", thanks: "شكراً لك.", human: "تواصل مع موظف", name: "الاسم", contact: "الهاتف أو البريد", sendLead: "أرسل", leadIntro: "اترك بياناتك وسيتواصل معك الفريق.", leadDone: "وصلنا طلبك، وسيتواصل معك الفريق.", fresh: "محادثة جديدة", open: "افتح المحادثة", close: "إغلاق", send: "إرسال", ask: "اكتب سؤالك", hello: "أهلاً بيك! أقدر أساعدك في إيه؟", sources: "المصدر", error: "حصلت مشكلة. جرّب تاني.", busy: "المساعد مشغول. جرّب بعد دقيقة.", limit: "رسائل كتير. استنى دقيقة وجرّب تاني.", searching: "بدوّر على الإجابة…", waiting: "ثواني وهرد عليك…", loading: "ثواني وهرد عليك…", writing: "بكتب الرد…" }
    : { good: "Helpful", bad: "Not helpful", thanks: "Thank you.", human: "Talk to a person", name: "Name", contact: "Phone or email", sendLead: "Send", leadIntro: "Leave your details and the team will contact you.", leadDone: "We received your request. The team will contact you.", fresh: "New chat", open: "Open chat", close: "Close", send: "Send", ask: "Type your question", hello: "Hello! How can I help you?", sources: "Source", error: "Something went wrong. Please try again.", busy: "The assistant is busy. Try again in a minute.", limit: "Too many messages. Wait a minute and try again.", searching: "Looking for the answer…", waiting: "One moment…", loading: "One moment…", writing: "Writing…" };

  const css = `
    :host { all: initial; }
    * { box-sizing: border-box; }
    .w { display: flex; flex-direction: column; position: fixed; bottom: 20px; right: 20px; z-index: 2147483000; font: 15px/1.6 "Segoe UI", Tahoma, system-ui, sans-serif; color: #0a1b3d; }
    button { font: inherit; cursor: pointer; border: 0; }
    :focus-visible { outline: 3px solid #2f7bff; outline-offset: 2px; }
    .fab { width: 56px; height: 56px; border-radius: 50%; background: var(--c); color: var(--on); display: grid; place-items: center; box-shadow: 0 4px 14px rgb(0 0 0 / .25); align-self: end; }
    .box { display: none; animation: in .25s cubic-bezier(.2,.75,.25,1); transform-origin: bottom right; flex-direction: column; width: 370px; height: min(560px, calc(100vh - 110px)); background: #fff; border: 1px solid #d5e0f0; border-radius: 14px; overflow: hidden; margin-bottom: 12px; box-shadow: 0 10px 30px rgb(0 0 0 / .18); }
    .open .box { display: flex; }
    header { background: var(--c); color: var(--on); padding: 12px 16px; display: flex; justify-content: space-between; align-items: center; font-weight: 600; }
    header button { background: none; color: inherit; font-size: 22px; line-height: 1; padding: 4px 8px; }
    header span { flex: 1; } header .human { font-size: 13px; border: 1px solid; border-radius: 8px; padding: 4px 10px; line-height: 1.5; }
    .log { flex: 1; overflow-y: auto; padding: 14px; display: flex; flex-direction: column; gap: 10px; background: #f3f8ff; }
    .m { max-width: 85%; padding: 9px 13px; border-radius: 12px; white-space: pre-wrap; overflow-wrap: anywhere; }
    .u { align-self: flex-start; background: var(--c); color: var(--on); }
    .a { align-self: flex-end; background: #fff; border: 1px solid #d5e0f0; }
    .s { font-size: 12px; color: #52678a; margin-top: 6px; }
    .m { animation: in .25s cubic-bezier(.2,.75,.25,1); }
    @keyframes in { from { opacity: 0; transform: translateY(12px) scale(.98); } }
    .fab { transition: transform .2s; } .fab:hover { transform: scale(1.06); }
    .chips { display: flex; flex-wrap: wrap; gap: 7px; align-self: stretch; }
    .chips button, .tools button { background: #fff; color: inherit; border: 1px solid #b9c8de; border-radius: 10px; padding: 6px 12px; font-size: 14px; text-align: start; }
    .chips button:hover, .tools button:hover { border-color: var(--c); }
    .tools { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; align-items: center; } .tools button { padding: 2px 10px; font-size: 13px; }
    .lead { display: grid; gap: 8px; border: 1px solid #d5e0f0; border-radius: 12px; background: #fff; padding: 12px; align-self: stretch; }
    .lead p { margin: 0; } .lead input { width: 100%; }
    .dots { display: inline-flex; gap: 4px; margin-inline-start: 8px; } .dots i { width: 6px; height: 6px; border-radius: 50%; background: var(--c); animation: beat 1s infinite; } .dots i:nth-child(2) { animation-delay: .15s; } .dots i:nth-child(3) { animation-delay: .3s; }
    @keyframes beat { 0%, 60%, 100% { opacity: .25; } 30% { opacity: 1; } }
    @media (prefers-reduced-motion: reduce) { * { animation: none !important; transition: none !important; } }
    .bar { display: flex; gap: 8px; padding: 10px; border-top: 1px solid #d5e0f0; }
    input { flex: 1; min-width: 0; font: inherit; font-size: 16px; padding: 8px 12px; border: 1px solid #b9c8de; border-radius: 8px; background: #fff; color: inherit; }
    .bar button, .lead button { background: var(--c); color: var(--on); border-radius: 8px; padding: 8px 14px; font-weight: 600; }
    .bar button:disabled, .lead button:disabled { opacity: .55; }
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
  // The chat survives moving between the site's pages, in this browser tab only.
  let history = [];
  const memory = `saedni:${key}`;
  const save = () => {
    try { sessionStorage.setItem(memory, JSON.stringify({ token, expires, conversation, history: history.slice(-30) })); } catch { /* storage blocked */ }
  };
  try {
    const old = JSON.parse(sessionStorage.getItem(memory));
    if (old && Date.now() < old.expires) ({ token, expires, conversation, history } = old);
  } catch { /* nothing saved */ }

  const post = async (path, body) => {
    const r = await fetch(`${base}/${path}`, {
      method: "POST", headers: { "Content-Type": "application/json", Authorization: `Bearer ${await session()}` }, body: JSON.stringify(body),
    });
    if (!r.ok) throw r.status;
  };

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
    const form = el("form", { className: "bar" }, input, send);
    const x = el("button", { type: "button", textContent: "×" });
    x.setAttribute("aria-label", T.close);
    const human = el("button", { type: "button", className: "human", textContent: T.human });
    const box = el("div", { className: "box" }, el("header", {}, el("span", { textContent: config.title }), human, x), log, form);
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

    const wait = label => el("span", {}, label, el("span", { className: "dots" }, el("i"), el("i"), el("i")));

    function lead(question) {
      const name = el("input", { placeholder: T.name, required: true, minLength: 2, maxLength: 120, autocomplete: "name", dir: "auto" });
      const contact = el("input", { placeholder: T.contact, required: true, minLength: 5, maxLength: 200, autocomplete: "tel", dir: "auto" });
      name.setAttribute("aria-label", T.name); contact.setAttribute("aria-label", T.contact);
      const go = el("button", { textContent: T.sendLead });
      const box = el("form", { className: "lead m" }, el("p", { textContent: T.leadIntro }), name, contact, go);
      box.onsubmit = async e => {
        e.preventDefault();
        go.disabled = true;
        try {
          await post("lead", { name: name.value, contact: contact.value, note: question || "", conversation_id: conversation });
          box.replaceWith(el("div", { className: "m a", textContent: T.leadDone }));
          history.push(["a", T.leadDone]); save();
        } catch (err) {
          go.disabled = false;
          box.querySelector("p").textContent = err === 429 ? T.limit : T.error;
        }
      };
      log.append(box);
      log.scrollTop = log.scrollHeight;
      name.focus();
    }

    async function submit(question) {
      if (!question || busy) return;
      busy = send.disabled = true;
      shadow.querySelector(".chips")?.remove();
      add("u", question);
      const reply = add("a", "");
      reply.append(wait(""));
      let text = "", missed = false;
      try {
        await ask(question, (event, d) => {
          if (event === "status") reply.replaceChildren(wait(T[d.stage] || ""));
          if (event === "token") { text += d.text; reply.textContent = clean(text); }
          if (event === "error") throw d.code;
          if (event === "done") {
            conversation = d.conversation_id;
            reply.textContent = clean(d.answer);
            missed = d.no_answer;
            if (d.sources.length) {
              const names = [...new Set(d.sources.map(s => s.filename + (s.page ? ` (${s.page})` : "")))];
              reply.append(el("div", { className: "s", textContent: `${T.sources}: ${names.join("، ")}` }));
            }
            const tools = el("div", { className: "tools" });
            const rate = value => async () => {
              tools.textContent = T.thanks;
              try { await post("feedback", { message_id: d.message_id, value }); } catch { /* not worth interrupting */ }
            };
            if (d.message_id && !missed) tools.append(
              el("button", { type: "button", textContent: T.good, onclick: rate(1) }),
              el("button", { type: "button", textContent: T.bad, onclick: rate(-1) }));
            reply.append(tools);
            history.push(["u", question], ["a", clean(d.answer)]); save();
          }
          log.scrollTop = log.scrollHeight;
        });
      } catch (err) {
        reply.textContent = err === "busy" ? T.busy : err === 429 ? T.limit : T.error;
      }
      busy = send.disabled = false;
      if (missed && config.collect_leads) lead(question); else input.focus();
    }
    form.onsubmit = e => { e.preventDefault(); const q = input.value.trim(); if (!busy) input.value = ""; submit(q); };

    add("a", config.welcome_message || T.hello);
    for (const [who, text] of history) add(who, text);
    if (!history.length && config.starters?.length) {
      log.append(el("div", { className: "chips" }, ...config.starters.map(q =>
        el("button", { type: "button", textContent: q, dir: "auto", onclick: () => submit(q) }))));
    }
    if (config.collect_leads) {
      human.onclick = () => { if (!shadow.querySelector(".lead")) lead(""); };
    } else human.remove();
    shadow.append(wrap);
    document.body.append(host);
  }

  const load = () => fetch(`${base}/${encodeURIComponent(key)}/config`)
    .then(r => (r.ok ? r.json() : Promise.reject(r.status)))
    .then(build)
    .catch(e => console.warn("Chat widget could not load:", e));
  document.body ? load() : addEventListener("DOMContentLoaded", load);
})();
