"use client";

import { useState } from "react";
import { Bubble } from "@/components/bubble";
import { attempt, Dialog, Head, Pending, Table, useLoad } from "@/components/ui";
import { api, when, type Message } from "@/lib/api";

type Conversation = { id: number; title: string; channel: string; external_user_id: string | null; updated_at: string };
type Gap = { question: string; channel: string; asked_at: string };
const CHANNEL: Record<string, string> = { widget: "الموقع", api: "API", dashboard: "لوحة التحكم" };

export default function Page() {
  const [open, setOpen] = useState<{ title: string; messages: Message[] }>();
  const { data, error, reload } = useLoad(() =>
    Promise.all([api<Conversation[]>("GET", "/insights/conversations"), api<Gap[]>("GET", "/insights/unanswered")]));
  if (!data) return <Pending error={error} reload={reload} />;
  const [conversations, gaps] = data;
  return (
    <>
      <Head title="محادثات العملاء" sub="المحادثات الواردة من موقعك ومن الـ API." />
      <section className="card">
        <h2>أسئلة لم يجد لها المساعد إجابة</h2>
        <p className="muted">ارفع ملفاً يجيب عنها ليرد عليها في المرة التالية.</p>
        <Table heads={["السؤال", "من", "الوقت"]} empty="لا توجد أسئلة بلا إجابة."
          rows={gaps.map((g, i) => ({ key: i, cells: [<span key="q" dir="auto">{g.question}</span>, CHANNEL[g.channel], when(g.asked_at)] }))} />
      </section>
      <section className="card">
        <h2>كل المحادثات</h2>
        <Table heads={["أول سؤال", "من", "العميل", "آخر رسالة", ""]} empty="لا توجد محادثات بعد. أضف الويدجت إلى موقعك من صفحة الربط."
          rows={conversations.map(c => ({
            key: c.id,
            cells: [<span key="t" dir="auto">{c.title}</span>, CHANNEL[c.channel], <span key="u" className="ltr small">{c.external_user_id?.slice(0, 12) ?? "—"}</span>, when(c.updated_at),
              <button key="b" className="link" onClick={() => attempt(async () =>
                setOpen({ title: c.title, messages: await api<Message[]>("GET", `/insights/conversations/${c.id}/messages`) }))}>عرض</button>],
          }))} />
      </section>
      {open && <Dialog title={open.title} onClose={() => setOpen(undefined)}>
        <div className="log">{open.messages.map(m => <Bubble key={m.id} role={m.role} text={m.content} sources={m.sources} />)}</div>
        <div className="row"><button className="btn" onClick={() => setOpen(undefined)}>إغلاق</button></div>
      </Dialog>}
    </>
  );
}
