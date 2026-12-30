"use client";

import { useRouter } from "next/navigation";
import { attempt, Form, Head, Table, toast, useLoad, useSession } from "@/components/ui";
import { api, token, when, type Tenant } from "@/lib/api";

type Log = { action: string; target: string | null; user: string | null; at: string };

export default function Page() {
  const router = useRouter();
  const { tenant, admin, setTenant } = useSession();
  const { data: logs, reload } = useLoad(() => (admin ? api<Log[]>("GET", "/insights/audit-logs?limit=50") : Promise.resolve([])));
  return (
    <>
      <Head title="الإعدادات" />
      {admin && <section className="card">
        <div className="card-head"><h2>شخصية المساعد</h2></div>
        <Form onSubmit={async f => { setTenant(await api<Tenant>("PATCH", "/tenants/me", Object.fromEntries(f))); toast("تم الحفظ."); await reload(); }}>
          <div className="grid2">
            <label>اسم الشركة<input name="name" required minLength={2} defaultValue={tenant.name} /></label>
            <label>الاسم الذي يتحدث به المساعد<input name="assistant_name" maxLength={80} defaultValue={tenant.assistant_name} /><small>إن تُرك فارغاً يُستخدم اسم الشركة.</small></label>
            <label>رسالة الترحيب<input name="welcome_message" maxLength={500} defaultValue={tenant.welcome_message} /></label>
            <label>وسيلة التواصل مع الدعم<input name="support_contact" maxLength={200} placeholder="واتساب: 0100…" defaultValue={tenant.support_contact} /><small>تظهر حين لا يجد المساعد إجابة.</small></label>
          </div>
          <label>تعليمات الأسلوب<textarea name="instructions" maxLength={1000} defaultValue={tenant.instructions} /><small>مثل: ردود قصيرة وودودة. اجعلها مختصرة ليبقى الرد سريعاً.</small></label>
          <button className="btn primary">حفظ</button>
        </Form>
      </section>}
      <section className="card">
        <div className="card-head"><h2>كلمة المرور</h2></div>
        <Form onSubmit={async (f, form) => {
          token.set((await api<{ access_token: string }>("POST", "/auth/change-password", Object.fromEntries(f))).access_token);
          form.reset(); toast("تم التغيير، وأُغلقت الجلسات على الأجهزة الأخرى.");
        }}>
          <div className="grid2">
            <label>الحالية<input name="current_password" type="password" className="ltr" required autoComplete="current-password" /></label>
            <label>الجديدة<input name="new_password" type="password" className="ltr" required minLength={10} autoComplete="new-password" /></label>
          </div>
          <div className="row">
            <button className="btn primary">تغيير كلمة المرور</button>
            <button type="button" className="btn" onClick={() => attempt(async () => { await api("POST", "/auth/logout-all"); token.set(null); router.replace("/login/"); })}>خروج من كل الأجهزة</button>
          </div>
        </Form>
      </section>
      {admin && <section className="card">
        <div className="card-head"><h2>سجل النشاط</h2></div>
        <Table heads={["الحدث", "التفاصيل", "المستخدم", "الوقت"]} empty="لا يوجد نشاط بعد." rows={(logs ?? []).map((l, i) => ({
          key: i, cells: [<code key="a" className="ltr">{l.action}</code>, l.target ?? "—", <span key="u" className="ltr">{l.user ?? "—"}</span>, when(l.at)],
        }))} />
      </section>}
    </>
  );
}
