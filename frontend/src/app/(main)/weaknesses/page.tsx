"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowRight, LoaderCircle, Target } from "lucide-react";
import { api, getApiError } from "@/lib/api";
import type { DocumentOut, TopicProgress, WeaknessAnalyticsResponse } from "@/types/api";

export default function WeaknessesPage() {
  const [documents, setDocuments] = useState<DocumentOut[]>([]);
  const [documentId, setDocumentId] = useState<number | "all">("all");
  const [topicId, setTopicId] = useState<number | null>(null);
  const [topics, setTopics] = useState<TopicProgress[]>([]);
  const [analytics, setAnalytics] = useState<WeaknessAnalyticsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [hideUntested, setHideUntested] = useState(false);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const requestedId = Number(params.get("document_id"));
    const requestedTopicId = Number(params.get("topic_id"));
    if (Number.isFinite(requestedTopicId) && requestedTopicId > 0) setTopicId(requestedTopicId);
    api.get<DocumentOut[]>("/documents").then(({ data }) => {
      setDocuments(data);
      if (Number.isFinite(requestedId) && requestedId > 0) setDocumentId(requestedId);
    }).catch((err: unknown) => setError(getApiError(err, "Could not load study materials.")));
  }, []);

  useEffect(() => {
    setLoading(true);
    const params = documentId === "all" ? undefined : { document_id: documentId };
    api.get<WeaknessAnalyticsResponse>("/analytics/weaknesses", { params }).then(({ data }) => {
      setAnalytics(data);
      setTopics(data.topics);
      setError("");
    }).catch((err: unknown) => setError(getApiError(err, "Could not load topic progress."))).finally(() => setLoading(false));
  }, [documentId]);

  const selectedDoc = documents.find((document) => document.id === documentId);
  const quizHref = selectedDoc ? `/quiz?document_id=${selectedDoc.id}&weak_only=true` : "/quiz?weak_only=true";
  const visibleTopics = topics.filter((topic) =>
    (!hideUntested || topic.status !== "untested") && (topicId === null || topic.topic_id === topicId)
  );
  const topicGroups = new Map<number, { title: string; topics: TopicProgress[] }>();
  for (const topic of visibleTopics) {
    const group = topicGroups.get(topic.document_id) ?? { title: topic.document_title, topics: [] };
    group.topics.push(topic);
    topicGroups.set(topic.document_id, group);
  }

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div><p className="text-sm font-semibold uppercase tracking-wide text-indigo-600">Knowledge check</p><h1 className="mt-1 text-3xl font-bold text-slate-950">Topic mastery</h1><p className="mt-2 text-sm text-slate-600">See what is strong, what needs practice, and what you have not tested yet.</p></div>
        <div className="flex flex-wrap items-center gap-4">
          <select aria-label="Filter by study material" value={documentId} onChange={(event) => { setDocumentId(event.target.value === "all" ? "all" : Number(event.target.value)); setTopicId(null); }} className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"><option value="all">All study materials</option>{documents.map((document) => <option key={document.id} value={document.id} disabled={document.status !== "ready"}>{document.title}{document.status !== "ready" ? ` · ${document.status}` : ""}</option>)}</select>
          <label className="inline-flex items-center gap-2 text-sm text-slate-700"><input type="checkbox" checked={hideUntested} onChange={(event) => setHideUntested(event.target.checked)} className="h-4 w-4 accent-indigo-600" />Hide untested topics</label>
        </div>
      </header>

      {error && <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</p>}
      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        <SummaryCard label="Tested-topic mastery" value={analytics ? (analytics.tested_topic_mastery === null ? "Not tested" : `${analytics.tested_topic_mastery}%`) : loading ? "—" : "Unavailable"} helper="Average accuracy for topics with answers; not an exam prediction" />
        <SummaryCard label="Topic coverage" value={analytics ? (analytics.total_topics ? `${analytics.topic_coverage}%` : "No topics") : "—"} helper={analytics ? `${analytics.tested_topic_count} of ${analytics.total_topics} topics tested` : "Coverage unavailable"} />
        <SummaryCard label="Weak" value={String(analytics?.weak_count ?? 0)} helper={analytics ? `Below ${analytics.weakness_threshold}% after ${analytics.minimum_attempts}+ attempts` : "Based on recorded answers"} />
        <SummaryCard label="Needs review" value={String(analytics?.needs_review_count ?? 0)} helper={analytics ? `Fewer than ${analytics.minimum_attempts} attempts` : "More answers needed"} />
        <SummaryCard label="Untested" value={String(analytics?.untested_count ?? 0)} helper="No quiz answers recorded" />
        <SummaryCard label="Strong" value={String(analytics?.strong_count ?? 0)} helper={analytics ? `At least ${analytics.minimum_attempts} attempts and ${analytics.weakness_threshold}% accuracy` : "Based on recorded answers"} />
      </section>

      <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 p-5">
          <div><h2 className="text-lg font-semibold text-slate-900">Topic progress</h2><p className="mt-1 text-sm text-slate-500">Tested-topic mastery: {analytics ? (analytics.tested_topic_mastery === null ? "Not tested" : `${analytics.tested_topic_mastery}%`) : loading ? "—" : "Unavailable"} · Coverage: {analytics ? `${analytics.topic_coverage}%` : loading ? "—" : "Unavailable"}</p></div>
          {Boolean(analytics?.weak_count) && <Link href={quizHref} className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-3.5 py-2 text-sm font-semibold text-white hover:bg-indigo-700"><Target className="h-4 w-4" /> Drill weak topics <ArrowRight className="h-4 w-4" /></Link>}
        </div>
        {loading ? <div className="flex items-center gap-2 p-6 text-sm text-slate-500"><LoaderCircle className="h-4 w-4 animate-spin" /> Loading topics…</div> : topics.length === 0 ? <p className="p-6 text-sm text-slate-600">No processed topics found yet. Upload a PDF and wait for processing to finish.</p> : visibleTopics.length === 0 ? <p className="p-6 text-sm text-slate-600">No topics match these filters.</p> : (
          <div className="space-y-5 p-4">
            {[...topicGroups.entries()].map(([groupId, group]) => <section key={groupId} aria-labelledby={`document-${groupId}`} className="overflow-hidden rounded-xl border border-slate-200"><h3 id={`document-${groupId}`} className="bg-slate-50 px-5 py-3 font-semibold text-slate-900">{group.title}</h3><ul className="divide-y divide-slate-100">{group.topics.map((topic) => <TopicRow key={topic.topic_id} topic={topic} />)}</ul></section>)}
          </div>
        )}
      </section>
    </div>
  );
}

function SummaryCard({ label, value, helper }: { label: string; value: string; helper: string }) {
  return <div className="rounded-2xl border border-slate-200 bg-white p-5"><p className="text-sm font-medium text-slate-600">{label}</p><p className="mt-2 text-3xl font-bold text-slate-950">{value}</p><p className="mt-1 text-xs text-slate-500">{helper}</p></div>;
}

function TopicRow({ topic }: { topic: TopicProgress }) {
  const color = topic.status === "weak" ? "bg-rose-100 text-rose-700" : topic.status === "strong" ? "bg-emerald-100 text-emerald-700" : topic.status === "needs_review" ? "bg-amber-100 text-amber-800" : "bg-slate-100 text-slate-600";
  const label = topic.status === "weak" ? "Needs practice" : topic.status === "strong" ? "Strong" : topic.status === "needs_review" ? "Needs review" : "Untested";
  const barColor = topic.status === "weak" ? "bg-rose-500" : topic.status === "strong" ? "bg-emerald-500" : topic.status === "needs_review" ? "bg-amber-500" : "bg-slate-300";
  return <li className="p-5"><div className="flex flex-wrap items-center justify-between gap-3"><div><p className="font-semibold text-slate-900">{topic.topic_name}</p><p className="mt-1 text-xs text-slate-500">{topic.total_attempts} question{topic.total_attempts === 1 ? "" : "s"} answered{topic.source_pages.length ? ` · source pages ${topic.source_pages.join(", ")}` : ""}</p></div><div className="flex items-center gap-3"><span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${color}`}>{label}</span><span className="w-12 text-right text-sm font-semibold text-slate-700">{topic.accuracy}%</span></div></div><div className="mt-3 h-2 overflow-hidden rounded-full bg-slate-100"><div className={`h-full rounded-full ${barColor}`} style={{ width: `${Math.max(0, Math.min(topic.accuracy, 100))}%` }} /></div></li>;
}
