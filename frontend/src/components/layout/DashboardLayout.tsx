"use client";

import { useCallback, useEffect, useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { clearAuth, getStoredUser, getToken } from "@/lib/auth";
import { Header } from "@/components/layout/Header";
import { Sidebar } from "@/components/layout/Sidebar";
import { useAppStore } from "@/store/useAppStore";
import type { User } from "@/types/api";

function hasUsableSession(): boolean {
  try {
    const token = getToken();
    if (!token) return false;
    const payload = token.split(".")[1];
    if (!payload) return false;
    const normalized = payload.replace(/-/g, "+").replace(/_/g, "/");
    const padded = normalized.padEnd(Math.ceil(normalized.length / 4) * 4, "=");
    const claims = JSON.parse(window.atob(padded)) as { exp?: unknown };
    return typeof claims.exp === "number" && claims.exp * 1000 > Date.now();
  } catch {
    return false;
  }
}

export function DashboardLayout({ children }: { children: ReactNode }) {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const focusMode = useAppStore((state) => state.focusMode);
  const toggleFocusMode = useAppStore((state) => state.toggleFocusMode);

  useEffect(() => {
    if (!hasUsableSession()) {
      clearAuth();
      router.replace("/login");
      return;
    }
    setUser(getStoredUser());
    setReady(true);
  }, [router]);

  const closeMobileNav = useCallback(() => setMobileNavOpen(false), []);
  const handleLogout = useCallback(() => {
    clearAuth();
    router.replace("/login");
  }, [router]);

  if (!ready) {
    return (
      <div className="flex min-h-screen items-center justify-center p-6 text-sm text-slate-600" role="status" aria-live="polite">
        <span className="animate-pulse">Checking your session…</span>
      </div>
    );
  }

  return (
    <div className={`flex min-h-screen flex-col ${focusMode ? "md:justify-center" : "md:flex-row"}`}>
      {!focusMode && <Sidebar mobileOpen={mobileNavOpen} onClose={closeMobileNav} />}
      <div className="flex min-w-0 flex-1 flex-col">
        <Header
          user={user}
          onMenuOpen={() => setMobileNavOpen(true)}
          onLogout={handleLogout}
          focusMode={focusMode}
          onToggleFocusMode={toggleFocusMode}
        />
        <main id="main-content" tabIndex={-1} className={`mx-auto w-full ${focusMode ? "max-w-4xl" : "max-w-6xl"} flex-1 p-4 sm:p-6`}>
          {children}
        </main>
      </div>
    </div>
  );
}
