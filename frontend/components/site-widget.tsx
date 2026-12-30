"use client";

import { useEffect } from "react";

/** Our own assistant on our own site, once SITE_WIDGET_KEY is set on the server. */
export function SiteWidget({ lang }: { lang: string }) {
  useEffect(() => {
    fetch("/api/v1/auth/options").then(r => r.json()).then(({ site_widget_key: key }) => {
      if (!key || document.getElementById("site-widget")) return;
      const script = Object.assign(document.createElement("script"), { id: "site-widget", src: "/widget.js" });
      script.dataset.key = key;
      script.dataset.lang = lang;
      document.body.append(script);
    }).catch(() => { /* the page works without it */ });
  }, [lang]);
  return null;
}
