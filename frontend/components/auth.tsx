"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, token } from "@/lib/api";
import { site, whatsappLink } from "@/lib/site";
import { Logo } from "./logo";
import { Form } from "./ui";

const CODE_NEEDED = "اكتب رمز التحقق من تطبيق المصادقة.";

export function AuthPage({ mode }: { mode: "login" | "register" }) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [needsCode, setNeedsCode] = useState(false);
  const [expired, setExpired] = useState(false);
  const register = mode === "register";

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setExpired(new URLSearchParams(location.search).has("expired"));
    api<{ registration_open: boolean }>("GET", "/auth/options").then(o => setOpen(o.registration_open)).catch(() => {});
  }, []);

  return (
    <div className="auth">
      <aside>
        <a href="/" aria-label={site.product.ar}><Logo /></a>
        <h2>عملاؤك يسألون.<br />ملفاتك تجيب.</h2>
        <p>من تطوير <a href={site.companyUrl}>{site.company}</a></p>
      </aside>
      <main>
        <Form onSubmit={async data => {
          const v = Object.fromEntries(data) as Record<string, string>;
          if (register) await api("POST", "/auth/register", v);
          try {
            const { access_token } = await api<{ access_token: string }>("POST", "/auth/login",
              { tenant_slug: v.tenant_slug, email: v.email, password: v.password, code: v.code || undefined });
            token.set(access_token);
          } catch (e) {
            if ((e as Error).message === CODE_NEEDED && !needsCode) return setNeedsCode(true);
            throw e;
          }
          router.push("/app/");
        }}>
          <h1>{register ? "حساب جديد لشركتك" : "تسجيل الدخول"}</h1>
          {expired && !register && <div className="notice">انتهت الجلسة. سجّل الدخول مرة أخرى.</div>}
          {register && <label>اسم الشركة<input name="company_name" required minLength={2} autoComplete="organization" /></label>}
          <label>كود الشركة
            <input name="tenant_slug" className="ltr" required minLength={3} pattern="[a-z0-9]+(-[a-z0-9]+)*" autoCapitalize="none" spellCheck={false} />
            {register && <small>حروف إنجليزية صغيرة وأرقام و - فقط. ستكتبه في كل تسجيل دخول.</small>}
          </label>
          {register && <label>اسمك<input name="owner_name" required minLength={2} autoComplete="name" /></label>}
          <label>البريد الإلكتروني<input name="email" type="email" className="ltr" required autoComplete="email" /></label>
          <label>كلمة المرور
            <input name="password" type="password" className="ltr" required minLength={register ? 10 : undefined}
              autoComplete={register ? "new-password" : "current-password"} />
            {register && <small>10 أحرف على الأقل.</small>}
          </label>
          {needsCode && <label>رمز التحقق<input name="code" className="ltr" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9 ]{6,7}" required autoFocus /><small>6 أرقام من تطبيق المصادقة على هاتفك.</small></label>}
          <button className="btn primary">{register ? "إنشاء الحساب" : "دخول"}</button>
          <p>
            {register ? <a href="/login/">لدي حساب</a>
              : open ? <a href="/register/">إنشاء حساب لشركة جديدة</a>
              : <a href={whatsappLink("السلام عليكم، أريد حساباً لشركتي على منصة ساعدني.")}>ليس لديك حساب؟ تواصل معنا</a>}
          </p>
        </Form>
      </main>
    </div>
  );
}
