import type { Metadata } from "next";
import "../globals.css";
import { themeScript } from "@/components/theme";
import { site } from "@/lib/site";

export const metadata: Metadata = {
  title: `${site.product.en} | ${site.company}`,
  description: "An AI assistant that answers your customers from your company's own files and shows its source. Built by NextMind.ai.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" dir="ltr" suppressHydrationWarning>
      <body>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
        {children}
      </body>
    </html>
  );
}
