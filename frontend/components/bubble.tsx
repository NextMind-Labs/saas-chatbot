import type { Source } from "@/lib/api";

export function Bubble({ role, text, sources, children }:
  { role: "user" | "assistant"; text: string; sources?: Source[] | null; children?: React.ReactNode }) {
  const cited = sources?.filter(s => s.cited) ?? [];
  const list = cited.length ? cited : sources ?? [];
  return (
    <div className={`bubble ${role === "user" ? "mine" : "theirs"}`} dir="auto">
      {text}
      {list.length > 0 && (
        <footer dir="rtl">
          <details>
            <summary>المصادر ({list.length})</summary>
            {list.map(s => <p key={s.index} dir="auto"><b>[{s.index}] {s.filename}{s.page ? ` — ص ${s.page}` : ""}</b><br />{s.snippet}</p>)}
          </details>
        </footer>
      )}
      {children}
    </div>
  );
}
