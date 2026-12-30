"use client";

import Link from "next/link";
import { useState } from "react";
import { attempt, Confirm, Head, Pending, Tag, useLoad } from "@/components/ui";
import { api, when } from "@/lib/api";

type Lead = { id: number; name: string; contact: string; note: string; is_done: boolean; created_at: string };

/** A link that starts the call or the mail, when the contact looks like one. */
function contactLink(contact: string) {
  if (/^\S+@\S+\.\S+$/.test(contact)) return `mailto:${contact}`;
  const digits = contact.replace(/[^\d+]/g, "");
  return digits.length >= 8 ? `tel:${digits}` : undefined;
}

export default function Page() {
  const [removing, setRemoving] = useState<Lead>();
  const { data: leads, error, reload } = useLoad(() => api<Lead[]>("GET", "/leads"));
  if (!leads) return <Pending error={error} reload={reload} />;
  return (
    <>
      <Head title="طلبات التواصل" sub="زوار تركوا بياناتهم في المحادثة ليتواصل معهم فريقك." />
      <section className="card">
        {!leads.length && <p className="empty">لا توجد طلبات بعد. تظهر هنا حين يترك زائر رقمه من <Link href="/app/connect/">الويدجت</Link>.</p>}
        {leads.map(l => (
          <div className="ask-row" key={l.id}>
            <div>
              <b dir="auto">{l.name}</b> <Tag tone={l.is_done ? undefined : "ok"}>{l.is_done ? "تم التواصل" : "جديد"}</Tag>
              <p><a className="ltr" href={contactLink(l.contact)}>{l.contact}</a></p>
              {l.note && <p className="muted" dir="auto">{l.note}</p>}
              <p className="muted small">{when(l.created_at)}</p>
            </div>
            <div className="row">
              <button className="btn" onClick={() => attempt(async () => { await api("PATCH", `/leads/${l.id}`, { is_done: !l.is_done }); await reload(); })}>{l.is_done ? "إعادة فتح" : "تم التواصل"}</button>
              <button className="link danger" onClick={() => setRemoving(l)}>حذف</button>
            </div>
          </div>
        ))}
      </section>
      {removing && <Confirm title="حذف الطلب؟" text={`ستُحذف بيانات ${removing.name} نهائياً.`} action="حذف الطلب" onClose={() => setRemoving(undefined)}
        run={async () => { await api("DELETE", `/leads/${removing.id}`); await reload(); }} />}
    </>
  );
}
