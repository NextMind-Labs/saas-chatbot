"use client";

import { useEffect, useRef, useState } from "react";
import { attempt, Confirm, Head, Pending, Table, Tag, toast, useLoad, useSession } from "@/components/ui";
import { api, fileSize, num, when, type Doc } from "@/lib/api";

const STATUS: Record<string, [string, "ok" | "wait" | "no" | undefined]> = {
  uploaded: ["مرفوع", undefined], queued: ["في الانتظار", "wait"], processing: ["تتم قراءته", "wait"],
  indexed: ["جاهز", "ok"], failed: ["فشل", "no"],
};

export default function Page() {
  const { admin } = useSession();
  const picker = useRef<HTMLInputElement>(null);
  const [removing, setRemoving] = useState<Doc>();
  const [uploading, setUploading] = useState(false);
  const { data: docs, error, reload } = useLoad(() => api<Doc[]>("GET", "/documents?limit=200"));
  const working = docs?.some(d => d.status === "queued" || d.status === "processing");

  useEffect(() => {
    if (!working) return;
    const timer = setInterval(reload, 3000);
    return () => clearInterval(timer);
  }, [working, reload]);

  const upload = async (files: FileList) => {
    setUploading(true);
    const failed: string[] = [];
    for (const file of files) {
      const form = new FormData();
      form.append("file", file);
      try { await api("POST", "/documents", form); } catch (e) { failed.push(`${file.name}: ${(e as Error).message}`); }
    }
    setUploading(false);
    if (picker.current) picker.current.value = "";
    toast(failed.length ? failed.join(" ") : "تم الرفع، وتتم القراءة الآن.");
    await reload();
  };

  if (!docs) return <Pending error={error} reload={reload} />;
  return (
    <>
      <Head title="الملفات" sub="ما يجيب منه المساعد: PDF وWord وExcel وCSV وTXT وMarkdown.">
        {admin && <button className="btn primary" disabled={uploading} onClick={() => picker.current?.click()}>{uploading ? "جارٍ الرفع…" : "رفع ملفات"}</button>}
        <input ref={picker} type="file" multiple hidden accept=".pdf,.docx,.txt,.md,.csv,.xlsx" onChange={e => e.target.files?.length && upload(e.target.files)} />
      </Head>
      <section className="card">
        <Table heads={["الملف", "الحالة", "الحجم", "الأجزاء", "أضيف في", ""]} empty="لا توجد ملفات بعد." rows={docs.map(d => ({
          key: d.id,
          cells: [
            <div key="n"><span dir="auto">{d.original_filename}</span>{d.error_message && <p className="muted small" dir="auto">{d.error_message}</p>}</div>,
            <Tag key="s" tone={STATUS[d.status]?.[1]}>{STATUS[d.status]?.[0] ?? d.status}</Tag>,
            fileSize(d.size_bytes), num(d.chunk_count), when(d.created_at),
            admin && <div key="a" className="row">
              <button className="link" onClick={() => attempt(async () => { await api("POST", `/documents/${d.id}/process`); await reload(); })}>إعادة القراءة</button>
              <button className="link danger" onClick={() => setRemoving(d)}>حذف</button>
            </div>,
          ],
        }))} />
      </section>
      {removing && <Confirm title="حذف الملف؟" text={`سيُحذف "${removing.original_filename}"، ولن يجيب المساعد منه بعد ذلك.`} action="حذف الملف"
        onClose={() => setRemoving(undefined)} run={async () => { await api("DELETE", `/documents/${removing.id}`); await reload(); }} />}
    </>
  );
}
