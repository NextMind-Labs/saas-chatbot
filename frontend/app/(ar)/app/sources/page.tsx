"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { attempt, Confirm, Dialog, Form, Head, Pending, Snippet, Tag, useLoad } from "@/components/ui";
import { api, explain, num, when } from "@/lib/api";

type Site = {
  id: number; url: string; exclude_paths: string[]; every_hours: number; status: string;
  last_error: string | null; last_synced_at: string | null;
  last_result: { pages: number; changed: number; removed: number; failed: number } | null;
};
const STATUS: Record<string, [string, "ok" | "wait" | "no"]> = {
  queued: ["في الانتظار", "wait"], running: ["تتم قراءته", "wait"], ok: ["محدّث", "ok"], failed: ["توقف", "no"],
};
const EVERY: [number, string][] = [[1, "كل ساعة"], [6, "كل 6 ساعات"], [24, "كل يوم"], [168, "كل أسبوع"]];

export default function Page() {
  const [form, setForm] = useState<Site | "new">();
  const [removing, setRemoving] = useState<Site>();
  const { data: sites, error, reload } = useLoad(() => api<Site[]>("GET", "/sources/websites"));
  const busy = sites?.some(s => s.status === "queued" || s.status === "running");
  useEffect(() => {
    if (!busy) return;
    const timer = setInterval(reload, 3000);
    return () => clearInterval(timer);
  }, [busy, reload]);
  if (!sites) return <Pending error={error} reload={reload} />;
  const editing = form && form !== "new" ? form : undefined;

  return (
    <>
      <Head title="المصادر التلقائية" sub="اربطها مرة واحدة، ويحدّث المساعد معلوماته وحده دون رفع ملفات." />

      <section className="card">
        <div className="card-head">
          <div><h2>موقع الشركة</h2><p className="muted">يقرأ الصفحات العامة، ويعيد قراءتها في الموعد الذي تختاره.</p></div>
          <button className="btn primary" onClick={() => setForm("new")}>إضافة موقع</button>
        </div>
        {!sites.length && <p className="empty">أضف عنوان موقعك، وستصبح صفحاته جاهزة خلال دقائق.</p>}
        {sites.map(s => (
          <div key={s.id} className="widget">
            <div className="row">
              <b className="ltr">{s.url.replace(/^https?:\/\//, "")}</b>
              <Tag tone={STATUS[s.status]?.[1]}>{STATUS[s.status]?.[0]}</Tag>
              <button className="link" onClick={() => attempt(async () => { await api("POST", `/sources/websites/${s.id}/sync`); await reload(); })}>تحديث الآن</button>
              <button className="link" onClick={() => setForm(s)}>تعديل</button>
              <button className="link danger" onClick={() => setRemoving(s)}>إزالة</button>
            </div>
            <p className="muted small">
              {EVERY.find(e => e[0] === s.every_hours)?.[1] ?? `كل ${num(s.every_hours)} ساعة`}
              {s.last_synced_at && <>، وآخر قراءة {when(s.last_synced_at)}</>}
              {s.last_result && !s.last_error && <>: {num(s.last_result.pages)} صفحة، تغيّر منها {num(s.last_result.changed)}</>}
              {!!s.last_result?.failed && !s.last_error && <>، وتعذّرت قراءة {num(s.last_result.failed)} وسيُعاد المحاولة</>}
            </p>
            {s.last_error && <p className="form-error">{explain(s.last_error)}</p>}
          </div>
        ))}
      </section>

      <section className="card">
        <div className="card-head"><div><h2>قاعدة بيانات الشركة</h2>
          <p className="muted">برنامج صغير يعمل بجوار قاعدة بياناتك. يقرأ فقط، ويرسل الجداول والأعمدة التي تختارها. كلمة مرور القاعدة تبقى عندك.</p></div></div>
        <ol className="numbered">
          <li>من <Link href="/app/connect/">الربط</Link> أنشئ مفتاح API بصلاحية «إضافة الملفات وحذفها».</li>
          <li>انسخ مجلد <code className="ltr">connector</code> إلى الجهاز الذي يصل إلى القاعدة، وشغّل:
            <Snippet text="python connect_database.py" /></li>
          <li>الصق المفتاح ورابط القاعدة، ثم اختر الجداول. يظل البرنامج يحدّثها ما دام يعمل.</li>
        </ol>
        <p className="notice">اختر ما يجوز لأي زائر أن يقرأه: المنتجات والأسعار والسياسات. لا ترسل بيانات العملاء أو الطلاب أو الطلبات.</p>
      </section>

      {form && <Dialog title={editing ? "تعديل الموقع" : "إضافة موقع"} onClose={() => setForm(undefined)}>
        <Form onSubmit={async f => {
          const body = { every_hours: Number(f.get("every")), exclude_paths: String(f.get("exclude")).split(/\s+/).filter(Boolean) };
          if (editing) await api("PATCH", `/sources/websites/${editing.id}`, body);
          else await api("POST", "/sources/websites", { ...body, url: f.get("url") });
          setForm(undefined); await reload();
        }}>
          {!editing && <label>عنوان الموقع<input name="url" className="ltr" required placeholder="https://www.example.com" /><small>أضف موقع شركتك فقط.</small></label>}
          <label>يُعاد القراءة<select name="every" defaultValue={editing?.every_hours ?? 6}>{EVERY.map(([h, t]) => <option key={h} value={h}>{t}</option>)}</select></label>
          <label>أقسام لا يقرؤها<textarea name="exclude" className="ltr" placeholder={"/blog\n/media"} defaultValue={editing?.exclude_paths.join("\n")} /><small>مسار في كل سطر. مفيد للأخبار والمقالات التي لا تخص خدمة العملاء.</small></label>
          <div className="row"><button className="btn primary">{editing ? "حفظ" : "إضافة وقراءة"}</button><button type="button" className="btn" onClick={() => setForm(undefined)}>إلغاء</button></div>
        </Form>
      </Dialog>}
      {removing && <Confirm title="إزالة الموقع؟" text="ستُحذف كل المعلومات التي قرأها المساعد منه." action="إزالة الموقع" onClose={() => setRemoving(undefined)}
        run={async () => { await api("DELETE", `/sources/websites/${removing.id}`); await reload(); }} />}
    </>
  );
}
