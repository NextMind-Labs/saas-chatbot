import { useId } from "react";
import { site } from "@/lib/site";

/** One line that writes the letter "سـ" and goes on to draw a chat bubble around it. */
export function Mark({ size = 38 }: { size?: number }) {
  const id = useId();
  return (
    <svg width={size} height={size} viewBox="0 0 96 96" fill="none" aria-hidden="true">
      <linearGradient id={id} gradientUnits="userSpaceOnUse" x1="84" y1="10" x2="12" y2="88">
        <stop stopColor="var(--logo-a)" /><stop offset="1" stopColor="var(--logo-b)" />
      </linearGradient>
      <path
        stroke={`url(#${id})`} strokeWidth="9" strokeLinecap="round" strokeLinejoin="round"
        d="M70 34V46a8.5 8.5 0 0 1-17 0V40M53 46a8.5 8.5 0 0 1-17 0V40M36 46a8.5 8.5 0 0 1-8.5 8.5H25A15 15 0 0 1 10 39.5V32A22 22 0 0 1 32 10H64A22 22 0 0 1 86 32V50A22 22 0 0 1 64 72H50L32 87V72"
      />
    </svg>
  );
}

export function Logo({ lang = "ar" }: { lang?: "ar" | "en" }) {
  return <span className="logo"><Mark /><span>{site.product[lang]}</span></span>;
}
