"use strict";
// Dashboard. No framework and no build step. Every value from the server is written with
// textContent (see h()), never as HTML, so document or chat text cannot inject markup.

const API = "/api/v1";
const root = document.getElementById("root");
let me = null, tenant = null, refresh = 0;

const store = {
  get token() { try { return sessionStorage.getItem("token"); } catch { return this._t; } },
  set token(v) {
    this._t = v;
    try { v ? sessionStorage.setItem("token", v) : sessionStorage.removeItem("token"); } catch { /* private mode */ }
  },
};

function h(tag, props, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (k === "class") node.className = v;
    else if (k in node && typeof v !== "string") node[k] = v;
    else node.setAttribute(k, v === true ? "" : v);
  }
  node.append(...children.flat().filter(c => c != null && c !== false));
  return node;
}

function toast(text) {
  const box = document.getElementById("toast");
  box.textContent = text;
  box.classList.add("on");
  clearTimeout(toast.t);
  toast.t = setTimeout(() => box.classList.remove("on"), 4000);
}

const ERRORS = {
  "Invalid credentials": "بيانات الدخول مش صحيحة.",
  "Tenant slug already exists": "كود الشركة ده مستخدم، اختار كود تاني.",
  "Too many requests, please try again later": "محاولات كتير. استنى شوية وجرّب تاني.",
  "The monthly message limit has been reached": "وصلت لحد الرسائل الشهري.",
  "Your plan's document limit has been reached": "وصلت للحد الأقصى لعدد الملفات.",
  "Your plan's storage limit has been reached": "مساحة التخزين المتاحة خلصت.",
  "The assistant is busy, please try again in a minute": "المساعد مشغول. جرّب بعد دقيقة.",
  "The assistant is temporarily unavailable, please try again": "المساعد مش متاح دلوقتي. جرّب تاني بعد شوية.",
  "The current password is wrong": "كلمة المرور الحالية مش صحيحة.",
  "The webhook address points to a private network": "العنوان ده على شبكة داخلية ومش مسموح بيه.",
  "The webhook URL must start with https://": "الرابط لازم يبدأ بـ https://",
  "The webhook host name could not be resolved": "الدومين ده مش موجود. راجع الرابط.",
};

function explain(detail) {
  if (Array.isArray(detail)) return "راجع البيانات: " + detail.map(d => `${d.loc.at(-1)}: ${d.msg}`).join("، ");
  return ERRORS[detail] || detail || "حصل خطأ غير متوقع.";
}

async function request(method, path, body) {
  const headers = {};
  if (store.token) headers.Authorization = `Bearer ${store.token}`;
  if (body && !(body instanceof FormData)) { headers["Content-Type"] = "application/json"; body = JSON.stringify(body); }
  let res;
  try { res = await fetch(API + path, { method, headers, body }); }
  catch { throw new Error("مفيش اتصال بالسيرفر."); }
  if (res.status === 401 && store.token) { signOut(); throw new Error("الجلسة انتهت. سجّل دخول تاني."); }
  if (!res.ok) throw new Error(explain((await res.json().catch(() => ({}))).detail));
  return res;
}
const api = async (...a) => (await request(...a)).json();

async function streamChat(path, body, on) {
  const res = await request("POST", path, body);
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    let end;
    while ((end = buffer.indexOf("\n\n")) >= 0) {
      const block = buffer.slice(0, end);
      buffer = buffer.slice(end + 2);
      const event = /^event: (.*)$/m.exec(block)?.[1], data = /^data: (.*)$/m.exec(block)?.[1];
      if (event && data) on(event, JSON.parse(data));
    }
  }
}

const guard = fn => async (...a) => { try { return await fn(...a); } catch (e) { toast(e.message); } };
const num = n => Number(n).toLocaleString("ar-EG");
const when = d => d ? new Date(/[Z+]/.test(d.slice(10)) ? d : d + "Z").toLocaleString("ar-EG", { dateStyle: "medium", timeStyle: "short" }) : "—";
const size = b => b > 1048576 ? `${num((b / 1048576).toFixed(1))} م.ب` : `${num(Math.ceil(b / 1024))} ك.ب`;
const isAdmin = () => me.role !== "member";
const field = (label, input, hint) => h("label", null, h("span", null, label), input, hint && h("small", null, hint));
const values = form => Object.fromEntries(new FormData(form));

function submit(fn) {
  return async e => {
    e.preventDefault();
    const button = e.target.querySelector("button.primary");
    if (button) button.disabled = true;
    try { await fn(values(e.target), e.target); } catch (err) { toast(err.message); }
    finally { if (button) button.disabled = false; }
  };
}

function modal(title, ...content) {
  const d = h("dialog", { onclose: () => d.remove() }, h("h2", null, title), ...content);
  document.body.append(d);
  d.showModal();
  return d;
}
const closer = (text = "إلغاء") => h("button", { type: "button", onclick: e => e.target.closest("dialog").close() }, text);

function confirmBox(title, text, action, run) {
  const d = modal(title, h("p", null, text), h("div", { class: "row" },
    h("button", { class: "danger", onclick: guard(async () => { await run(); d.close(); }) }, action), closer()));
}

function copyBlock(text) {
  return h("div", null, h("pre", null, text), h("button", {
    type: "button",
    onclick: async () => {
      try { await navigator.clipboard.writeText(text); toast("اتنسخ."); }
      catch { toast("النسخ مش متاح هنا. حدّد النص وانسخه."); }
    },
  }, "نسخ"));
}

function table(heads, rows, empty) {
  if (!rows.length) return h("div", { class: "empty" }, empty);
  return h("div", { class: "scroll" }, h("table", null,
    h("thead", null, h("tr", null, heads.map(t => h("th", { scope: "col" }, t)))),
    h("tbody", null, rows.map(cells => h("tr", null, cells.map((c, i) => h("td", { class: i ? null : "wrap" }, c)))))));
}
const head = (title, sub, ...actions) => h("div", { class: "head" },
  h("div", null, h("h1", null, title), sub && h("div", { class: "muted" }, sub)), h("div", { class: "row" }, actions));

// ------------------------------------------------------------------ sign in

function signOut() { store.token = null; me = null; clearInterval(refresh); authPage(); }

async function authPage(register = false) {
  const options = await api("GET", "/auth/options").catch(() => ({}));
  const login = submit(async v => { store.token = (await api("POST", "/auth/login", v)).access_token; await start(); });
  const signup = submit(async v => {
    await api("POST", "/auth/register", v);
    const { tenant_slug, email, password } = v;
    store.token = (await api("POST", "/auth/login", { tenant_slug, email, password })).access_token;
    await start();
  });
  root.replaceChildren(h("div", { class: "gate" }, h("form", { onsubmit: register ? signup : login },
    h("h1", null, register ? "حساب جديد لشركتك" : "تسجيل الدخول"),
    h("p", { class: "muted" }, options.app_name || ""),
    register && field("اسم الشركة", h("input", { name: "company_name", required: true, minlength: "2" })),
    field("كود الشركة", h("input", { name: "tenant_slug", required: true, class: "ltr", pattern: "[a-z0-9]+(-[a-z0-9]+)*", minlength: "3", autocomplete: "organization" }),
      register && "حروف إنجليزي صغيرة وأرقام و - فقط. هتستخدمه في كل تسجيل دخول."),
    register && field("اسمك", h("input", { name: "owner_name", required: true, minlength: "2", autocomplete: "name" })),
    field("البريد الإلكتروني", h("input", { name: "email", type: "email", required: true, class: "ltr", autocomplete: "email" })),
    field("كلمة المرور", h("input", { name: "password", type: "password", required: true, class: "ltr", minlength: register ? "10" : null, autocomplete: register ? "new-password" : "current-password" }), register && "10 حروف على الأقل."),
    h("button", { class: "primary" }, register ? "إنشاء الحساب" : "دخول"),
    options.registration_open && h("p", null, h("button", { type: "button", class: "link", onclick: () => authPage(!register) },
      register ? "عندي حساب" : "إنشاء حساب لشركة جديدة")))));
}

// ------------------------------------------------------------------ pages

const DOC = { uploaded: ["مرفوع", ""], queued: ["في الانتظار", "wait"], processing: ["بيتقري", "wait"], indexed: ["جاهز", "ok"], failed: ["فشل", "no"] };
const CHANNEL = { widget: "الموقع", api: "API", dashboard: "لوحة التحكم" };
const SCOPE = { chat: "المحادثة", "documents:read": "قراءة الملفات", "documents:write": "إضافة وحذف الملفات" };
const EVENT = { "document.indexed": "ملف بقى جاهز", "document.failed": "ملف فشل", "question.unanswered": "سؤال من غير إجابة" };

async function overviewPage() {
  const [o, ai] = await Promise.all([api("GET", "/insights/overview"), api("GET", "/ai/health")]);
  const stat = (label, value, max, note) => h("div", { class: "stat" }, h("span", { class: "muted" }, label), h("b", null, value),
    max && h("progress", { value: max[0], max: max[1], "aria-label": label }), h("div", { class: "small muted" }, note));
  const missing = [ai.llm_model, ai.embedding_model].filter(m => !m.installed).map(m => m.name).join(" و ");
  return [
    head("نظرة عامة", tenant.name),
    !ai.ready && h("div", { class: "notice bad" }, `المساعد مش هيقدر يرد: Ollama واقف أو الموديل مش متحمّل (${missing}).`),
    !o.documents && h("div", { class: "notice" }, "ابدأ برفع أول ملف من صفحة الملفات. المساعد بيرد من ملفاتك بس."),
    h("div", { class: "stats" },
      stat("رسائل الشهر", num(o.messages_this_month), [o.messages_this_month, o.monthly_messages], `من ${num(o.monthly_messages)}`),
      stat("الملفات", num(o.documents), [o.documents, o.max_documents], `من ${num(o.max_documents)}`),
      stat("التخزين", size(o.storage_bytes), [o.storage_bytes, o.max_storage_mb * 1048576], `من ${num(o.max_storage_mb)} م.ب`),
      stat("متوسط وقت الرد", o.average_answer_ms ? `${num((o.average_answer_ms / 1000).toFixed(1))} ث` : "—", null, "آخر 30 يوم، من غير الردود الفورية"),
      stat("أسئلة من غير إجابة", num(o.unanswered_30d), null, "آخر 30 يوم"),
      stat("التقييم", `${num(o.feedback_up)} / ${num(o.feedback_down)}`, null, "مفيد / غير مفيد")),
    h("div", { class: "panel" }, h("h2", null, "سرعة الموديل على السيرفر"),
      h("p", { class: "muted" }, "بيشغّل سؤال صغير حقيقي ويقيس الوقت. أول مرة أبطأ لأن الموديل بيتحمّل في الذاكرة."),
      h("button", { onclick: guard(async e => {
        const b = e.target; b.disabled = true; b.textContent = "بيقيس…";
        try {
          const r = await api("POST", "/ai/selftest");
          b.after(h("p", null, `الفهرسة: ${num(r.embedding.latency_ms)} مللي ثانية. الرد: ${num(r.llm.latency_ms)} مللي ثانية (${r.llm.model}).`));
        } finally { b.disabled = false; b.textContent = "قيس السرعة"; }
      }) }, "قيس السرعة")),
  ];
}

async function documentsPage() {
  const docs = await api("GET", "/documents?limit=200");
  if (docs.some(d => ["queued", "processing"].includes(d.status))) {
    refresh = setInterval(() => { if (!document.querySelector("dialog")) go("documents", true); }, 4000);
  }
  const picker = h("input", { type: "file", multiple: true, hidden: true, accept: ".pdf,.docx,.txt,.md,.csv,.xlsx", onchange: async e => {
    let sent = 0;
    for (const file of e.target.files) {
      const form = new FormData(); form.append("file", file);
      try { await api("POST", "/documents", form); sent++; } catch (err) { toast(`${file.name}: ${err.message}`); }
    }
    if (sent) toast(sent === 1 ? "الملف اترفع وبيتقري دلوقتي." : `${num(sent)} ملفات اترفعت وبتتقري دلوقتي.`);
    go("documents");
  } });
  return [
    head("الملفات", "المعلومات اللي المساعد بيرد منها: PDF, Word, Excel, CSV, TXT, Markdown.", isAdmin() && h("button", { class: "primary", onclick: () => picker.click() }, "رفع ملفات"), picker),
    h("div", { class: "panel" }, table(["الملف", "الحالة", "الحجم", "الأجزاء", "اتضاف", ""], docs.map(d => [
      h("div", null, d.original_filename, d.error_message && h("div", { class: "small muted" }, d.error_message)),
      h("span", { class: `tag ${DOC[d.status][1]}` }, DOC[d.status][0]), size(d.size_bytes), num(d.chunk_count), when(d.created_at),
      isAdmin() && h("div", { class: "row" },
        h("button", { class: "link", onclick: guard(async () => { await api("POST", `/documents/${d.id}/process`); go("documents"); }) }, "إعادة قراءة"),
        h("button", { class: "link danger", onclick: () => confirmBox("حذف الملف؟", `"${d.original_filename}" هيتمسح والمساعد مش هيرد منه تاني.`, "حذف الملف",
          async () => { await api("DELETE", `/documents/${d.id}`); go("documents"); }) }, "حذف")),
    ]), "مفيش ملفات لسه.")),
  ];
}

function bubble(m) {
  const cited = (m.sources || []).filter(s => s.cited);
  const sources = cited.length ? cited : (m.sources || []);
  return h("div", { class: `msg ${m.role}`, dir: "auto" }, m.content,
    m.role === "assistant" && sources.length > 0 && h("footer", null, h("details", null, h("summary", null, `المصادر (${num(sources.length)})`),
      sources.map(s => h("p", { dir: "auto" }, h("b", null, `[${s.index}] ${s.filename}${s.page ? ` — ص ${s.page}` : ""}`), h("br"), s.snippet)))));
}

async function chatPage() {
  let conversation = null, busy = false;
  const log = h("div", { class: "log", "aria-live": "polite" }, h("div", { class: "empty" }, "اسأل سؤال زي ما عميلك هيسأله، وشوف الرد والمصدر."));
  const input = h("textarea", { name: "q", placeholder: "اكتب سؤالك", "aria-label": "السؤال", maxlength: "2000", required: true, dir: "auto",
    onkeydown: e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); } } });
  const send = h("button", { class: "primary" }, "إرسال");
  const STAGE = { searching: "بيدوّر في الملفات…", waiting: "في الانتظار…", writing: "بيقرا وبيكتب الرد…" };
  const form = h("form", { class: "ask", onsubmit: async e => {
    e.preventDefault();
    const question = input.value.trim();
    if (!question || busy) return;
    busy = send.disabled = true; input.value = "";
    if (!conversation) log.querySelector(".empty")?.remove();
    const reply = h("div", { class: "msg assistant", dir: "auto" }, "…");
    log.append(bubble({ role: "user", content: question }), reply);
    let text = "";
    const bottom = () => { log.scrollTop = log.scrollHeight; };
    bottom();
    try {
      await streamChat("/chat/stream", { question, conversation_id: conversation }, (event, d) => {
        if (event === "status") reply.textContent = STAGE[d.stage];
        if (event === "token") { text += d.text; reply.textContent = text; }
        if (event === "error") throw new Error(explain(d.detail));
        if (event === "done") {
          conversation = d.conversation_id;
          const final = bubble({ role: "assistant", content: d.answer, sources: d.sources });
          const rate = value => guard(async ev => { await api("POST", `/chat/messages/${d.message_id}/feedback`, { value }); ev.target.parentNode.textContent = "شكراً على التقييم."; });
          final.append(h("footer", null, `${num((d.latency_ms / 1000).toFixed(1))} ث${d.cached ? "، رد محفوظ" : ""} `,
            h("span", null, h("button", { class: "link", onclick: rate(1) }, "مفيد"), h("button", { class: "link", onclick: rate(-1) }, "مش مفيد"))));
          reply.replaceWith(final);
        }
        bottom();
      });
    } catch (err) { reply.textContent = err.message; }
    busy = send.disabled = false; input.focus();
  } }, input, send);
  return [head("تجربة المساعد", "", h("button", { onclick: () => go("chat") }, "محادثة جديدة")), h("div", { class: "panel chat" }, log, form)];
}

async function customersPage() {
  const [rows, gaps] = await Promise.all([api("GET", "/insights/conversations"), api("GET", "/insights/unanswered")]);
  const open = guard(async c => {
    const messages = await api("GET", `/insights/conversations/${c.id}/messages`);
    modal(c.title, h("div", { class: "log" }, messages.map(bubble)), closer("إغلاق"));
  });
  return [
    head("محادثات العملاء", "المحادثات اللي جاية من الموقع ومن الـ API."),
    h("div", { class: "panel" }, h("h2", null, "أسئلة المساعد ملقاش ليها إجابة"), h("p", { class: "muted" }, "ارفع ملف فيه إجاباتها وهيرد عليها بعد كده."),
      table(["السؤال", "من", "الوقت"], gaps.map(g => [g.question, CHANNEL[g.channel], when(g.asked_at)]), "مفيش أسئلة من غير إجابة.")),
    h("div", { class: "panel" }, h("h2", null, "كل المحادثات"),
      table(["أول سؤال", "من", "العميل", "آخر رسالة", ""], rows.map(c => [c.title, CHANNEL[c.channel], h("span", { class: "ltr small" }, (c.external_user_id || "—").slice(0, 12)), when(c.updated_at),
        h("button", { class: "link", onclick: () => open(c) }, "عرض")]), "لسه مفيش محادثات. ركّب الويدجت على موقعك من صفحة الربط.")),
  ];
}

function widgetForm(w) {
  const d = modal(w ? "تعديل الويدجت" : "ويدجت جديد", h("form", { onsubmit: submit(async v => {
    const body = { name: v.name, title: v.title, color: v.color, show_sources: !!v.show_sources, is_active: !!v.is_active,
      allowed_origins: v.origins.split(/\s+/).filter(Boolean) };
    await api(w ? "PUT" : "POST", w ? `/widgets/${w.id}` : "/widgets", body);
    d.close(); go("connect");
  }) },
    field("اسم داخلي", h("input", { name: "name", required: true, minlength: "2", value: w?.name || "الموقع الرئيسي" })),
    field("العنوان اللي العميل بيشوفه", h("input", { name: "title", required: true, value: w?.title || "خدمة العملاء" })),
    field("المواقع المسموح لها", h("textarea", { name: "origins", class: "ltr", placeholder: "https://www.example.com" }, (w?.allowed_origins || []).join("\n")), "موقع في كل سطر بالشكل ده: https://www.example.com. أي موقع تاني هيترفض."),
    field("اللون", h("input", { name: "color", type: "color", value: w?.color || "#0f6b4f" })),
    h("label", { class: "check" }, h("input", { type: "checkbox", name: "show_sources", checked: w ? w.show_sources : false }), "إظهار أسماء الملفات للعميل كمصدر"),
    h("label", { class: "check" }, h("input", { type: "checkbox", name: "is_active", checked: w ? w.is_active : true }), "شغّال"),
    h("div", { class: "row" }, h("button", { class: "primary" }, "حفظ"), closer())));
}

function keyForm() {
  const d = modal("مفتاح API جديد", h("form", { onsubmit: submit(async (v, form) => {
    const scopes = [...form.querySelectorAll("[name=scope]:checked")].map(i => i.value);
    if (!scopes.length) throw new Error("اختار صلاحية واحدة على الأقل.");
    const r = await api("POST", "/api-keys", { name: v.name, scopes, expires_in_days: v.days ? Number(v.days) : null });
    d.close(); await go("connect");
    modal("انسخ المفتاح دلوقتي", h("p", null, "مش هيظهر تاني. احفظه على السيرفر بتاعك بس، ومتحطوش في كود الموقع."), copyBlock(r.api_key), closer("خلاص حفظته"));
  }) },
    field("الاسم", h("input", { name: "name", required: true, minlength: "2", placeholder: "نظام الـ ERP" })),
    h("p", null, "الصلاحيات"),
    Object.entries(SCOPE).map(([k, t]) => h("label", { class: "check" }, h("input", { type: "checkbox", name: "scope", value: k, checked: k === "chat" }), t)),
    field("ينتهي بعد (يوم)", h("input", { name: "days", type: "number", min: "1", max: "3650" }), "سيبه فاضي لو مش عايزه ينتهي."),
    h("div", { class: "row" }, h("button", { class: "primary" }, "إنشاء المفتاح"), closer())));
}

function webhookForm() {
  const d = modal("Webhook جديد", h("form", { onsubmit: submit(async (v, form) => {
    const events = [...form.querySelectorAll("[name=event]:checked")].map(i => i.value);
    if (!events.length) throw new Error("اختار حدث واحد على الأقل.");
    const r = await api("POST", "/webhooks", { url: v.url, events });
    d.close(); await go("connect");
    modal("مفتاح التوقيع", h("p", null, "استخدمه عشان تتأكد إن الطلب جاي مننا. مش هيظهر تاني."), copyBlock(r.secret), closer("خلاص حفظته"));
  }) },
    field("الرابط", h("input", { name: "url", type: "url", required: true, class: "ltr", placeholder: "https://erp.example.com/webhook" })),
    Object.entries(EVENT).map(([k, t]) => h("label", { class: "check" }, h("input", { type: "checkbox", name: "event", value: k, checked: true }), t)),
    h("div", { class: "row" }, h("button", { class: "primary" }, "إضافة"), closer())));
}

async function connectPage() {
  const [widgets, keys, hooks] = await Promise.all([api("GET", "/widgets"), api("GET", "/api-keys"), api("GET", "/webhooks")]);
  const snippet = w => `<script src="${location.origin}/widget.js" data-key="${w.public_key}" async></script>`;
  return [
    head("الربط مع نظامك", "ويدجت للموقع، API للسيرفر، وWebhooks للإشعارات."),
    h("div", { class: "panel" }, h("div", { class: "head" }, h("div", null, h("h2", null, "ويدجت الموقع"), h("div", { class: "muted" }, "سطر واحد قبل </body> في أي موقع.")), h("button", { class: "primary", onclick: () => widgetForm() }, "ويدجت جديد")),
      widgets.length ? widgets.map(w => h("div", null,
        h("div", { class: "row" }, h("b", null, w.name), h("span", { class: `tag ${w.is_active ? "ok" : "no"}` }, w.is_active ? "شغّال" : "موقوف"),
          h("button", { class: "link", onclick: () => widgetForm(w) }, "تعديل"),
          h("a", { href: `demo.html?key=${encodeURIComponent(w.public_key)}`, target: "_blank", rel: "noopener" }, "معاينة"),
          h("button", { class: "link danger", onclick: () => confirmBox("حذف الويدجت؟", "هيختفي من كل المواقع اللي مركّباه.", "حذف الويدجت", async () => { await api("DELETE", `/widgets/${w.id}`); go("connect"); }) }, "حذف")),
        copyBlock(snippet(w)))) : h("div", { class: "empty" }, "اعمل ويدجت وخد الكود.")),
    h("div", { class: "panel" }, h("div", { class: "head" }, h("div", null, h("h2", null, "مفاتيح الـ API"), h("div", { class: "muted" }, "للاستخدام من سيرفر الشركة بس: ERP أو CRM أو تطبيق.")), h("button", { onclick: keyForm }, "مفتاح جديد")),
      table(["الاسم", "المفتاح", "الصلاحيات", "آخر استخدام", "الحالة", ""], keys.map(k => {
        const expired = k.expires_at && new Date(k.expires_at) < new Date();
        return [k.name, h("code", null, k.prefix), k.scopes.map(s => SCOPE[s]).join("، "), when(k.last_used_at),
          h("span", { class: `tag ${k.revoked_at || expired ? "no" : "ok"}` }, k.revoked_at ? "ملغي" : expired ? "منتهي" : "شغّال"),
          !k.revoked_at && h("button", { class: "link danger", onclick: () => confirmBox("إلغاء المفتاح؟", "أي نظام بيستخدمه هيقف فوراً.", "إلغاء المفتاح", async () => { await api("DELETE", `/api-keys/${k.id}`); go("connect"); }) }, "إلغاء")];
      }), "مفيش مفاتيح.")),
    h("div", { class: "panel" }, h("div", { class: "head" }, h("div", null, h("h2", null, "Webhooks"), h("div", { class: "muted" }, "بنبلّغ نظامك لما يحصل حدث.")), h("button", { onclick: webhookForm }, "Webhook جديد")),
      table(["الرابط", "الأحداث", "آخر نتيجة", ""], hooks.map(w => [h("span", { class: "ltr" }, w.url), w.events.map(e => EVENT[e]).join("، "), w.last_status || "—",
        h("div", { class: "row" }, h("button", { class: "link", onclick: guard(async () => { await api("POST", `/webhooks/${w.id}/test`); toast("بعتنا حدث تجربة. حدّث الصفحة بعد ثواني."); }) }, "تجربة"),
          h("button", { class: "link danger", onclick: () => confirmBox("حذف الـ Webhook؟", w.url, "حذف", async () => { await api("DELETE", `/webhooks/${w.id}`); go("connect"); }) }, "حذف"))]), "مفيش Webhooks.")),
  ];
}

async function teamPage() {
  const users = await api("GET", "/users");
  const ROLE = { owner: "المالك", admin: "مدير", member: "عضو" };
  const add = () => {
    const d = modal("مستخدم جديد", h("form", { onsubmit: submit(async v => { await api("POST", "/users", v); d.close(); go("team"); }) },
      field("الاسم", h("input", { name: "name", required: true, minlength: "2" })),
      field("البريد الإلكتروني", h("input", { name: "email", type: "email", required: true, class: "ltr" })),
      field("كلمة مرور مبدئية", h("input", { name: "password", type: "password", required: true, minlength: "10", class: "ltr", autocomplete: "new-password" }), "10 حروف على الأقل."),
      field("الصلاحية", h("select", { name: "role" }, h("option", { value: "member" }, "عضو: محادثة ومشاهدة الملفات"), me.role === "owner" && h("option", { value: "admin" }, "مدير: كل حاجة"))),
      h("div", { class: "row" }, h("button", { class: "primary" }, "إضافة"), closer())));
  };
  const reset = u => {
    const d = modal(`كلمة مرور جديدة لـ ${u.name}`, h("form", { onsubmit: submit(async v => { await api("PATCH", `/users/${u.id}`, v); d.close(); toast("اتغيرت، واتقفلت كل جلساته."); }) },
      field("كلمة المرور الجديدة", h("input", { name: "new_password", type: "password", required: true, minlength: "10", class: "ltr", autocomplete: "new-password" })),
      h("div", { class: "row" }, h("button", { class: "primary" }, "حفظ"), closer())));
  };
  const editable = u => u.role !== "owner" && u.id !== me.id && (me.role === "owner" || u.role === "member");
  return [
    head("الفريق", "", h("button", { class: "primary", onclick: add }, "مستخدم جديد")),
    h("div", { class: "panel" }, table(["الاسم", "البريد", "الصلاحية", "الحالة", ""], users.map(u => [u.name, h("span", { class: "ltr" }, u.email), ROLE[u.role],
      h("span", { class: `tag ${u.is_active ? "ok" : "no"}` }, u.is_active ? "شغّال" : "موقوف"),
      editable(u) && h("div", { class: "row" }, h("button", { class: "link", onclick: () => reset(u) }, "كلمة المرور"),
        h("button", { class: "link", onclick: guard(async () => { await api("PATCH", `/users/${u.id}`, { is_active: !u.is_active }); go("team"); }) }, u.is_active ? "إيقاف" : "تشغيل"))]), "")),
  ];
}

async function settingsPage() {
  const logs = isAdmin() ? await api("GET", "/insights/audit-logs?limit=50") : [];
  const input = (name, extra) => h("input", { name, value: tenant[name], ...extra });
  return [
    head("الإعدادات", ""),
    isAdmin() && h("form", { class: "panel", onsubmit: submit(async v => { tenant = await api("PATCH", "/tenants/me", v); toast("اتحفظ."); go("settings"); }) },
      h("h2", null, "شخصية المساعد"),
      h("div", { class: "grid2" },
        field("اسم الشركة", input("name", { required: true, minlength: "2" })),
        field("الاسم اللي المساعد بيتكلم بيه", input("assistant_name", { maxlength: "80" }), "لو فاضي هيستخدم اسم الشركة."),
        field("رسالة الترحيب", input("welcome_message", { maxlength: "500" })),
        field("وسيلة التواصل مع الدعم", input("support_contact", { maxlength: "200", placeholder: "واتساب: 0100…" }), "بتظهر لما المساعد ميلاقيش إجابة.")),
      field("تعليمات الأسلوب", h("textarea", { name: "instructions", maxlength: "1000" }, tenant.instructions), "مثال: ردود قصيرة وودودة. خليها مختصرة عشان الرد يفضل سريع."),
      h("button", { class: "primary" }, "حفظ")),
    h("form", { class: "panel", onsubmit: submit(async (v, form) => { store.token = (await api("POST", "/auth/change-password", v)).access_token; form.reset(); toast("كلمة المرور اتغيرت، وباقي الأجهزة خرجت."); }) },
      h("h2", null, "كلمة المرور"),
      h("div", { class: "grid2" },
        field("الحالية", h("input", { name: "current_password", type: "password", required: true, class: "ltr", autocomplete: "current-password" })),
        field("الجديدة", h("input", { name: "new_password", type: "password", required: true, minlength: "10", class: "ltr", autocomplete: "new-password" }))),
      h("div", { class: "row" }, h("button", { class: "primary" }, "تغيير كلمة المرور"), h("button", { type: "button", onclick: guard(async () => { await api("POST", "/auth/logout-all"); signOut(); }) }, "خروج من كل الأجهزة"))),
    isAdmin() && h("div", { class: "panel" }, h("h2", null, "سجل النشاط"),
      table(["الحدث", "التفاصيل", "المستخدم", "الوقت"], logs.map(l => [h("code", null, l.action), l.target || "—", h("span", { class: "ltr" }, l.user || "—"), when(l.at)]), "")),
  ];
}

// ------------------------------------------------------------------ router

const PAGES = {
  overview: ["نظرة عامة", overviewPage, true], documents: ["الملفات", documentsPage], chat: ["تجربة المساعد", chatPage],
  customers: ["محادثات العملاء", customersPage, true], connect: ["الربط", connectPage, true], team: ["الفريق", teamPage, true], settings: ["الإعدادات", settingsPage],
};
let visit = 0;

async function go(name, quiet) {
  if (!PAGES[name] || (PAGES[name][2] && !isAdmin())) name = isAdmin() ? "overview" : "chat";
  clearInterval(refresh);
  const id = ++visit;
  if (location.hash !== `#${name}`) history.replaceState(null, "", `#${name}`);
  let main = document.querySelector("main");
  if (!main) {
    root.replaceChildren(h("div", { class: "shell" },
      h("nav", { "aria-label": "القائمة" }, h("strong", null, tenant.name),
        Object.entries(PAGES).filter(([, p]) => !p[2] || isAdmin()).map(([k, p]) => h("button", { "data-page": k, onclick: () => go(k) }, p[0])),
        h("button", { class: "end", onclick: signOut }, "تسجيل الخروج")), h("main")));
    main = document.querySelector("main");
  }
  document.querySelectorAll("nav [data-page]").forEach(b => b.dataset.page === name ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current"));
  try {
    const content = await PAGES[name][1]();
    if (id === visit) main.replaceChildren(...content.filter(Boolean));
  } catch (e) {
    if (quiet || !me) return toast(e.message);
    main.replaceChildren(h("div", { class: "notice bad" }, e.message), h("button", { onclick: () => go(name) }, "جرّب تاني"));
  }
}

async function start() {
  [me, tenant] = await Promise.all([api("GET", "/users/me"), api("GET", "/tenants/me")]);
  root.replaceChildren();
  await go(location.hash.slice(1));
}
addEventListener("hashchange", () => me && go(location.hash.slice(1)));
store.token ? start().catch(e => { toast(e.message); if (!me) authPage(); }) : authPage();
