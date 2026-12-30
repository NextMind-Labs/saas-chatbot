"use client";

import { useEffect } from "react";

/** Stands in for the customer's own website, to preview a widget. */
export default function Page() {
  useEffect(() => {
    const script = document.createElement("script");
    script.src = "/widget.js";
    script.dataset.key = new URLSearchParams(location.search).get("key") ?? "";
    document.body.append(script);
  }, []);
  return (
    <main className="center">
      <h1>معاينة الويدجت</h1>
      <p className="muted">هذه الصفحة تمثّل موقع شركتك. اضغط زر المحادثة في الأسفل وجرّب.</p>
    </main>
  );
}
