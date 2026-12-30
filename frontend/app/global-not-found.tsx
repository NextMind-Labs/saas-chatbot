import type { Metadata } from "next";
import "./globals.css";
import { Logo } from "@/components/logo";
import { themeScript } from "@/components/theme";

export const metadata: Metadata = { title: "الصفحة غير موجودة" };

export default function NotFound() {
  return (
    <html lang="ar" dir="rtl" suppressHydrationWarning>
      <body>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
        <main className="center">
          <Logo />
          <h1>الصفحة غير موجودة</h1>
          <p className="muted">تأكد من الرابط، أو ارجع إلى البداية.</p>
          <a className="btn primary" href="/">الصفحة الرئيسية</a>
        </main>
      </body>
    </html>
  );
}
