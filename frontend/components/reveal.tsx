"use client";

import { useEffect, useRef, useState } from "react";

/** True from the first time the element is on screen. */
export function useSeen<T extends HTMLElement>(margin = "-15%") {
  const ref = useRef<T>(null);
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    if (!ref.current) return;
    const watcher = new IntersectionObserver(([e]) => {
      if (e.isIntersecting) { setSeen(true); watcher.disconnect(); }
    }, { rootMargin: `0px 0px ${margin} 0px` });
    watcher.observe(ref.current);
    return () => watcher.disconnect();
  }, [margin]);
  return [ref, seen] as const;
}

export const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Counts up to its value the first time it appears. */
export function CountUp({ value, format }: { value: number; format: (n: number) => string }) {
  const [shown, setShown] = useState(value);
  const from = useRef(0);
  useEffect(() => {
    if (calm() || from.current === value) return;
    const start = performance.now(), first = from.current;
    let frame = 0;
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / 700);
      setShown(Math.round(first + (value - first) * (1 - (1 - t) ** 3)));
      if (t < 1) frame = requestAnimationFrame(step); else from.current = value;
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [value]);
  return <>{format(shown)}</>;
}
