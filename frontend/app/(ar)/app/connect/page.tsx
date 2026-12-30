"use client";

import { useState } from "react";
import { attempt, Confirm, Dialog, Form, Head, Pending, Snippet, Table, Tag, toast, useLoad } from "@/components/ui";
import { api, when } from "@/lib/api";

type Widget = { id: number; name: string; title: string; public_key: string; allowed_origins: string[]; color: string; show_sources: boolean; starters: string[]; collect_leads: boolean; is_active: boolean };
type Key = { id: number; name: string; prefix: string; scopes: string[]; expires_at: string | null; last_used_at: string | null; revoked_at: string | null };
type Hook = { id: number; url: string; events: string[]; last_status: string | null };
type Modal =
  | { kind: "widget"; widget?: Widget } | { kind: "key" } | { kind: "hook" }
  | { kind: "secret"; title: string; text: string; value: string }
  | { kind: "confirm"; title: string; text: string; action: string; path: string };

const SCOPE: Record<string, string> = { chat: "المحادثة", "documents:read": "قراءة الملفات", "documents:write": "إضافة الملفات وحذفها" };
const EVENT: Record<string, string> = { "document.indexed": "ملف أصبح جاهزاً", "document.failed": "فشل ملف", "question.unanswered": "سؤال بلا إجابة", "lead.created": "طلب تواصل جديد" };
const isPast = (iso: string | null) => !!iso && Date.parse(iso) < Date.now();

export default function Page() {
  const [modal, setModal] = useState<Modal>();
  const close = () => setModal(undefined);
  const { data, error, reload } = useLoad(() =>
    Promise.all([api<Widget[]>("GET", "/widgets"), api<Key[]>("GET", "/api-keys"), api<Hook[]>("GET", "/webhooks")]));
  if (!data) return <Pending error={error} reload={reload} />;
  const [widgets, keys, hooks] = data;

  return (
    <>
      <Head title="الربط مع أنظمتك" sub="ويدجت للموقع، وAPI للخادم، وWebhooks للإشعارات." />

      <section className="card">
        <div className="card-head">
          <div><h2>ويدجت الموقع</h2><p className="muted">سطر واحد قبل <code className="ltr">&lt;/body&gt;</code> في أي موقع.</p></div>
          <button className="btn primary" onClick={() => setModal({ kind: "widget" })}>ويدجت جديد</button>
        </div>
        {!widgets.length && <p className="empty">أنشئ ويدجت لتحصل على الكود.</p>}
        {widgets.map(w => (
          <div key={w.id} className="widget">
            <div className="row">
              <b>{w.name}</b><Tag tone={w.is_active ? "ok" : "no"}>{w.is_active ? "يعمل" : "متوقف"}</Tag>
              <button className="link" onClick={() => setModal({ kind: "widget", widget: w })}>تعديل</button>
              <a className="link" href={`/demo/?key=${encodeURIComponent(w.public_key)}`} target="_blank" rel="noopener">معاينة</a>
              <button className="link danger" onClick={() => setModal({ kind: "confirm", title: "حذف الويدجت؟", text: "سيختفي من كل موقع يستخدمه.", action: "حذف الويدجت", path: `/widgets/${w.id}` })}>حذف</button>
            </div>
            <Snippet text={`<script src="${location.origin}/widget.js" data-key="${w.public_key}" async></script>`} />
          </div>
        ))}
      </section>

      <section className="card">
        <div className="card-head">
          <div><h2>مفاتيح الـ API</h2><p className="muted">تُستخدم من خادم الشركة فقط: ERP أو CRM أو تطبيق.</p></div>
          <button className="btn" onClick={() => setModal({ kind: "key" })}>مفتاح جديد</button>
        </div>
        <Table heads={["الاسم", "المفتاح", "الصلاحيات", "آخر استخدام", "الحالة", ""]} empty="لا توجد مفاتيح." rows={keys.map(k => ({
          key: k.id,
          cells: [k.name, <code key="p" className="ltr">{k.prefix}</code>, k.scopes.map(s => SCOPE[s]).join("، "), when(k.last_used_at),
            <Tag key="s" tone={k.revoked_at || isPast(k.expires_at) ? "no" : "ok"}>{k.revoked_at ? "ملغى" : isPast(k.expires_at) ? "منتهٍ" : "يعمل"}</Tag>,
            !k.revoked_at && <button key="r" className="link danger" onClick={() => setModal({ kind: "confirm", title: "إلغاء المفتاح؟", text: "أي نظام يستخدمه سيتوقف فوراً.", action: "إلغاء المفتاح", path: `/api-keys/${k.id}` })}>إلغاء</button>],
        }))} />
      </section>

      <section className="card">
        <div className="card-head">
          <div><h2>Webhooks</h2><p className="muted">نُبلغ نظامك عند وقوع حدث.</p></div>
          <button className="btn" onClick={() => setModal({ kind: "hook" })}>Webhook جديد</button>
        </div>
        <Table heads={["الرابط", "الأحداث", "آخر نتيجة", ""]} empty="لا توجد Webhooks." rows={hooks.map(w => ({
          key: w.id,
          cells: [<span key="u" className="ltr">{w.url}</span>, w.events.map(e => EVENT[e]).join("، "), w.last_status ?? "—",
            <div key="a" className="row">
              <button className="link" onClick={() => attempt(async () => { await api("POST", `/webhooks/${w.id}/test`); toast("أرسلنا حدثاً تجريبياً. حدّث الصفحة بعد ثوانٍ."); })}>تجربة</button>
              <button className="link danger" onClick={() => setModal({ kind: "confirm", title: "حذف الـ Webhook؟", text: w.url, action: "حذف", path: `/webhooks/${w.id}` })}>حذف</button>
            </div>],
        }))} />
      </section>

      {modal?.kind === "widget" && <Dialog key="widget" title={modal.widget ? "تعديل الويدجت" : "ويدجت جديد"} onClose={close}>
        <Form onSubmit={async f => {
          const w = modal.widget;
          await api(w ? "PUT" : "POST", w ? `/widgets/${w.id}` : "/widgets", {
            name: f.get("name"), title: f.get("title"), color: f.get("color"),
            allowed_origins: String(f.get("origins")).split(/\s+/).filter(Boolean),
            starters: String(f.get("starters")).split("\n").map(s => s.trim()).filter(Boolean),
            show_sources: f.has("show_sources"), collect_leads: f.has("collect_leads"), is_active: f.has("is_active"),
          });
          close(); await reload();
        }}>
          <label>اسم داخلي<input name="name" required minLength={2} defaultValue={modal.widget?.name ?? "الموقع الرئيسي"} /></label>
          <label>العنوان الظاهر للعميل<input name="title" required defaultValue={modal.widget?.title ?? "خدمة العملاء"} /></label>
          <label>المواقع المسموح لها
            <textarea name="origins" className="ltr" placeholder="https://www.example.com" defaultValue={modal.widget?.allowed_origins.join("\n")} />
            <small>موقع في كل سطر، مثل https://www.example.com. أي موقع آخر سيُرفض.</small>
          </label>
          <label>أسئلة جاهزة للزائر
            <textarea name="starters" dir="auto" placeholder={"ما أسعار الشحن؟\nكيف أسترجع منتجاً؟"} defaultValue={modal.widget?.starters.join("\n")} />
            <small>حتى 4 أسئلة، كل سؤال في سطر. تظهر كأزرار عند فتح المحادثة.</small>
          </label>
          <label>لون الويدجت<input name="color" type="color" defaultValue={modal.widget?.color ?? "#1e64d6"} /></label>
          <label className="check"><input type="checkbox" name="collect_leads" defaultChecked={modal.widget?.collect_leads ?? true} />طلب اسم الزائر ورقمه حين لا توجد إجابة</label>
          <label className="check"><input type="checkbox" name="show_sources" defaultChecked={modal.widget?.show_sources} />إظهار أسماء الملفات للعميل كمصدر</label>
          <label className="check"><input type="checkbox" name="is_active" defaultChecked={modal.widget?.is_active ?? true} />يعمل</label>
          <div className="row"><button className="btn primary">حفظ</button><button type="button" className="btn" onClick={close}>إلغاء</button></div>
        </Form>
      </Dialog>}

      {modal?.kind === "key" && <Dialog key="key" title="مفتاح API جديد" onClose={close}>
        <Form onSubmit={async f => {
          const scopes = f.getAll("scope");
          if (!scopes.length) throw new Error("اختر صلاحية واحدة على الأقل.");
          const { api_key } = await api<{ api_key: string }>("POST", "/api-keys", { name: f.get("name"), scopes, expires_in_days: Number(f.get("days")) || null });
          await reload();
          setModal({ kind: "secret", title: "انسخ المفتاح الآن", text: "لن يظهر مرة أخرى. احفظه على خادمك فقط، ولا تضعه في كود الموقع.", value: api_key });
        }}>
          <label>الاسم<input name="name" required minLength={2} placeholder="نظام الـ ERP" /></label>
          <p><b>الصلاحيات</b></p>
          {Object.entries(SCOPE).map(([k, t]) => <label key={k} className="check"><input type="checkbox" name="scope" value={k} defaultChecked={k === "chat"} />{t}</label>)}
          <label>ينتهي بعد (يوم)<input name="days" type="number" min={1} max={3650} /><small>اتركه فارغاً إن لم ترد أن ينتهي.</small></label>
          <div className="row"><button className="btn primary">إنشاء المفتاح</button><button type="button" className="btn" onClick={close}>إلغاء</button></div>
        </Form>
      </Dialog>}

      {modal?.kind === "hook" && <Dialog key="hook" title="Webhook جديد" onClose={close}>
        <Form onSubmit={async f => {
          const events = f.getAll("event");
          if (!events.length) throw new Error("اختر حدثاً واحداً على الأقل.");
          const { secret } = await api<{ secret: string }>("POST", "/webhooks", { url: f.get("url"), events });
          await reload();
          setModal({ kind: "secret", title: "مفتاح التوقيع", text: "استخدمه للتأكد من أن الطلب وارد منا. لن يظهر مرة أخرى.", value: secret });
        }}>
          <label>الرابط<input name="url" type="url" className="ltr" required placeholder="https://erp.example.com/webhook" /></label>
          {Object.entries(EVENT).map(([k, t]) => <label key={k} className="check"><input type="checkbox" name="event" value={k} defaultChecked />{t}</label>)}
          <div className="row"><button className="btn primary">إضافة</button><button type="button" className="btn" onClick={close}>إلغاء</button></div>
        </Form>
      </Dialog>}

      {modal?.kind === "secret" && <Dialog key="secret" title={modal.title} onClose={close}>
        <p>{modal.text}</p><Snippet text={modal.value} />
        <div className="row"><button className="btn primary" onClick={close}>حفظته</button></div>
      </Dialog>}

      {modal?.kind === "confirm" && <Confirm key="confirm" title={modal.title} text={modal.text} action={modal.action} onClose={close}
        run={async () => { await api("DELETE", modal.path); await reload(); }} />}
    </>
  );
}
