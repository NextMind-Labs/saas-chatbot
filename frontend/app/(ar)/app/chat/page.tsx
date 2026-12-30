"use client";

import { useEffect, useRef, useState } from "react";
import { Bubble } from "@/components/bubble";
import { attempt, Head } from "@/components/ui";
import { api, seconds, streamChat, type Answer } from "@/lib/api";

type Turn = { id: number; question: string; text: string; stage?: string; answer?: Answer; rated?: boolean };
const STAGE = { searching: "يبحث في الملفات…", waiting: "في الانتظار…", loading: "يُحمَّل النموذج في الذاكرة. أول مرة فقط، وقد تستغرق دقيقة…", writing: "يقرأ ويكتب الرد…" };

export default function Page() {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const conversation = useRef<number | null>(null);
  const chat = useRef(0); // guards against an answer landing in a newer conversation
  const log = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);

  useEffect(() => { log.current?.scrollTo(0, log.current.scrollHeight); }, [turns]);

  const ask = async () => {
    const q = question.trim();
    if (!q || busy) return;
    const id = Date.now(), current = chat.current;
    const change = (fn: (t: Turn) => Turn) => {
      if (chat.current === current) setTurns(all => all.map(t => (t.id === id ? fn(t) : t)));
    };
    setBusy(true); setQuestion("");
    setTurns(all => [...all, { id, question: q, text: "", stage: "…" }]);
    try {
      await streamChat({ question: q, conversation_id: conversation.current }, e => {
        if (e.event === "status") change(t => ({ ...t, stage: STAGE[e.data.stage] }));
        if (e.event === "token") change(t => ({ ...t, text: t.text + e.data.text, stage: undefined }));
        if (e.event === "done") {
          if (chat.current === current) conversation.current = e.data.conversation_id;
          change(t => ({ ...t, text: e.data.answer, answer: e.data, stage: undefined }));
        }
      });
    } catch (e) { change(t => ({ ...t, text: "", stage: (e as Error).message })); }
    if (chat.current === current) { setBusy(false); input.current?.focus(); }
  };

  const rate = (turn: Turn, value: 1 | -1) => attempt(async () => {
    await api("POST", `/chat/messages/${turn.answer!.message_id}/feedback`, { value });
    setTurns(all => all.map(t => (t.id === turn.id ? { ...t, rated: true } : t)));
  });

  return (
    <>
      <Head title="تجربة المساعد">
        <button className="btn" onClick={() => { chat.current++; conversation.current = null; setTurns([]); setBusy(false); }}>محادثة جديدة</button>
      </Head>
      <section className="card chat">
        <div className="log" ref={log} aria-live="polite">
          {!turns.length && <p className="empty">اسأل كما يسأل عميلك، وراجع الرد ومصدره.</p>}
          {turns.flatMap(t => [
            <Bubble key={`q${t.id}`} role="user" text={t.question} />,
            <Bubble key={`a${t.id}`} role="assistant" text={t.text || t.stage || ""} sources={t.answer?.sources}>
              {t.answer && <footer dir="rtl">
                {seconds(t.answer.latency_ms)}{t.answer.cached && "، رد محفوظ"}{" "}
                {t.rated ? "شكراً على التقييم." : <><button className="link" onClick={() => rate(t, 1)}>مفيد</button><button className="link" onClick={() => rate(t, -1)}>غير مفيد</button></>}
              </footer>}
            </Bubble>,
          ])}
        </div>
        <form className="ask" onSubmit={e => { e.preventDefault(); void ask(); }}>
          <textarea ref={input} value={question} onChange={e => setQuestion(e.target.value)} placeholder="اكتب سؤالك" aria-label="السؤال" maxLength={2000} dir="auto"
            onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void ask(); } }} />
          <button className="btn primary" disabled={busy}>إرسال</button>
        </form>
      </section>
    </>
  );
}
