"use client";

import { useState } from "react";
import type { Landing } from "@/lib/landing";

/** Real screens of the product. */
export function Tour({ t }: { t: Landing["tour"] }) {
  const [active, setActive] = useState(0);
  return (
    <div className="tour">
      <div className="tour-tabs" role="group" aria-label={t.title}>
        {t.items.map((item, i) => (
          <button key={item.t} type="button" aria-pressed={i === active} onClick={() => setActive(i)}>{item.t}</button>
        ))}
      </div>
      <p className="lead">{t.items[active].d}</p>
      <div className="frame">
        {t.items.map((item, i) => (
          // eslint-disable-next-line @next/next/no-img-element
          <img key={item.src} src={item.src} alt={item.d} width={1280} height={800} loading="lazy" hidden={i !== active} />
        ))}
      </div>
      <p className="muted small">{t.note}</p>
    </div>
  );
}
