"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Fragment, useEffect, useState } from "react";
import { Logo } from "@/components/logo";
import { ThemeToggle } from "@/components/theme";
import { SessionContext, Toaster } from "@/components/ui";
import { api, num, token, type Tenant, type User } from "@/lib/api";

type Counter = "unanswered_30d" | "new_leads";
const GROUPS: { title?: string; pages: { href: string; label: string; admin?: boolean; count?: Counter }[] }[] = [
  { pages: [{ href: "/app/", label: "نظرة عامة", admin: true }, { href: "/app/chat/", label: "تجربة المساعد" }] },
  { title: "ما يعرفه", pages: [
    { href: "/app/documents/", label: "الملفات" },
    { href: "/app/sources/", label: "المصادر التلقائية", admin: true },
    { href: "/app/answers/", label: "علّم المساعد", admin: true, count: "unanswered_30d" },
  ] },
  { title: "العملاء", pages: [
    { href: "/app/leads/", label: "طلبات التواصل", admin: true, count: "new_leads" },
    { href: "/app/customers/", label: "المحادثات", admin: true },
  ] },
  { title: "الإدارة", pages: [
    { href: "/app/connect/", label: "الربط", admin: true },
    { href: "/app/team/", label: "الفريق", admin: true },
    { href: "/app/settings/", label: "الإعدادات" },
  ] },
];
const PAGES = GROUPS.flatMap(g => g.pages);

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const path = usePathname();
  const [user, setUser] = useState<User>();
  const [tenant, setTenant] = useState<Tenant>();
  const [error, setError] = useState("");
  const admin = !!user && user.role !== "member";
  const allowed = admin || !PAGES.find(p => p.href === path)?.admin;

  useEffect(() => {
    if (!token.get()) return router.replace("/login/");
    Promise.all([api<User>("GET", "/users/me"), api<Tenant>("GET", "/tenants/me")])
      .then(([u, t]) => { setUser(u); setTenant(t); })
      .catch(e => setError(e.message));
  }, [router]);
  useEffect(() => { if (user && !allowed) router.replace("/app/chat/"); }, [user, allowed, router]);

  const [counts, setCounts] = useState<Partial<Record<Counter, number>>>({});
  useEffect(() => {
    if (admin) api<Record<Counter, number>>("GET", "/insights/overview").then(setCounts).catch(() => {});
  }, [admin, path]);

  if (!user || !tenant) {
    return <div className="center">{error ? <><p>{error}</p><button className="btn" onClick={() => location.reload()}>حاول مرة أخرى</button></> : <p className="muted" role="status">جارٍ التحميل…</p>}</div>;
  }
  return (
    <SessionContext value={{ user, tenant, admin, setTenant }}>
      <div className="shell">
        <nav className="side" aria-label="القائمة">
          <Link href="/app/" aria-label="ساعدني"><Logo /></Link>
          {GROUPS.map((g, i) => {
            const pages = g.pages.filter(p => admin || !p.admin);
            return pages.length > 0 && <Fragment key={i}>
              {g.title && <h3>{g.title}</h3>}
              {pages.map(p => (
                <Link key={p.href} href={p.href} className="side-link" aria-current={path === p.href ? "page" : undefined}>
                  {p.label}{!!(p.count && counts[p.count]) && <span className="count">{num(counts[p.count]!)}</span>}
                </Link>
              ))}
            </Fragment>;
          })}
          <div className="side-end">
            <p><b>{tenant.name}</b></p>
            <p className="muted small">{user.name}</p>
            <div className="row">
              <button className="btn" onClick={() => { token.set(null); router.replace("/login/"); }}>خروج</button>
              <ThemeToggle label="تبديل المظهر" />
            </div>
          </div>
        </nav>
        <main className="page" key={path}>{allowed && children}</main>
      </div>
      <Toaster />
    </SessionContext>
  );
}
