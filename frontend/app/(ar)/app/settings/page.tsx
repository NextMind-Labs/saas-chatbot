"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { attempt, Dialog, Form, Head, Table, toast, useLoad, useSession } from "@/components/ui";
import { api, token, when, type Tenant, type User } from "@/lib/api";

type Log = { action: string; target: string | null; user: string | null; at: string };

function TwoStep() {
  const { data: me, reload } = useLoad(() => api<User>("GET", "/users/me"));
  const [setup, setSetup] = useState<{ secret: string; uri: string }>();
  const [closing, setClosing] = useState(false);
  const code = <label>الرمز<input name="code" className="ltr" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9 ]{6,7}" required /></label>;
  return (
    <section className="card">
      <div className="card-head">
        <div><h2>التحقق بخطوتين</h2><p className="muted">رمز من هاتفك مع كلمة المرور، فلا يكفي أن تُسرق كلمة المرور وحدها.</p></div>
        {me && (me.mfa_enabled
          ? <button className="btn" onClick={() => setClosing(true)}>إيقاف</button>
          : <button className="btn primary" onClick={() => attempt(async () => setSetup(await api("POST", "/auth/mfa/setup")))}>تفعيل</button>)}
      </div>
      {me?.mfa_enabled && <p>مفعّل على حسابك.</p>}
      {setup && <Dialog title="تفعيل التحقق بخطوتين" onClose={() => setSetup(undefined)}>
        <p>افتح Google Authenticator أو أي تطبيق مصادقة، واختر إضافة حساب بمفتاح، والصق المفتاح:</p>
        <div className="mfa-key">{setup.secret.replace(/(.{4})/g, "$1 ").trim()}</div>
        <p className="small"><a href={setup.uri}>أو افتحه مباشرة من الهاتف</a></p>
        <Form onSubmit={async f => { await api("POST", "/auth/mfa/enable", { code: f.get("code") }); setSetup(undefined); toast("تم التفعيل."); await reload(); }}>
          {code}<div className="row"><button className="btn primary">تأكيد</button><button type="button" className="btn" onClick={() => setSetup(undefined)}>إلغاء</button></div>
        </Form>
      </Dialog>}
      {closing && <Dialog title="إيقاف التحقق بخطوتين" onClose={() => setClosing(false)}>
        <Form onSubmit={async f => { await api("POST", "/auth/mfa/disable", Object.fromEntries(f)); setClosing(false); toast("تم الإيقاف."); await reload(); }}>
          <label>كلمة المرور<input name="password" type="password" className="ltr" required autoComplete="current-password" /></label>
          {code}<div className="row"><button className="btn danger">إيقاف</button><button type="button" className="btn" onClick={() => setClosing(false)}>إلغاء</button></div>
        </Form>
      </Dialog>}
    </section>
  );
}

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
      <TwoStep />
      {admin && <section className="card">
        <div className="card-head"><h2>سجل النشاط</h2></div>
        <Table heads={["الحدث", "التفاصيل", "المستخدم", "الوقت"]} empty="لا يوجد نشاط بعد." rows={(logs ?? []).map((l, i) => ({
          key: i, cells: [<code key="a" className="ltr">{l.action}</code>, l.target ?? "—", <span key="u" className="ltr">{l.user ?? "—"}</span>, when(l.at)],
        }))} />
      </section>}
    </>
  );
}
