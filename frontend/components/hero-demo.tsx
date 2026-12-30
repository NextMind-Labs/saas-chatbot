"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { Landing } from "@/lib/landing";
import { calm } from "./reveal";

/** The product in one picture: a question, its answer, and the file it came from.
 *  Plays by itself until the visitor picks a question or points at it. */
export function HeroDemo({ demo, rtl }: { demo: Landing["demo"]; rtl: boolean }) {
  const [active, setActive] = useState(0);
  const [shown, setShown] = useState(Infinity); // words visible; everything before scripts run
  const [auto, setAuto] = useState(true);
  const [paused, setPaused] = useState(false);
  const typing = useRef<ReturnType<typeof setInterval>>(undefined);
  const item = demo.items[active];
  const words = item.a.split(" ");
  const complete = shown >= words.length;

  const play = useCallback((index: number) => {
    clearInterval(typing.current);
    setActive(index);
    if (calm()) return setShown(Infinity);
    const total = demo.items[index].a.split(" ").length;
    let count = -8; // the assistant "reads" for a moment first
    setShown(0);
    typing.current = setInterval(() => {
      setShown(Math.max(0, ++count));
      if (count >= total) clearInterval(typing.current);
    }, 75);
  }, [demo]);

  useEffect(() => () => clearInterval(typing.current), []);
  useEffect(() => {
    if (!auto || paused || calm()) return;
    const next = setTimeout(() => {
      if (!document.hidden) play((active + 1) % demo.items.length);
    }, 6500);
    return () => clearTimeout(next);
  }, [active, auto, paused, play, demo]);

  const x = (i: number) => (rtl ? 350 - i * 100 : 50 + i * 100);
  const path = (i: number) => `M200 0V14L${x(i)} 46V60`;

  return (
    <figure className="demo" onPointerEnter={() => setPaused(true)} onPointerLeave={() => setPaused(false)}>
      <div className="demo-chat">
        <p className="bubble mine pop" key={`q${active}`}>{item.q}</p>
        <div className="bubble theirs pop late" key={`a${active}`}>
          {shown === 0 && <span className="dots" aria-hidden="true"><i /><i /><i /></span>}
          <p>{words.map((word, i) => <span key={i} className={i < shown ? undefined : "unseen"}>{word} </span>)}</p>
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
          <button key={d.q} type="button" aria-pressed={i === active} onClick={() => { setAuto(false); play(i); }}>{d.q}</button>
        ))}
      </div>
      <figcaption>{demo.caption}</figcaption>
    </figure>
  );
}
