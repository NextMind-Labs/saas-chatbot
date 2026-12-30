"use client";

import { useState } from "react";
import { attempt, Dialog, Form, Head, Pending, Table, Tag, toast, useLoad, useSession } from "@/components/ui";
import { api, type User } from "@/lib/api";

const ROLE = { owner: "المالك", admin: "مدير", member: "عضو" };

export default function Page() {
  const { user: me } = useSession();
  const [adding, setAdding] = useState(false);
  const [reset, setReset] = useState<User>();
  const { data: users, error, reload } = useLoad(() => api<User[]>("GET", "/users"));
  if (!users) return <Pending error={error} reload={reload} />;
  const editable = (u: User) => u.role !== "owner" && u.id !== me.id && (me.role === "owner" || u.role === "member");
  return (
    <>
      <Head title="الفريق"><button className="btn primary" onClick={() => setAdding(true)}>مستخدم جديد</button></Head>
      <section className="card">
        <Table heads={["الاسم", "البريد", "الصلاحية", "الحالة", ""]} empty="" rows={users.map(u => ({
          key: u.id,
          cells: [u.name, <span key="e" className="ltr">{u.email}</span>, ROLE[u.role], <Tag key="s" tone={u.is_active ? "ok" : "no"}>{u.is_active ? "يعمل" : "موقوف"}</Tag>,
            editable(u) && <div key="a" className="row">
              <button className="link" onClick={() => setReset(u)}>كلمة المرور</button>
              <button className="link" onClick={() => attempt(async () => { await api("PATCH", `/users/${u.id}`, { is_active: !u.is_active }); await reload(); })}>{u.is_active ? "إيقاف" : "تفعيل"}</button>
            </div>],
        }))} />
      </section>
      {adding && <Dialog title="مستخدم جديد" onClose={() => setAdding(false)}>
        <Form onSubmit={async f => { await api("POST", "/users", Object.fromEntries(f)); setAdding(false); await reload(); }}>
          <label>الاسم<input name="name" required minLength={2} /></label>
          <label>البريد الإلكتروني<input name="email" type="email" className="ltr" required /></label>
          <label>كلمة مرور مبدئية<input name="password" type="password" className="ltr" required minLength={10} autoComplete="new-password" /><small>10 أحرف على الأقل.</small></label>
          <label>الصلاحية<select name="role"><option value="member">عضو: المحادثة ومشاهدة الملفات</option>{me.role === "owner" && <option value="admin">مدير: كل الصلاحيات</option>}</select></label>
          <div className="row"><button className="btn primary">إضافة</button><button type="button" className="btn" onClick={() => setAdding(false)}>إلغاء</button></div>
        </Form>
      </Dialog>}
      {reset && <Dialog title={`كلمة مرور جديدة لـ ${reset.name}`} onClose={() => setReset(undefined)}>
        <Form onSubmit={async f => { await api("PATCH", `/users/${reset.id}`, { new_password: f.get("password") }); setReset(undefined); toast("تم التغيير، وأُغلقت كل جلساته."); }}>
          <label>كلمة المرور الجديدة<input name="password" type="password" className="ltr" required minLength={10} autoComplete="new-password" /></label>
          <div className="row"><button className="btn primary">حفظ</button><button type="button" className="btn" onClick={() => setReset(undefined)}>إلغاء</button></div>
        </Form>
      </Dialog>}
    </>
  );
}
