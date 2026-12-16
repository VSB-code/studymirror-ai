"use client";

import { useState } from "react";
import { AlertTriangle, BookOpen, CheckCircle2 } from "lucide-react";
import type { Citation } from "@/types/api";

export function SourceCitation({
  citations,
  grounded = false,
}: {
  citations: Citation[];
  grounded?: boolean;
}) {
  const [activeId, setActiveId] = useState<number | null>(null);

  if (!citations.length && !grounded) return null;
  const active = citations.find((c) => c.chunk_id === activeId);
  const pages = [...new Set(citations.map((citation) => citation.page_number))];

  return (
    <div className="mt-3 border-t border-slate-200 pt-3 dark:border-slate-700">
      {citations.length ? (
        <>
          <div
            className="mb-2 inline-flex items-center gap-1.5 rounded-full border border-emerald-300 bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-700 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-300"
            aria-label={`Verified PDF citations: Pages ${pages.join(", ")}`}
          >
            <CheckCircle2 className="h-3.5 w-3.5" />
            Verified · Pages {pages.join(", ")}
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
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
        </>
      ) : (
        <div
          className="inline-flex items-center gap-1.5 rounded-full border border-amber-300 bg-amber-50 px-2.5 py-1 text-xs font-semibold text-amber-700 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-300"
          aria-label="Not verified in your PDF"
          title="No citations in this response were verified against your PDF."
        >
          <AlertTriangle className="h-3.5 w-3.5" />
          Not verified in your PDF
        </div>
      )}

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
