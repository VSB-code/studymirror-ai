"use client";

import { useState } from "react";
import { BookOpen } from "lucide-react";
import type { Citation } from "@/types/api";

export function SourceCitation({ citations }: { citations: Citation[] }) {
  const [activeId, setActiveId] = useState<number | null>(null);

  if (!citations.length) return null;
  const active = citations.find((c) => c.chunk_id === activeId);

  return (
    <div className="mt-3 border-t border-slate-200 pt-3 dark:border-slate-700">
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
          Verified PDF Sources:
        </span>
        {citations.map((c) => (
          <button
            key={c.chunk_id}
            type="button"
            onClick={() => setActiveId(activeId === c.chunk_id ? null : c.chunk_id)}
            className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium transition ${
              activeId === c.chunk_id
                ? "border-transparent bg-gradient-to-r from-indigo-600 to-purple-600 text-white"
                : "border-indigo-300 bg-indigo-50 text-indigo-600 hover:bg-indigo-100 dark:border-indigo-500/30 dark:bg-indigo-500/10 dark:text-indigo-300 dark:hover:bg-indigo-500/20"
            }`}
          >
            <BookOpen className="h-3 w-3" />
            Page {c.page_number}
          </button>
        ))}
      </div>

      {active && (
        <div className="mt-2.5 rounded-xl border border-indigo-200 bg-indigo-50 p-3 text-xs dark:border-indigo-500/30 dark:bg-indigo-500/10">
          <p className="mb-1 font-semibold text-indigo-700 dark:text-indigo-300">
            Excerpt from Page {active.page_number}
          </p>
          <p className="leading-relaxed text-slate-600 dark:text-slate-300">{active.snippet}</p>
        </div>
      )}
    </div>
  );
}
