"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import {
  BarChart3,
  BookOpen,
  CalendarClock,
  CheckSquare,
  LayoutDashboard,
  LogOut,
  MessageSquareText,
  Settings2,
  Upload,
} from "lucide-react";
import { clearAuth, getStoredUser, getToken } from "@/lib/auth";
import { AccessibilityToolbar } from "@/features/accessibility/AccessibilityToolbar";
import type { User } from "@/types/api";

const NAV_ITEMS = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/upload", label: "Upload PDFs", icon: Upload },
  { href: "/chat", label: "Grounded Chat", icon: MessageSquareText },
  { href: "/quiz", label: "Diagnostic Quiz", icon: CheckSquare },
  { href: "/weaknesses", label: "Weaknesses", icon: BarChart3 },
  { href: "/sprint", label: "Exam Sprint", icon: CalendarClock },
  { href: "/settings", label: "Study Preferences", icon: Settings2 },
];

export function DashboardLayout({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    if (!getToken()) {
      router.replace("/login");
      return;
    }
    setUser(getStoredUser());
    setReady(true);
  }, [router]);

  const handleLogout = () => {
    clearAuth();
    router.replace("/login");
  };

  if (!ready) {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-slate-500">
        Loading workspace...
      </div>
    );
  }

  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      {/* Sidebar */}
      <aside className="w-full border-b border-slate-200 bg-white md:w-64 md:border-b-0 md:border-r">
        <div className="flex items-center gap-2 border-b border-slate-200 px-5 py-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-white">
            <BookOpen className="h-5 w-5" />
          </div>
          <div>
            <p className="text-sm font-bold text-slate-900">StudyMirror AI</p>
            <p className="text-xs text-slate-500">Diagnostic Study Loop</p>
          </div>
        </div>
        <nav className="flex gap-1 overflow-x-auto p-3 md:flex-col">
          {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
            const active = pathname === href;
            return (
              <Link
                key={href}
                href={href}
                className={`flex shrink-0 items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition ${
                  active
                    ? "bg-indigo-50 text-indigo-700"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                }`}
              >
                <Icon className="h-4 w-4" />
                <span>{label}</span>
              </Link>
            );
          })}
        </nav>
      </aside>

      {/* Main Content */}
      <div className="flex flex-1 flex-col">
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white px-6 py-3">
          <div className="text-sm text-slate-600">
            Signed in as <span className="font-semibold text-slate-900">{user?.name || "Student"}</span>
          </div>
          <div className="flex items-center gap-3">
            <AccessibilityToolbar />
            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-100"
            >
              <LogOut className="h-3.5 w-3.5" />
              Logout
            </button>
          </div>
        </header>
        <main className="mx-auto w-full max-w-6xl flex-1 p-6">{children}</main>
      </div>
    </div>
  );
}
