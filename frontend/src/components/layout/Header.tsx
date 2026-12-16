"use client";

import { Focus, LogOut, Menu } from "lucide-react";
import { AccessibilityToolbar } from "@/features/accessibility/AccessibilityToolbar";
import type { User } from "@/types/api";

export function Header({
  user,
  onMenuOpen,
  onLogout,
  focusMode,
  onToggleFocusMode,
}: {
  user: User | null;
  onMenuOpen: () => void;
  onLogout: () => void;
  focusMode: boolean;
  onToggleFocusMode: () => void;
}) {
  return (
    <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white px-4 py-3 sm:px-6">
      <div className="flex min-w-0 items-center gap-3">
        {!focusMode && (
          <button type="button" onClick={onMenuOpen} className="rounded-lg border border-slate-200 p-2 text-slate-700 hover:bg-slate-100 md:hidden" aria-label="Open navigation menu" aria-haspopup="dialog">
            <Menu aria-hidden="true" className="h-5 w-5" />
          </button>
        )}
        <div className="truncate text-sm text-slate-600">
          Signed in as <span className="font-semibold text-slate-900">{user?.name || "Student"}</span>
        </div>
      </div>
      <div className="flex flex-wrap items-center justify-end gap-2 sm:gap-3">
        {focusMode ? (
          <>
            <button type="button" onClick={onToggleFocusMode} aria-pressed="true" className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-300 bg-indigo-50 px-3 py-2 text-xs font-semibold text-indigo-800 hover:bg-indigo-100">
              <Focus aria-hidden="true" className="h-4 w-4" /> Exit focus mode
            </button>
            <button type="button" onClick={onLogout} aria-label="Logout" className="inline-flex items-center rounded-lg border border-slate-200 p-2 text-slate-700 hover:bg-slate-100">
              <LogOut aria-hidden="true" className="h-4 w-4" />
            </button>
          </>
        ) : (
          <>
            <button type="button" onClick={onToggleFocusMode} aria-pressed="false" className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100">
              <Focus aria-hidden="true" className="h-4 w-4" /> Focus mode
            </button>
            <AccessibilityToolbar />
            <button type="button" onClick={onLogout} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100">
              <LogOut aria-hidden="true" className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Logout</span>
            </button>
          </>
        )}
      </div>
    </header>
  );
}
