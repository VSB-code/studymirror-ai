"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef } from "react";
import {
  BarChart3, BookOpen, CalendarClock, CheckSquare, LayoutDashboard,
  MessageSquareText, Settings2, Upload, X,
} from "lucide-react";

const NAV_ITEMS = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/upload", label: "Upload PDFs", icon: Upload },
  { href: "/chat", label: "Grounded Chat", icon: MessageSquareText },
  { href: "/quiz", label: "Diagnostic Quiz", icon: CheckSquare },
  { href: "/weaknesses", label: "Weaknesses", icon: BarChart3 },
  { href: "/sprint", label: "Exam Sprint", icon: CalendarClock },
  { href: "/settings", label: "Study Preferences", icon: Settings2 },
];

function Navigation({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();
  return (
    <nav aria-label="Main navigation" className="flex gap-1 overflow-x-auto p-3 md:flex-col md:overflow-visible">
      {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
        const active = pathname === href;
        return (
          <Link
            key={href}
            href={href}
            aria-current={active ? "page" : undefined}
            onClick={onNavigate}
            className={`flex shrink-0 items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition ${
              active ? "bg-indigo-50 text-indigo-700" : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
            }`}
          >
            <Icon aria-hidden="true" className="h-4 w-4" />
            <span>{label}</span>
          </Link>
        );
      })}
    </nav>
  );
}

export function Sidebar({
  mobileOpen,
  onClose,
}: {
  mobileOpen: boolean;
  onClose: () => void;
}) {
  const dialogRef = useRef<HTMLDivElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!mobileOpen) return;
    const previousFocus = document.activeElement as HTMLElement | null;
    closeRef.current?.focus();
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
      }
      if (event.key !== "Tab" || !dialogRef.current) return;
      const focusable = Array.from(
        dialogRef.current.querySelectorAll<HTMLElement>('a[href], button:not([disabled])'),
      );
      if (!focusable.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      previousFocus?.focus();
    };
  }, [mobileOpen, onClose]);

  return (
    <>
      <aside className="hidden w-64 shrink-0 border-r border-slate-200 bg-white md:block">
        <div className="flex items-center gap-2 border-b border-slate-200 px-5 py-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-white">
            <BookOpen aria-hidden="true" className="h-5 w-5" />
          </div>
          <div>
            <p className="text-sm font-bold text-slate-900">StudyMirror AI</p>
            <p className="text-xs text-slate-500">Diagnostic Study Loop</p>
          </div>
        </div>
        <Navigation />
      </aside>
      {mobileOpen && (
        <div className="fixed inset-0 z-50 md:hidden">
          <button
            type="button"
            aria-label="Close navigation menu"
            className="absolute inset-0 bg-slate-950/50"
            onClick={onClose}
          />
          <div
            ref={dialogRef}
            role="dialog"
            aria-modal="true"
            aria-label="StudyMirror navigation"
            className="absolute inset-y-0 left-0 w-[min(20rem,88vw)] overflow-y-auto bg-white shadow-2xl"
          >
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
              <div className="flex items-center gap-2">
                <BookOpen aria-hidden="true" className="h-5 w-5 text-indigo-600" />
                <span className="font-bold text-slate-900">StudyMirror AI</span>
              </div>
              <button ref={closeRef} type="button" onClick={onClose} className="rounded-lg p-2 text-slate-600 hover:bg-slate-100" aria-label="Close menu">
                <X aria-hidden="true" className="h-5 w-5" />
              </button>
            </div>
            <Navigation onNavigate={onClose} />
          </div>
        </div>
      )}
    </>
  );
}
