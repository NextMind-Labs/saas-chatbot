"use client";

import { useEffect, useRef, useState } from "react";
import type { Landing } from "@/lib/landing";

/** The product in one picture: a question, its answer, and the file it came from. */
export function HeroDemo({ demo, rtl }: { demo: Landing["demo"]; rtl: boolean }) {
  const [active, setActive] = useState(0);
  const [shown, setShown] = useState(Infinity); // words visible; everything before scripts run
  const timer = useRef<ReturnType<typeof setInterval>>(undefined);
  const item = demo.items[active];
  const words = item.a.split(" ");
  const complete = shown >= words.length;

  useEffect(() => () => clearInterval(timer.current), []);

  const pick = (index: number) => {
    clearInterval(timer.current);
    setActive(index);
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return setShown(Infinity);
    setShown(0);
    const total = demo.items[index].a.split(" ").length;
    let count = 0;
    timer.current = setInterval(() => {
      setShown(++count);
      if (count >= total) clearInterval(timer.current);
    }, 70);
  };

  const x = (i: number) => (rtl ? 350 - i * 100 : 50 + i * 100);
  const path = (i: number) => `M200 0V14L${x(i)} 46V60`;

  return (
    <figure className="demo">
      <div className="demo-chat">
        <p className="bubble mine" key={`q${active}`}>{item.q}</p>
        <div className="bubble theirs">
          <p>
            {words.map((word, i) => (
              <span key={i} className={i < shown ? undefined : "unseen"}>{word} </span>
            ))}
          </p>
          <p className={complete ? "source" : "source unseen"}>{item.s}</p>
        </div>
      </div>
      <svg className="demo-lines" viewBox="0 0 400 60" preserveAspectRatio="none" aria-hidden="true">
        {demo.targets.map((t, i) => <path key={t} d={path(i)} />)}
        <path key={active} className="live" d={path(active)} />
      </svg>
      <ul className="demo-files">
        {demo.targets.map((t, i) => (
          <li key={t} className={i === active ? "on" : undefined}><i /><span dir="auto">{t}</span></li>
        ))}
      </ul>
      <div className="demo-asks" role="group" aria-label={demo.asks}>
        {demo.items.map((d, i) => (
          <button key={d.q} type="button" aria-pressed={i === active} onClick={() => pick(i)}>{d.q}</button>
        ))}
      </div>
      <figcaption>{demo.caption}</figcaption>
    </figure>
  );
}
