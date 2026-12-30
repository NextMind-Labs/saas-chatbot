"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import type { Tenant, User } from "@/lib/api";

/* ---- who is signed in ---- */
export type Session = { user: User; tenant: Tenant; admin: boolean; setTenant: (t: Tenant) => void };
export const SessionContext = createContext<Session | null>(null);
export const useSession = () => useContext(SessionContext)!;

/* ---- short messages ---- */
let show: (text: string) => void = () => {};
export const toast = (text: string) => show(text);
export function Toaster() {
  const [text, setText] = useState("");
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    show = value => { setText(value); clearTimeout(timer); timer = setTimeout(() => setText(""), 4500); };
    return () => clearTimeout(timer);
  }, []);
  return <div role="status" aria-live="polite">{text && <div className="toast">{text}</div>}</div>;
}

/** Runs an action and shows its error, if any. */
export async function attempt(action: () => Promise<unknown>) {
  try { await action(); } catch (e) { toast((e as Error).message); }
}

/* ---- loading ---- */
export function useLoad<T>(load: () => Promise<T>) {
  const loader = useRef(load);
  useEffect(() => { loader.current = load; });
  const [data, setData] = useState<T>();
  const [error, setError] = useState("");
  const reload = useCallback(async () => {
    try { setData(await loader.current()); setError(""); } catch (e) { setError((e as Error).message); }
  }, []);
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => { void reload(); }, [reload]);
  return { data, error, reload };
}

export function Pending({ error, reload }: { error: string; reload: () => void }) {
  return error
    ? <div className="notice bad">{error} <button className="link" onClick={reload}>حاول مرة أخرى</button></div>
    : <p className="empty" role="status">جارٍ التحميل…</p>;
}

/* ---- building blocks ---- */
export function Head({ title, sub, children }: { title: string; sub?: string; children?: React.ReactNode }) {
  return (
    <div className="head">
      <div><h1>{title}</h1>{sub && <p className="muted">{sub}</p>}</div>
      <div className="row">{children}</div>
    </div>
  );
}

export function Table({ heads, rows, empty }: { heads: string[]; rows: { key: React.Key; cells: React.ReactNode[] }[]; empty: string }) {
  if (!rows.length) return <p className="empty">{empty}</p>;
  return (
    <div className="scroll">
      <table>
        <thead><tr>{heads.map((h, i) => <th key={i} scope="col">{h}</th>)}</tr></thead>
        <tbody>{rows.map(r => <tr key={r.key}>{r.cells.map((c, i) => <td key={i}>{c}</td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}

export function Dialog({ title, onClose, children }: { title: string; onClose: () => void; children: React.ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { const d = ref.current; if (d && !d.open) d.showModal(); }, []);
  return <dialog ref={ref} onClose={onClose} aria-label={title}><h2>{title}</h2>{children}</dialog>;
}

export function Confirm({ title, text, action, run, onClose }:
  { title: string; text: string; action: string; run: () => Promise<unknown>; onClose: () => void }) {
  return (
    <Dialog title={title} onClose={onClose}>
      <p>{text}</p>
      <div className="row">
        <button className="btn danger" onClick={() => attempt(async () => { await run(); onClose(); })}>{action}</button>
        <button className="btn" onClick={onClose}>إلغاء</button>
      </div>
    </Dialog>
  );
}

/** A form that blocks double submits and shows the server's reason when it fails. */
export function Form({ onSubmit, children, className }:
  { onSubmit: (data: FormData, form: HTMLFormElement) => Promise<unknown>; children: React.ReactNode; className?: string }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return (
    <form className={className} onSubmit={async e => {
      e.preventDefault();
      if (busy) return;
      const form = e.currentTarget;
      setBusy(true); setError("");
      try { await onSubmit(new FormData(form), form); }
      catch (err) { setError((err as Error).message); }
      finally { setBusy(false); }
    }}>
      {error && <div className="form-error" role="alert">{error}</div>}
      <fieldset disabled={busy}>{children}</fieldset>
    </form>
  );
}

export function Snippet({ text }: { text: string }) {
  const [done, setDone] = useState(false);
  return (
    <div className="snippet">
      <pre>{text}</pre>
      <button type="button" className="btn" onClick={async () => {
        try { await navigator.clipboard.writeText(text); setDone(true); setTimeout(() => setDone(false), 2000); }
        catch { toast("النسخ غير متاح هنا. حدّد النص وانسخه."); }
      }}>{done ? "تم النسخ" : "نسخ"}</button>
    </div>
  );
}

export const Tag = ({ tone, children }: { tone?: "ok" | "wait" | "no"; children: React.ReactNode }) =>
  <span className={`tag ${tone ?? ""}`}>{children}</span>;
