"use client";

import Link from "next/link";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  Activity,
  ArrowRight,
  BarChart3,
  CalendarClock,
  CheckSquare,
  FileText,
  MessageSquareText,
  Target,
  Timer,
  Upload,
} from "lucide-react";
import { api, getApiError } from "@/lib/api";
import { PomodoroModal } from "@/features/wellbeing/PomodoroModal";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { DocumentOut, TopicProgress, WeaknessAnalyticsResponse, WeeklyActivityResponse } from "@/types/api";

export default function DashboardPage() {
  const [focusTopic, setFocusTopic] = useState<string | null>(null);
  const documentsQuery = useQuery({
    queryKey: ["documents"],
    queryFn: async () => (await api.get<DocumentOut[]>("/documents")).data,
  });

  const analyticsQuery = useQuery({
    queryKey: ["weaknesses", "all"],
    queryFn: async () => (await api.get<WeaknessAnalyticsResponse>("/analytics/weaknesses")).data,
  });

  const activityQuery = useQuery({
    queryKey: ["analytics", "weekly-activity"],
    queryFn: async () => (await api.get<WeeklyActivityResponse>("/analytics/activity/weekly")).data,
  });

  const docs = documentsQuery.data ?? [];
  const analytics = analyticsQuery.data;
  const retryDashboard = () => {
    void Promise.all([documentsQuery.refetch(), analyticsQuery.refetch(), activityQuery.refetch()]);
  };
  const loading = documentsQuery.isLoading || analyticsQuery.isLoading || activityQuery.isLoading;
  const failed = documentsQuery.isError || analyticsQuery.isError || activityQuery.isError;
  const dashboardError = documentsQuery.error ?? analyticsQuery.error ?? activityQuery.error;
  const nextTopic = analytics?.topics.find((topic) => topic.status === "weak")
    ?? analytics?.topics.find((topic) => topic.status === "needs_review")
    ?? analytics?.topics.find((topic) => topic.status === "untested");
  const weakTopicsInDocument = nextTopic
    ? analytics?.topics.some((topic) => topic.document_id === nextTopic.document_id && topic.status === "weak") ?? false
    : false;
  const topicGroups = new Map<number, { title: string; topics: TopicProgress[] }>();
  for (const topic of analytics?.topics.slice(0, 6) ?? []) {
    const group = topicGroups.get(topic.document_id) ?? { title: topic.document_title, topics: [] };
    group.topics.push(topic);
    topicGroups.set(topic.document_id, group);
  }

  const readyDocs = docs.filter((d) => d.status === "ready").length;

  return (
    <div className="space-y-6">
      <div aria-labelledby="dashboard-heading">
        <h1 id="dashboard-heading" className="text-2xl font-bold text-slate-900">Study Command Center</h1>
        <p className="text-sm text-slate-600">
          Upload course notes, ask grounded doubts, diagnose weak topics, and build your exam sprint.
        </p>
      </div>

      {failed && (
        <section role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
          <div>
            <p className="font-semibold">Some dashboard information could not be refreshed.</p>
            <p className="mt-1">{getApiError(dashboardError, "Check your connection and try again.")}</p>
            {(documentsQuery.data || analyticsQuery.data || activityQuery.data) && <p className="mt-1 text-xs">Showing the most recently loaded information where available.</p>}
          </div>
          <button type="button" onClick={retryDashboard} className="rounded-lg border border-rose-300 bg-white px-3 py-2 font-semibold text-rose-800 hover:bg-rose-100">Retry</button>
        </section>
      )}

      {/* KPI Cards */}
      <div data-focus-dim className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between text-slate-500">
            <span className="text-xs font-medium uppercase">Indexed PDFs</span>
            <FileText className="h-4 w-4 text-indigo-600" />
          </div>
          <p className="mt-2 text-3xl font-bold text-slate-900">{loading && !documentsQuery.data ? "—" : readyDocs}</p>
          <p className="mt-1 text-xs text-slate-500">{documentsQuery.data ? `${docs.length} total uploaded` : loading ? "Loading upload count..." : "Upload count unavailable"}</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between text-slate-500">
            <span className="text-xs font-medium uppercase">Weak Topics</span>
            <AlertTriangle className="h-4 w-4 text-red-500" />
          </div>
          <p className="mt-2 text-3xl font-bold text-red-600">{analytics ? analytics.weak_count : loading ? "—" : "Unavailable"}</p>
          <p className="mt-1 text-xs text-slate-500">
            {analytics ? `Below ${analytics.weakness_threshold}% after ${analytics.minimum_attempts}+ question attempts · of ${analytics.total_topics} topics` : "Topic totals unavailable"}
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between text-slate-500">
            <span className="text-xs font-medium uppercase">Average Mastery</span>
            <BarChart3 className="h-4 w-4 text-emerald-600" />
          </div>
          <p className="mt-2 text-3xl font-bold text-slate-900">
            {analytics ? (analytics.tested_topic_mastery === null ? "Not tested" : `${analytics.tested_topic_mastery}%`) : loading ? "—" : "Unavailable"}
          </p>
          <p className="mt-1 text-xs text-slate-500">Across tested topics</p>
        </div>
      </div>

      <section className="grid gap-4 lg:grid-cols-2" aria-label="Recommended learning actions">
        <article className="rounded-xl border border-indigo-100 bg-indigo-50 p-5">
          <p className="text-xs font-semibold uppercase tracking-wide text-indigo-700">Study Coach · priority recommendation</p>
          {nextTopic ? (
            <>
              <h2 className="mt-2 text-lg font-bold text-slate-950">{nextTopic.topic_name}</h2>
              <p className="mt-1 text-sm text-slate-700">Source document: {nextTopic.document_title}</p>
              <div className="mt-3 grid gap-2 text-sm text-slate-700 sm:grid-cols-2">
                <p>Accuracy: {nextTopic.total_attempts ? `${nextTopic.accuracy}%` : "No attempts yet"}</p>
                <p>Question attempts: {nextTopic.total_attempts}</p>
                <p>Incorrect answers: {nextTopic.total_attempts - nextTopic.correct_attempts}</p>
                <p>Verified PDF pages: {nextTopic.source_pages.length ? nextTopic.source_pages.join(", ") : "Not available"}</p>
              </div>
              <p className="mt-3 text-sm text-slate-700">Estimated study time: 25 minutes (one focus session).</p>
              <p className="mt-1 text-sm text-slate-700">Why this is next: {nextTopic.status === "weak" ? `${nextTopic.accuracy}% accuracy across ${nextTopic.total_attempts} answers is below the ${analytics?.weakness_threshold}% threshold after ${analytics?.minimum_attempts} attempts.` : nextTopic.status === "needs_review" ? `${nextTopic.total_attempts} answer${nextTopic.total_attempts === 1 ? "" : "s"} is not enough evidence to classify this topic; ${Math.max(0, (analytics?.minimum_attempts ?? 2) - nextTopic.total_attempts)} more are needed.` : "This topic has not been tested yet, so a diagnostic quiz can establish a baseline."}</p>
              <div className="mt-4 flex flex-wrap gap-2">
                <Link href={`/weaknesses?document_id=${nextTopic.document_id}&topic_id=${nextTopic.topic_id}`} className="inline-flex items-center gap-2 rounded-lg border border-indigo-300 bg-white px-3.5 py-2 text-sm font-semibold text-indigo-800 hover:bg-indigo-50">Review Topic</Link>
                {weakTopicsInDocument ? (
                  <Link href={`/quiz?document_id=${nextTopic.document_id}&weak_only=true`} className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-3.5 py-2 text-sm font-semibold text-white hover:bg-indigo-700"><Target aria-hidden="true" className="h-4 w-4" /> Start Weak Topic Drill</Link>
                ) : (
                  <Link href={`/quiz?document_id=${nextTopic.document_id}`} className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-3.5 py-2 text-sm font-semibold text-white hover:bg-indigo-700">Start Diagnostic Quiz <ArrowRight aria-hidden="true" className="h-4 w-4" /></Link>
                )}
                <button type="button" onClick={() => setFocusTopic(nextTopic.topic_name)} className="inline-flex items-center gap-2 rounded-lg border border-indigo-300 bg-white px-3.5 py-2 text-sm font-semibold text-indigo-800 hover:bg-indigo-50"><Timer aria-hidden="true" className="h-4 w-4" /> Start Focus Session</button>
              </div>
              {!weakTopicsInDocument && <p className="mt-3 text-xs text-slate-600">No weak topics qualify for a drill in this document yet. The diagnostic quiz can collect more answers.</p>}
            </>
          ) : (
            <>
              <h2 className="mt-2 text-lg font-bold text-slate-950">{loading ? "Finding your next step…" : "Add a study material"}</h2>
              <p className="mt-1 text-sm text-slate-700">{loading ? "Your latest topics and progress are loading." : "Upload and index a PDF to get topic recommendations based on your learning data."}</p>
              {!loading && <Link href="/upload" className="mt-4 inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700">Upload a PDF <ArrowRight aria-hidden="true" className="h-4 w-4" /></Link>}
            </>
          )}
        </article>
        <article className="rounded-xl border border-slate-200 bg-white p-5">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Topic coverage</p>
          <p className="mt-2 text-3xl font-bold text-slate-900">{analytics ? (analytics.total_topics ? `${analytics.topic_coverage}%` : "No topics") : loading ? "—" : "Unavailable"}</p>
          <p className="mt-1 text-sm text-slate-600">{analytics ? `${analytics.tested_topic_count} of ${analytics.total_topics} extracted topics have at least one answered question.` : "Topic coverage unavailable"}</p>
        </article>
      </section>

      <section className="grid gap-4 lg:grid-cols-2" aria-label="Recent learning progress">
        <article className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex items-center gap-2">
            <Activity aria-hidden="true" className="h-5 w-5 text-indigo-600" />
            <div>
              <h2 className="font-semibold text-slate-900">Quiz attempts (last 7 days)</h2>
              <p className="text-xs text-slate-500">Submitted attempts grouped by UTC date</p>
            </div>
          </div>
          {activityQuery.data && (
            <div className="mt-4 grid gap-3 sm:grid-cols-2" aria-label="Weekly quiz summary">
              <div className="rounded-lg bg-slate-50 p-3"><p className="text-xs text-slate-500">Total attempts</p><p className="mt-1 text-xl font-bold text-slate-900">{activityQuery.data.total_attempts}</p></div>
              <div className="rounded-lg bg-slate-50 p-3"><p className="text-xs text-slate-500">Average quiz score</p><p className="mt-1 text-xl font-bold text-slate-900">{activityQuery.data.average_quiz_score === null ? "No scores yet" : `${activityQuery.data.average_quiz_score}%`}</p></div>
            </div>
          )}
          {activityQuery.data && activityQuery.data.total_attempts > 0 ? (
            <>
              <div className="mt-4 h-56" role="img" aria-label={`Bar chart showing ${activityQuery.data.days.reduce((sum, day) => sum + day.quiz_attempts, 0)} quiz attempts over the last seven UTC dates`}>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={activityQuery.data.days} margin={{ top: 8, right: 8, bottom: 4, left: -16 }}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="day" tickFormatter={(value: string) => new Intl.DateTimeFormat(undefined, { weekday: "short", timeZone: "UTC" }).format(new Date(`${value}T12:00:00Z`))} tick={{ fontSize: 12 }} />
                    <YAxis allowDecimals={false} width={32} tick={{ fontSize: 12 }} />
                    <Tooltip labelFormatter={(value) => new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeZone: "UTC" }).format(new Date(`${String(value)}T12:00:00Z`))} formatter={(value) => [`${value} attempt${Number(value) === 1 ? "" : "s"}`, "Quiz activity"]} />
                    <Bar dataKey="quiz_attempts" name="Quiz attempts" fill="#4f46e5" radius={[5, 5, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <table className="sr-only">
                <caption>Quiz attempts and average score by UTC date during the past seven days</caption>
                <thead><tr><th scope="col">Date</th><th scope="col">Attempts</th><th scope="col">Average score</th></tr></thead>
                <tbody>{activityQuery.data.days.map((day) => <tr key={day.day}><th scope="row">{day.day}</th><td>{day.quiz_attempts}</td><td>{day.average_quiz_score === null ? "No score" : `${day.average_quiz_score}%`}</td></tr>)}</tbody>
              </table>
            </>
          ) : activityQuery.isLoading ? (
            <p className="mt-6 text-sm text-slate-600" role="status">Loading quiz activity…</p>
          ) : activityQuery.isError ? (
            <p className="mt-6 text-sm text-rose-700">Weekly activity could not be loaded.</p>
          ) : (
            <p className="mt-6 rounded-lg bg-slate-50 p-4 text-sm text-slate-600">No quiz attempts yet. Take a diagnostic quiz to start tracking your learning activity.</p>
          )}
        </article>

        <article className="rounded-xl border border-slate-200 bg-white p-5">
          <h2 className="font-semibold text-slate-900">Topic mastery</h2>
          <p className="mt-1 text-xs text-slate-500">Based on quiz results for topics extracted from your PDFs</p>
          {analytics?.topics.length ? (
            <div className="mt-4 space-y-4">
              {[...topicGroups.entries()].map(([documentId, group]) => <section key={documentId} aria-labelledby={`dashboard-document-${documentId}`}><h3 id={`dashboard-document-${documentId}`} className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">{group.title}</h3><ul className="space-y-2">{group.topics.map((topic) => <li key={topic.topic_id} className="rounded-lg border border-slate-100 p-3"><div className="flex flex-wrap items-center justify-between gap-2"><span className="font-medium text-slate-900">{topic.topic_name}</span><span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${topic.status === "weak" ? "bg-rose-50 text-rose-800" : topic.status === "strong" ? "bg-emerald-50 text-emerald-800" : topic.status === "needs_review" ? "bg-amber-50 text-amber-900" : "bg-slate-100 text-slate-700"}`}>{topic.status === "untested" ? "Not tested" : topic.status === "needs_review" ? "Needs review" : `${topic.accuracy}% · ${topic.status}`}</span></div><p className="mt-1 text-xs text-slate-500">{topic.total_attempts} question attempts</p></li>)}</ul></section>)}
            </div>
          ) : analyticsQuery.isLoading ? (
            <p className="mt-6 text-sm text-slate-600" role="status">Loading topic results…</p>
          ) : analyticsQuery.isError ? (
            <p className="mt-6 text-sm text-rose-700">Topic mastery could not be loaded.</p>
          ) : (
            <p className="mt-6 rounded-lg bg-slate-50 p-4 text-sm text-slate-600">Upload a PDF and complete a quiz to see topic mastery.</p>
          )}
        </article>
      </section>

      {!loading && docs.length === 0 && !failed && (
        <section className="rounded-xl border border-dashed border-slate-300 bg-white p-6 text-center">
          <FileText aria-hidden="true" className="mx-auto h-8 w-8 text-slate-400" />
          <h2 className="mt-3 font-semibold text-slate-900">No PDFs yet</h2>
          <p className="mt-1 text-sm text-slate-600">Upload your course notes to start grounded study sessions.</p>
          <Link href="/upload" className="mt-4 inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700">Upload PDF <Upload aria-hidden="true" className="h-4 w-4" /></Link>
        </section>
      )}

      {/* Closed-Loop Actions */}
      <div data-focus-dim className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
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
            desc: "Grounded MCQs that track mastery after enough answers.",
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
      <PomodoroModal open={focusTopic !== null} onClose={() => setFocusTopic(null)} topicLabel={focusTopic ?? undefined} />
    </div>
  );
}
