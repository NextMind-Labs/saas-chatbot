"use client";

import { useState } from "react";
import { attempt, Confirm, Dialog, Form, Head, Pending, toast, useLoad } from "@/components/ui";
import { api, when } from "@/lib/api";

type Gap = { message_id: number; question: string; channel: string; asked_at: string };
type Entry = { id: number; question: string; answer: string; updated_at: string };
type Editing = { entry?: Entry; gap?: Gap };

export default function Page() {
  const [editing, setEditing] = useState<Editing>();
  const [removing, setRemoving] = useState<Entry>();
  const { data, error, reload } = useLoad(() =>
    Promise.all([api<Gap[]>("GET", "/insights/unanswered"), api<Entry[]>("GET", "/answers")]));
  if (!data) return <Pending error={error} reload={reload} />;
  const [all, entries] = data;
  // the same question asked twice is one thing to answer
  const seen = new Map<string, Gap & { times: number }>();
  for (const g of all) {
    const known = seen.get(g.question);
    if (known) known.times++; else seen.set(g.question, { ...g, times: 1 });
  }
  const gaps = [...seen.values()].sort((a, b) => b.times - a.times);

  return (
    <>
      <Head title="علّم المساعد" sub="اكتب الرد مرة واحدة، ويجيب به كل من يسأل بعد ذلك.">
        <button className="btn primary" onClick={() => setEditing({})}>سؤال وجواب جديد</button>
      </Head>
      <section className="card">
        <h2>أسئلة تنتظر ردك</h2>
        {!gaps.length && <p className="empty">لا توجد أسئلة بلا إجابة.</p>}
        {gaps.map(g => (
          <div className="ask-row" key={g.message_id}>
            <div><b dir="auto">{g.question}</b><p className="muted small">{g.times > 1 ? `سُئل ${g.times} مرات، آخرها ` : ""}{when(g.asked_at)}</p></div>
            <div className="row">
              <button className="btn" onClick={() => setEditing({ gap: g })}>اكتب الرد</button>
              <button className="link" onClick={() => attempt(async () => { await api("POST", `/answers/dismiss/${g.message_id}`); await reload(); })}>تجاهل</button>
            </div>
          </div>
        ))}
      </section>
      <section className="card">
        <h2>ما علّمته له</h2>
        {!entries.length && <p className="empty">ردودك ستظهر هنا.</p>}
        {entries.map(e => (
          <div className="ask-row" key={e.id}>
            <div><b dir="auto">{e.question}</b><p className="muted" dir="auto">{e.answer}</p></div>
            <div className="row">
              <button className="link" onClick={() => setEditing({ entry: e })}>تعديل</button>
              <button className="link danger" onClick={() => setRemoving(e)}>حذف</button>
            </div>
          </div>
        ))}
      </section>
      {editing && <Dialog title={editing.entry ? "تعديل الرد" : "علّم المساعد رداً"} onClose={() => setEditing(undefined)}>
        <Form onSubmit={async f => {
          const body = { question: f.get("question"), answer: f.get("answer"), message_id: editing.gap?.message_id };
          await api(editing.entry ? "PUT" : "POST", editing.entry ? `/answers/${editing.entry.id}` : "/answers", body);
          setEditing(undefined); toast("تم الحفظ. سيعرفه المساعد خلال لحظات."); await reload();
        }}>
          <label>السؤال<input name="question" dir="auto" required minLength={3} maxLength={500} defaultValue={editing.entry?.question ?? editing.gap?.question} /></label>
          <label>الرد<textarea name="answer" dir="auto" required minLength={2} maxLength={3000} defaultValue={editing.entry?.answer} autoFocus /><small>اكتبه كما تريد أن يقرأه العميل، بالأرقام والشروط.</small></label>
          <div className="row"><button className="btn primary">حفظ</button><button type="button" className="btn" onClick={() => setEditing(undefined)}>إلغاء</button></div>
        </Form>
      </Dialog>}
      {removing && <Confirm title="حذف الرد؟" text={`لن يجيب المساعد بعد ذلك عن: "${removing.question}"`} action="حذف الرد" onClose={() => setRemoving(undefined)}
        run={async () => { await api("DELETE", `/answers/${removing.id}`); await reload(); }} />}
    </>
  );
}
