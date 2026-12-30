"use client";

import Link from "next/link";
import { useState } from "react";
import { attempt, Head, Pending, useLoad, useSession } from "@/components/ui";
import { api, fileSize, num, seconds } from "@/lib/api";

type Overview = {
  messages_this_month: number; monthly_messages: number; documents: number; max_documents: number;
  storage_bytes: number; max_storage_mb: number; unanswered_30d: number; average_answer_ms: number | null;
  feedback_up: number; feedback_down: number;
};
type Model = { name: string; installed: boolean };
type Health = { ready: boolean; llm_model: Model; embedding_model: Model };
type SelfTest = { llm: { model: string; latency_ms: number }; embedding: { latency_ms: number } };

export default function Page() {
  const { tenant } = useSession();
  const [test, setTest] = useState<SelfTest>();
  const [busy, setBusy] = useState(false);
  const { data, error, reload } = useLoad(() =>
    Promise.all([api<Overview>("GET", "/insights/overview"), api<Health>("GET", "/ai/health")]));
  if (!data) return <Pending error={error} reload={reload} />;
  const [o, ai] = data;
  const missing = [ai.llm_model, ai.embedding_model].filter(m => !m.installed).map(m => m.name).join(" و ");

  return (
    <>
      <Head title="نظرة عامة" sub={tenant.name} />
      {!ai.ready && <div className="notice bad">المساعد لن يستطيع الرد: Ollama متوقف أو النموذج غير مثبّت ({missing}).</div>}
      {!o.documents && <div className="notice">ابدأ <Link href="/app/documents/">برفع أول ملف</Link>. المساعد يجيب من ملفاتك فقط.</div>}
      <div className="stats">
        <div><span className="muted">رسائل هذا الشهر</span><b>{num(o.messages_this_month)}</b><progress value={o.messages_this_month} max={o.monthly_messages} aria-label="رسائل هذا الشهر" /><span className="muted small">من {num(o.monthly_messages)}</span></div>
        <div><span className="muted">الملفات</span><b>{num(o.documents)}</b><progress value={o.documents} max={o.max_documents} aria-label="الملفات" /><span className="muted small">من {num(o.max_documents)}</span></div>
        <div><span className="muted">التخزين</span><b>{fileSize(o.storage_bytes)}</b><progress value={o.storage_bytes} max={o.max_storage_mb * 1048576} aria-label="التخزين" /><span className="muted small">من {num(o.max_storage_mb)} م.ب</span></div>
        <div><span className="muted">متوسط وقت الرد</span><b>{o.average_answer_ms ? seconds(o.average_answer_ms) : "—"}</b><span className="muted small">آخر 30 يوماً، دون الردود الفورية</span></div>
        <div><span className="muted">أسئلة بلا إجابة</span><b>{num(o.unanswered_30d)}</b><span className="small"><Link href="/app/customers/">راجعها وارفع ما ينقص</Link></span></div>
        <div><span className="muted">تقييم الردود</span><b>{num(o.feedback_up)} / {num(o.feedback_down)}</b><span className="muted small">مفيد / غير مفيد</span></div>
      </div>
      <section className="card">
        <div className="card-head">
          <div><h2>سرعة النموذج</h2><p className="muted">سؤال قصير حقيقي لقياس الوقت. أول مرة أبطأ لأن النموذج يُحمَّل في الذاكرة.</p></div>
          <button className="btn" disabled={busy} onClick={async () => {
            setBusy(true);
            await attempt(async () => setTest(await api<SelfTest>("POST", "/ai/selftest")));
            setBusy(false);
          }}>{busy ? "جارٍ القياس…" : "قياس السرعة"}</button>
        </div>
        <p>النموذج: <span className="ltr">{ai.llm_model.name}</span>{test && <>. الرد: {seconds(test.llm.latency_ms)}، والبحث: {seconds(test.embedding.latency_ms)}.</>}</p>
      </section>
    </>
  );
}
