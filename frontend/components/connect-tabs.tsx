"use client";

import { useState } from "react";
import type { Landing } from "@/lib/landing";

export function ConnectTabs({ t }: { t: Landing }) {
  const [active, setActive] = useState(0);
  const [copied, setCopied] = useState(false);
  const item = t.connect[active];
  const copy = async () => {
    try { await navigator.clipboard.writeText(item.c); setCopied(true); setTimeout(() => setCopied(false), 2000); }
    catch { /* the text can still be selected by hand */ }
  };
  return (
    <div className="connect">
      <div className="connect-list">
        {t.connect.map((c, i) => (
          <button key={c.t} type="button" aria-pressed={i === active} onClick={() => { setActive(i); setCopied(false); }}>
            <b>{c.t}</b><span>{c.d}</span>
          </button>
        ))}
      </div>
      <div className="code">
        <button type="button" onClick={copy}>{copied ? t.copied : t.copy}</button>
        <pre dir="ltr" tabIndex={0}><code>{item.c}</code></pre>
      </div>
    </div>
  );
}
