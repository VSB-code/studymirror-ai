import type { Metadata } from "next";
import Script from "next/script";
import "@fontsource/opendyslexic/400.css";
import "@fontsource/opendyslexic/700.css";
import "./globals.css";
import { QueryProvider } from "@/providers/QueryProvider";

export const metadata: Metadata = {
  title: "StudyMirror AI — Diagnostic Study System",
  description:
    "Turn course PDFs into grounded Q&A with page citations, weakness diagnosis, and exam sprint plans.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="bg-slate-50 text-slate-900 antialiased">
        <Script src="/a11y-init.js" strategy="beforeInteractive" />
        <a href="#main-content" className="skip-link">Skip to main content</a>
        <QueryProvider>{children}</QueryProvider>
      </body>
    </html>
  );
}
