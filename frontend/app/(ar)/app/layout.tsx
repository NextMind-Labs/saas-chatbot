"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Logo } from "@/components/logo";
import { ThemeToggle } from "@/components/theme";
import { SessionContext, Toaster } from "@/components/ui";
import { api, token, type Tenant, type User } from "@/lib/api";

const PAGES: [string, string, boolean][] = [ // path, label, admins only
  ["/app/", "نظرة عامة", true],
  ["/app/documents/", "الملفات", false],
  ["/app/chat/", "تجربة المساعد", false],
  ["/app/customers/", "محادثات العملاء", true],
  ["/app/connect/", "الربط", true],
  ["/app/team/", "الفريق", true],
  ["/app/settings/", "الإعدادات", false],
];

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const path = usePathname();
  const [user, setUser] = useState<User>();
  const [tenant, setTenant] = useState<Tenant>();
  const [error, setError] = useState("");
  const admin = !!user && user.role !== "member";
  const allowed = admin || !PAGES.find(p => p[0] === path)?.[2];

  useEffect(() => {
    if (!token.get()) return router.replace("/login/");
    Promise.all([api<User>("GET", "/users/me"), api<Tenant>("GET", "/tenants/me")])
      .then(([u, t]) => { setUser(u); setTenant(t); })
      .catch(e => setError(e.message));
  }, [router]);
  useEffect(() => { if (user && !allowed) router.replace("/app/chat/"); }, [user, allowed, router]);

  if (!user || !tenant) {
    return <div className="center">{error ? <><p>{error}</p><button className="btn" onClick={() => location.reload()}>حاول مرة أخرى</button></> : <p className="muted" role="status">جارٍ التحميل…</p>}</div>;
  }
  return (
    <SessionContext value={{ user, tenant, admin, setTenant }}>
      <div className="shell">
        <nav className="side" aria-label="القائمة">
          <Link href="/app/" aria-label="ساعدني"><Logo /></Link>
          {PAGES.filter(p => admin || !p[2]).map(([href, label]) => (
            <Link key={href} href={href} className="side-link" aria-current={path === href ? "page" : undefined}>{label}</Link>
          ))}
          <div className="side-end">
            <p><b>{tenant.name}</b></p>
            <p className="muted small">{user.name}</p>
            <div className="row">
              <button className="btn" onClick={() => { token.set(null); router.replace("/login/"); }}>خروج</button>
              <ThemeToggle label="تبديل المظهر" />
            </div>
          </div>
        </nav>
        <main className="page">{allowed && children}</main>
      </div>
      <Toaster />
    </SessionContext>
  );
}
