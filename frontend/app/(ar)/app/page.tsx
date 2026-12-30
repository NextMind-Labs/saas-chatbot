"use client";

import Link from "next/link";
import { useState } from "react";
import { CountUp } from "@/components/reveal";
import { attempt, Head, Pending, useLoad, useSession } from "@/components/ui";
import { api, fileSize, num, seconds } from "@/lib/api";

type Step = "knowledge" | "tried" | "personality" | "widget" | "live";
type Overview = {
  messages_this_month: number; monthly_messages: number; documents: number; max_documents: number;
  storage_bytes: number; max_storage_mb: number; unanswered_30d: number; average_answer_ms: number | null;
  feedback_up: number; feedback_down: number; new_leads: number; setup: Record<Step, boolean>;
};
type Day = { day: string; answered: number; unanswered: number };
type Model = { name: string; installed: boolean };
type Health = { ready: boolean; llm_model: Model; embedding_model: Model };
type SelfTest = { llm: { latency_ms: number }; embedding: { latency_ms: number } };

const STEPS: [Step, string, string, string][] = [
  ["knowledge", "أضف معلومات شركتك", "/app/sources/", "إضافة"],
  ["tried", "اسأل المساعد أول سؤال", "/app/chat/", "جرّب"],
  ["personality", "اكتب الترحيب ورقم الدعم", "/app/settings/", "اكتب"],
  ["widget", "أنشئ ويدجت لموقعك", "/app/connect/", "أنشئ"],
  ["live", "استقبل أول محادثة من الموقع", "/app/connect/", "انسخ الكود"],
];

function FirstSteps({ setup }: { setup: Record<Step, boolean> }) {
  const done = STEPS.filter(s => setup[s[0]]).length;
  const next = STEPS.find(s => !setup[s[0]])?.[0];
  if (!next) return null;
  return (
    <section className="card start">
      <div>
        <h2>{done ? "أنت على الطريق" : "ابدأ من هنا"}</h2>
        <p className="muted">خمس خطوات ليرد المساعد على عملائك. تُعلَّم وحدها حين تنجزها.</p>
        <progress value={done} max={STEPS.length} aria-label="خطوات البداية" />
        <span className="muted small">{num(done)} من {num(STEPS.length)}</span>
      </div>
      <ol>
        {STEPS.map(([key, label, href, action]) => (
          <li key={key} className={setup[key] ? "done" : key === next ? "next" : undefined}>
            {label}{key === next && <Link className="btn primary" href={href}>{action}</Link>}
            {setup[key] && <span className="small">تم</span>}
          </li>
        ))}
      </ol>
    </section>
  );
}

function DailyChart({ days }: { days: Day[] }) {
  const max = Math.max(4, ...days.map(d => d.answered + d.unanswered));
  const total = days.reduce((n, d) => n + d.answered + d.unanswered, 0);
  const width = 700, height = 160, slot = width / days.length;
  return (
    <section className="card">
      <div className="card-head">
        <div><h2>الردود اليومية</h2><p className="muted">آخر {num(days.length)} يوماً: {num(total)} رد</p></div>
        <div className="legend"><span>أُجيب</span><span className="no">بلا إجابة</span></div>
      </div>
      <svg className="chart" viewBox={`0 0 ${width} 190`} role="img" aria-label={`${total} رد في آخر ${days.length} يوماً`} direction="ltr">
        <line x1="0" x2={width} y1={height} y2={height} />
        {days.map((d, i) => {
          const yes = (d.answered / max) * (height - 12), no = (d.unanswered / max) * (height - 12);
          const x = i * slot + slot * .22, w = slot * .56;
          const date = new Date(d.day + "T12:00:00Z");
          return (
            <g key={d.day}>
              <title>{`${date.toLocaleDateString("ar-EG-u-nu-latn", { day: "numeric", month: "long" })}: ${d.answered} أُجيب، ${d.unanswered} بلا إجابة`}</title>
              {yes > 0 && <rect className="yes" x={x} width={w} y={height - yes} height={yes} rx="4" />}
              {no > 0 && <rect className="no" x={x} width={w} y={height - yes - no - (yes ? 2 : 0)} height={no} rx="4" />}
              {(days.length - 1 - i) % 2 === 0 && <text x={i * slot + slot / 2} y="180">{date.getUTCDate()}/{date.getUTCMonth() + 1}</text>}
            </g>
          );
        })}
      </svg>
    </section>
  );
}

export default function Page() {
  const { tenant } = useSession();
  const [test, setTest] = useState<SelfTest>();
  const [busy, setBusy] = useState(false);
  const { data, error, reload } = useLoad(() => Promise.all([
    api<Overview>("GET", "/insights/overview"), api<Health>("GET", "/ai/health"), api<Day[]>("GET", "/insights/daily"),
  ]));
  if (!data) return <Pending error={error} reload={reload} />;
  const [o, ai, days] = data;
  const missing = [ai.llm_model, ai.embedding_model].filter(m => !m.installed).map(m => m.name).join(" و ");

  return (
    <>
      <Head title="نظرة عامة" sub={tenant.name} />
      {!ai.ready && <div className="notice bad">المساعد لن يستطيع الرد: Ollama متوقف أو النموذج غير مثبّت ({missing}).</div>}
      <FirstSteps setup={o.setup} />
      <div className="stats">
        <div><span className="muted">طلبات تواصل جديدة</span><b><CountUp value={o.new_leads} format={num} /></b><span className="small"><Link href="/app/leads/">اتصل بهم</Link></span></div>
        <div><span className="muted">أسئلة بلا إجابة</span><b><CountUp value={o.unanswered_30d} format={num} /></b><span className="small"><Link href="/app/answers/">علّم المساعد إجاباتها</Link></span></div>
        <div><span className="muted">متوسط وقت الرد</span><b>{o.average_answer_ms ? seconds(o.average_answer_ms) : "—"}</b><span className="muted small">آخر 30 يوماً، دون الردود الفورية</span></div>
        <div><span className="muted">رسائل هذا الشهر</span><b><CountUp value={o.messages_this_month} format={num} /></b><progress value={o.messages_this_month} max={o.monthly_messages} aria-label="رسائل هذا الشهر" /><span className="muted small">من {num(o.monthly_messages)}</span></div>
        <div><span className="muted">الملفات</span><b><CountUp value={o.documents} format={num} /></b><progress value={o.documents} max={o.max_documents} aria-label="الملفات" /><span className="muted small">من {num(o.max_documents)}، والمساحة {fileSize(o.storage_bytes)}</span></div>
        <div><span className="muted">تقييم الردود</span><b>{num(o.feedback_up)} / {num(o.feedback_down)}</b><span className="muted small">مفيد / غير مفيد</span></div>
      </div>
      <DailyChart days={days} />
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
