/*!
 * Chatbot Widget (prototype) - dependency-free, isolated with Shadow DOM.
 *
 * Embed:
 *   <script src="https://YOUR-API/widget/chatbot-widget.js"
 *           data-api-key="sk_live_xxx.yyy"
 *           data-title="Support" data-lang="ar" data-primary-color="#2563eb"></script>
 *
 * Or manually:  ChatbotWidget.init({ apiKey: "...", apiBase: "https://YOUR-API" })
 */
(function (global) {
  "use strict";

  var currentScript = document.currentScript; // must be read while the script first runs
  var instance = null;

  var I18N = {
    en: {
      dir: "ltr",
      title: "Support",
      welcome: "Hi! How can I help you today?",
      placeholder: "Type your question...",
      send: "Send",
      open: "Open chat",
      close: "Close chat",
      sources: "Sources",
      page: "p.",
      errGeneric: "Sorry, something went wrong. Please try again.",
      errRate: "You are sending messages too fast. Please wait a moment.",
      errUnavailable: "The assistant is temporarily unavailable. Please try again later.",
      errConfig: "This chat is not configured correctly for this website.",
      errNetwork: "Cannot reach the server. Check your connection and try again."
    },
    ar: {
      dir: "rtl",
      title: "الدعم",
      welcome: "أهلاً! أقدر أساعدك إزاي النهاردة؟",
      placeholder: "اكتب سؤالك...",
      send: "إرسال",
      open: "افتح المحادثة",
      close: "اقفل المحادثة",
      sources: "المصادر",
      page: "ص.",
      errGeneric: "حصلت مشكلة. جرّب تاني من فضلك.",
      errRate: "بتبعت رسائل بسرعة كبيرة. استنى لحظة وجرّب تاني.",
      errUnavailable: "المساعد مش متاح دلوقتي. جرّب بعد شوية.",
      errConfig: "الشات ده مش مظبوط لهذا الموقع.",
      errNetwork: "مش قادر أوصل للسيرفر. اتأكد من الإنترنت وجرّب تاني."
    }
  };

  var CSS = [
    ":host{all:initial}",
    "*{box-sizing:border-box;font-family:system-ui,-apple-system,'Segoe UI',Tahoma,Arial,sans-serif}",
    ".root{position:fixed;bottom:20px;z-index:2147483000;font-size:15px;line-height:1.45}",
    ".root.right{right:20px}.root.left{left:20px}",
    ".launcher{width:58px;height:58px;border-radius:50%;border:0;cursor:pointer;color:#fff;",
    "background:var(--p);box-shadow:0 6px 20px rgba(0,0,0,.25);display:flex;align-items:center;",
    "justify-content:center;transition:transform .15s}",
    ".launcher:hover{transform:scale(1.07)}",
    ".launcher svg{width:28px;height:28px;fill:#fff}",
    ".panel{position:absolute;bottom:72px;width:min(380px,calc(100vw - 24px));",
    "height:min(560px,calc(100vh - 110px));background:#fff;border-radius:16px;",
    "box-shadow:0 12px 40px rgba(0,0,0,.28);display:none;flex-direction:column;overflow:hidden;color:#0f172a}",
    ".root.right .panel{right:0}.root.left .panel{left:0}",
    ".root.open .panel{display:flex}",
    ".header{background:var(--p);color:#fff;padding:14px 16px;display:flex;align-items:center;gap:10px}",
    ".header .t{flex:1;min-width:0}",
    ".header .title{font-weight:600;font-size:16px}",
    ".header .sub{font-size:12px;opacity:.85}",
    ".close{background:transparent;border:0;color:#fff;font-size:24px;line-height:1;cursor:pointer;padding:0 4px}",
    ".msgs{flex:1;overflow-y:auto;padding:14px;display:flex;flex-direction:column;gap:10px;background:#f8fafc}",
    ".m{max-width:85%;padding:9px 13px;border-radius:14px;white-space:pre-wrap;word-wrap:break-word;overflow-wrap:anywhere}",
    ".m.user{align-self:flex-end;background:var(--p);color:#fff;border-bottom-right-radius:4px}",
    ".m.bot{align-self:flex-start;background:#fff;border:1px solid #e2e8f0;border-bottom-left-radius:4px}",
    ".m.error{align-self:center;background:#fef2f2;color:#b91c1c;border:1px solid #fecaca;font-size:13px}",
    "[dir=rtl] .m.user{border-bottom-right-radius:14px;border-bottom-left-radius:4px}",
    "[dir=rtl] .m.bot{border-bottom-left-radius:14px;border-bottom-right-radius:4px}",
    ".src{margin-top:8px;padding-top:6px;border-top:1px dashed #e2e8f0;font-size:12px;color:#475569;white-space:normal}",
    ".src b{display:block;margin-bottom:2px}",
    ".src span{display:inline-block;background:#f1f5f9;border-radius:6px;padding:1px 7px;margin:2px 4px 2px 0}",
    "[dir=rtl] .src span{margin:2px 0 2px 4px}",
    ".typing{align-self:flex-start;background:#fff;border:1px solid #e2e8f0;border-radius:14px;padding:11px 14px;display:flex;gap:4px}",
    ".typing i{width:7px;height:7px;border-radius:50%;background:#94a3b8;animation:b 1.2s infinite}",
    ".typing i:nth-child(2){animation-delay:.15s}.typing i:nth-child(3){animation-delay:.3s}",
    "@keyframes b{0%,60%,100%{transform:translateY(0);opacity:.5}30%{transform:translateY(-5px);opacity:1}}",
    ".form{display:flex;gap:8px;padding:10px;border-top:1px solid #e2e8f0;background:#fff}",
    ".form input{flex:1;min-width:0;border:1px solid #cbd5e1;border-radius:10px;padding:10px 12px;font-size:15px;outline:none}",
    ".form input:focus{border-color:var(--p)}",
    ".form button{border:0;border-radius:10px;padding:0 16px;background:var(--p);color:#fff;font-size:14px;cursor:pointer}",
    ".form button:disabled,.form input:disabled{opacity:.55;cursor:not-allowed}",
    "@media (max-width:480px){.root{bottom:12px}.root.right{right:12px}.root.left{left:12px}",
    ".panel{bottom:68px;height:calc(100vh - 96px)}}"
  ].join("");

  var DEFAULTS = {
    apiKey: "",
    apiBase: "",
    title: "",
    subtitle: "",
    welcome: "",
    placeholder: "",
    primaryColor: "#2563eb",
    position: "right",
    lang: "en",
    showSources: true,
    open: false
  };

  function merge(base, extra) {
    var out = {};
    var k;
    for (k in base) { out[k] = base[k]; }
    for (k in (extra || {})) {
      if (extra[k] !== undefined && extra[k] !== null && extra[k] !== "") { out[k] = extra[k]; }
    }
    return out;
  }

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) { node.className = className; }
    if (text !== undefined) { node.textContent = text; } // textContent only: never innerHTML
    return node;
  }

  function randomSessionId() {
    var bytes = new Uint8Array(16);
    if (global.crypto && global.crypto.getRandomValues) {
      global.crypto.getRandomValues(bytes);
    } else {
      for (var i = 0; i < 16; i++) { bytes[i] = Math.floor(Math.random() * 256); }
    }
    var id = "";
    for (var j = 0; j < bytes.length; j++) { id += ("0" + bytes[j].toString(16)).slice(-2); }
    return id; // 32 hex chars
  }

  function safeColor(value) {
    return /^#[0-9a-fA-F]{3,8}$/.test(value) || /^[a-zA-Z]{3,20}$/.test(value) ? value : DEFAULTS.primaryColor;
  }

  function onReady(fn) {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", fn);
    } else {
      fn();
    }
  }

  function init(userOptions) {
    if (instance) { instance.destroy(); }

    var o = merge(DEFAULTS, userOptions);
    if (!o.apiKey) {
      console.error("[ChatbotWidget] apiKey is required");
      return null;
    }
    var t = I18N[o.lang] || I18N.en;
    var apiBase = (o.apiBase || (currentScript && currentScript.src ? new URL(currentScript.src).origin : global.location.origin)).replace(/\/+$/, "");

    var storageKey = "cbw:" + String(o.apiKey).split(".")[0]; // never put the secret in a key name
    var sessionId = null;
    try { sessionId = global.localStorage.getItem(storageKey); } catch (e) { /* storage blocked */ }
    var hasStoredSession = !!sessionId;
    if (!sessionId) {
      sessionId = randomSessionId();
      try { global.localStorage.setItem(storageKey, sessionId); } catch (e) { /* ignore */ }
    }

    // ---- DOM (inside a shadow root so the host page's CSS cannot affect us) ----
    var host = document.createElement("div");
    host.setAttribute("data-chatbot-widget", "");
    var shadow = host.attachShadow({ mode: "open" });

    var style = document.createElement("style");
    style.textContent = CSS;
    shadow.appendChild(style);

    var root = el("div", "root " + (o.position === "left" ? "left" : "right"));
    root.style.setProperty("--p", safeColor(o.primaryColor));
    root.setAttribute("dir", t.dir);

    var launcher = el("button", "launcher");
    launcher.type = "button";
    launcher.setAttribute("aria-label", t.open);
    launcher.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 4h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H9l-5 4v-4H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z"/></svg>'; // static markup, no user data

    var panel = el("div", "panel");
    panel.setAttribute("role", "dialog");
    panel.setAttribute("aria-label", o.title || t.title);

    var header = el("div", "header");
    var titles = el("div", "t");
    titles.appendChild(el("div", "title", o.title || t.title));
    if (o.subtitle) { titles.appendChild(el("div", "sub", o.subtitle)); }
    var closeBtn = el("button", "close", "\u00d7");
    closeBtn.type = "button";
    closeBtn.setAttribute("aria-label", t.close);
    header.appendChild(titles);
    header.appendChild(closeBtn);

    var msgs = el("div", "msgs");
    msgs.setAttribute("aria-live", "polite");

    var form = el("form", "form");
    var input = el("input");
    input.type = "text";
    input.maxLength = 1000;
    input.placeholder = o.placeholder || t.placeholder;
    input.setAttribute("dir", "auto");
    input.setAttribute("autocomplete", "off");
    var sendBtn = el("button", "", t.send);
    sendBtn.type = "submit";
    form.appendChild(input);
    form.appendChild(sendBtn);

    panel.appendChild(header);
    panel.appendChild(msgs);
    panel.appendChild(form);
    root.appendChild(panel);
    root.appendChild(launcher);
    shadow.appendChild(root);

    // ---- behaviour ----
    var busy = false;
    var loaded = false;
    var typingNode = null;

    function scrollDown() { msgs.scrollTop = msgs.scrollHeight; }

    function addMessage(kind, text, sources) {
      var node = el("div", "m " + kind, text);
      node.setAttribute("dir", "auto");
      if (kind === "bot" && o.showSources && sources && sources.length) {
        var seen = {};
        var chips = [];
        sources.forEach(function (s) {
          if (!s.cited) { return; }
          var label = s.filename + (s.page ? " \u00b7 " + t.page + s.page : "");
          if (!seen[label]) { seen[label] = true; chips.push(label); }
        });
        if (chips.length) {
          var box = el("div", "src");
          box.appendChild(el("b", "", t.sources));
          chips.forEach(function (c) { box.appendChild(el("span", "", c)); });
          node.appendChild(box);
        }
      }
      msgs.appendChild(node);
      scrollDown();
    }

    function showTyping() {
      typingNode = el("div", "typing");
      typingNode.appendChild(el("i"));
      typingNode.appendChild(el("i"));
      typingNode.appendChild(el("i"));
      msgs.appendChild(typingNode);
      scrollDown();
    }

    function hideTyping() {
      if (typingNode && typingNode.parentNode) { typingNode.parentNode.removeChild(typingNode); }
      typingNode = null;
    }

    function setBusy(value) {
      busy = value;
      input.disabled = value;
      sendBtn.disabled = value;
    }

    function request(method, path, body) {
      var controller = typeof AbortController !== "undefined" ? new AbortController() : null;
      var timer = controller ? setTimeout(function () { controller.abort(); }, 120000) : null;
      var headers = { "X-API-Key": o.apiKey };
      if (body) { headers["Content-Type"] = "application/json"; }

      return fetch(apiBase + path, {
        method: method,
        headers: headers,
        body: body ? JSON.stringify(body) : undefined,
        signal: controller ? controller.signal : undefined
      }).then(function (res) {
        if (timer) { clearTimeout(timer); }
        return res.json().catch(function () { return {}; }).then(function (data) {
          if (!res.ok) {
            var err = new Error("HTTP " + res.status);
            err.status = res.status;
            throw err;
          }
          return data;
        });
      }, function (e) {
        if (timer) { clearTimeout(timer); }
        var err = new Error("network");
        err.network = true;
        throw err;
      });
    }

    function errorText(err) {
      if (err.network) { return t.errNetwork; }
      if (err.status === 429) { return t.errRate; }
      if (err.status === 401 || err.status === 403) { return t.errConfig; }
      if (err.status === 503) { return t.errUnavailable; }
      return t.errGeneric;
    }

    function loadHistory() {
      if (loaded) { return; }
      loaded = true;
      var showWelcome = function () { addMessage("bot", o.welcome || t.welcome); };
      if (!hasStoredSession) { showWelcome(); return; }

      request("GET", "/api/v1/integration/sessions/" + encodeURIComponent(sessionId) + "/messages")
        .then(function (items) {
          if (!items.length) { showWelcome(); return; }
          items.forEach(function (m) {
            addMessage(m.role === "user" ? "user" : "bot", m.content, m.sources);
          });
        })
        .catch(function () { showWelcome(); }); // 404 = new session
    }

    function openPanel() {
      root.classList.add("open");
      loadHistory();
      setTimeout(function () { input.focus(); }, 50);
    }

    function closePanel() { root.classList.remove("open"); }

    launcher.addEventListener("click", function () {
      if (root.classList.contains("open")) { closePanel(); } else { openPanel(); }
    });
    closeBtn.addEventListener("click", closePanel);
    panel.addEventListener("keydown", function (e) {
      if (e.key === "Escape") { closePanel(); }
    });

    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var text = input.value.trim();
      if (!text || busy) { return; }
      input.value = "";
      addMessage("user", text);
      setBusy(true);
      showTyping();

      request("POST", "/api/v1/integration/chat", { question: text, session_id: sessionId })
        .then(function (data) {
          hideTyping();
          if (data.session_id && data.session_id !== sessionId) {
            sessionId = data.session_id;
            try { global.localStorage.setItem(storageKey, sessionId); } catch (e2) { /* ignore */ }
          }
          addMessage("bot", data.answer, data.sources);
        })
        .catch(function (err) {
          hideTyping();
          addMessage("error", errorText(err));
        })
        .then(function () {
          setBusy(false);
          input.focus();
        });
    });

    document.body.appendChild(host);
    if (o.open) { openPanel(); }

    instance = {
      open: openPanel,
      close: closePanel,
      destroy: function () {
        if (host.parentNode) { host.parentNode.removeChild(host); }
        if (instance === this) { instance = null; }
      },
      newConversation: function () {
        try { global.localStorage.removeItem(storageKey); } catch (e) { /* ignore */ }
        init(userOptions);
      }
    };
    return instance;
  }

  global.ChatbotWidget = {
    init: init,
    destroy: function () { if (instance) { instance.destroy(); } }
  };

  // Auto-init from the <script> tag's data-* attributes.
  if (currentScript && currentScript.getAttribute("data-api-key")) {
    var ds = currentScript.dataset;
    onReady(function () {
      init({
        apiKey: ds.apiKey,
        apiBase: ds.apiBase,
        title: ds.title,
        subtitle: ds.subtitle,
        welcome: ds.welcome,
        placeholder: ds.placeholder,
        primaryColor: ds.primaryColor,
        position: ds.position,
        lang: ds.lang,
        showSources: ds.showSources !== "false",
        open: ds.open === "true"
      });
    });
  }
})(window);
