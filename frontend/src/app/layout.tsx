import type { Metadata } from "next";
import "@fontsource/opendyslexic";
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
        <QueryProvider>{children}</QueryProvider>
      </body>
    </html>
  );
}
