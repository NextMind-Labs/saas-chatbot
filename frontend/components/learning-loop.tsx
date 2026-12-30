"use client";

import { useEffect, useState } from "react";
import type { Landing } from "@/lib/landing";
import { calm, useSeen } from "./reveal";

/** An unanswered question, the team's reply, and the next customer getting an answer. */
export function LearningLoop({ t }: { t: Landing["loop"] }) {
  const [ref, seen] = useSeen<HTMLOListElement>("-25%");
  const [step, setStep] = useState(3); // everything visible without scripts
  useEffect(() => {
    if (!seen || calm()) return;
    const timers = [0, 1, 2, 3].map(n => setTimeout(() => setStep(n), n * 1300));
    return () => timers.forEach(clearTimeout);
  }, [seen]);
  return (
    <ol className="loop" ref={ref}>
      {t.steps.map(([who, text], i) => (
        <li key={who} className={i < step ? "in" : undefined}>
          <i /><b>{who}</b><p>{text}</p>
        </li>
      ))}
    </ol>
  );
}
