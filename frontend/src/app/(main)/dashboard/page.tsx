"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowRight,
  BarChart3,
  CalendarClock,
  CheckSquare,
  FileText,
  MessageSquareText,
  Upload,
} from "lucide-react";
import { api } from "@/lib/api";
import type { DocumentOut, WeaknessAnalyticsResponse } from "@/types/api";

export default function DashboardPage() {
  const { data: docs = [] } = useQuery({
    queryKey: ["documents"],
    queryFn: async () => (await api.get<DocumentOut[]>("/documents")).data,
  });

  const { data: analytics } = useQuery({
    queryKey: ["weaknesses", "all"],
    queryFn: async () => (await api.get<WeaknessAnalyticsResponse>("/analytics/weaknesses")).data,
  });

  const readyDocs = docs.filter((d) => d.status === "ready").length;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Study Command Center</h1>
        <p className="text-sm text-slate-600">
          Upload course notes, ask grounded doubts, diagnose weak topics, and build your exam sprint.
        </p>
      </div>

      {/* KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between text-slate-500">
            <span className="text-xs font-medium uppercase">Indexed PDFs</span>
            <FileText className="h-4 w-4 text-indigo-600" />
          </div>
          <p className="mt-2 text-3xl font-bold text-slate-900">{readyDocs}</p>
          <p className="mt-1 text-xs text-slate-500">{docs.length} total uploaded</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between text-slate-500">
            <span className="text-xs font-medium uppercase">Weak Topics (&lt;60%)</span>
            <AlertTriangle className="h-4 w-4 text-red-500" />
          </div>
          <p className="mt-2 text-3xl font-bold text-red-600">{analytics?.weak_count ?? 0}</p>
          <p className="mt-1 text-xs text-slate-500">
            of {analytics?.total_topics ?? 0} extracted syllabus topics
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between text-slate-500">
            <span className="text-xs font-medium uppercase">Average Mastery</span>
            <BarChart3 className="h-4 w-4 text-emerald-600" />
          </div>
          <p className="mt-2 text-3xl font-bold text-slate-900">
            {analytics?.average_accuracy ?? 0}%
          </p>
          <p className="mt-1 text-xs text-slate-500">Across tested topics</p>
        </div>
      </div>

      {/* Closed-Loop Actions */}
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        {[
          {
            href: "/upload",
            title: "1. Upload PDFs",
            desc: "Index lecture notes with automatic topic clustering.",
            icon: Upload,
          },
          {
            href: "/chat",
            title: "2. Grounded Chat",
            desc: "Hybrid RRF search with verified (Page X) citations.",
            icon: MessageSquareText,
          },
          {
            href: "/quiz",
            title: "3. Diagnose Gaps",
            desc: "Auto-generated MCQs that flag topics below 60%.",
            icon: CheckSquare,
          },
          {
            href: "/sprint",
            title: "4. Exam Sprint",
            desc: "Day-by-day schedule targeting weak pages first.",
            icon: CalendarClock,
          },
        ].map(({ href, title, desc, icon: Icon }) => (
          <Link
            key={href}
            href={href}
            className="group flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 transition hover:border-indigo-300 hover:shadow-xs"
          >
            <div>
              <Icon className="h-5 w-5 text-indigo-600" />
              <h2 className="mt-3 font-semibold text-slate-900">{title}</h2>
              <p className="mt-1 text-xs text-slate-600">{desc}</p>
            </div>
            <span className="mt-4 inline-flex items-center gap-1 text-xs font-semibold text-indigo-600 transition group-hover:translate-x-0.5">
              Open <ArrowRight className="h-3.5 w-3.5" />
            </span>
          </Link>
        ))}
      </div>
    </div>
  );
}
