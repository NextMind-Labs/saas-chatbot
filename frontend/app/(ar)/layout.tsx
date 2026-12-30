import type { Metadata } from "next";
import "../globals.css";
import { themeScript } from "@/components/theme";
import { site } from "@/lib/site";

export const metadata: Metadata = {
  title: { default: `${site.product.ar} | ${site.company}`, template: `%s | ${site.product.ar}` },
  description: "مساعد ذكي يجيب عملاءك من ملفات شركتك، ويعرض مصدر كل إجابة. من تطوير NextMind.ai.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ar" dir="rtl" suppressHydrationWarning>
      <body>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
        {children}
      </body>
    </html>
  );
}
