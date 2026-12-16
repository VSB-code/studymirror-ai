"use client";

import Link from "next/link";
import axios from "axios";
import { FormEvent, useEffect, useState } from "react";
import { CalendarClock, Check, LoaderCircle, RotateCcw } from "lucide-react";
import { api, getApiError } from "@/lib/api";
import type { DocumentOut, SprintPlanResponse, ToggleItemResponse, User } from "@/types/api";

function dateInDays(days: number): string {
  const date = new Date();
  date.setDate(date.getDate() + days);
  const localDate = new Date(date.getTime() - date.getTimezoneOffset() * 60_000);
  return localDate.toISOString().slice(0, 10);
}

export default function SprintPage() {
  const [documents, setDocuments] = useState<DocumentOut[]>([]);
  const [documentId, setDocumentId] = useState<number | "">("");
  const [examDate, setExamDate] = useState(() => dateInDays(7));
  const [profile, setProfile] = useState<User | null>(null);
  const [plan, setPlan] = useState<SprintPlanResponse | null>(null);
  const [planEmpty, setPlanEmpty] = useState(false);
  const [planLoading, setPlanLoading] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [pendingItemIds, setPendingItemIds] = useState<number[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    const requestedId = Number(new URLSearchParams(window.location.search).get("document_id"));
    Promise.all([api.get<DocumentOut[]>("/documents"), api.get<User>("/auth/me")]).then(([docsResponse, userResponse]) => {
      setDocuments(docsResponse.data);
      setProfile(userResponse.data);
      const mostRecentReady = docsResponse.data
        .filter((document) => document.status === "ready")
        .sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at))[0];
      setDocumentId(Number.isFinite(requestedId) && requestedId > 0 ? requestedId : mostRecentReady?.id ?? "");
    }).catch((err: unknown) => setError(getApiError(err, "Could not load your study workspace."))).finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (!documentId) { setPlan(null); setPlanEmpty(false); setPlanLoading(false); return; }
    let active = true;
    setPlan(null);
    setError("");
    setPlanEmpty(false);
    setPlanLoading(true);
    api.get<SprintPlanResponse>(`/revision/sprint/${documentId}`).then(({ data }) => { if (active) { setPlan(data); setExamDate(String(data.exam_date)); } }).catch((err: unknown) => {
      if (!active) return;
      if (axios.isAxiosError(err) && err.response?.status === 404 && typeof err.response.data?.detail === "string" && err.response.data.detail.startsWith("No sprint plan generated")) {
        setPlan(null);
        setPlanEmpty(true);
        return;
      }
      setPlan(null);
      setPlanEmpty(false);
      setError(getApiError(err, "Could not load the saved sprint plan."));
    }).finally(() => { if (active) setPlanLoading(false); });
    return () => { active = false; };
  }, [documentId]);

  async function generatePlan(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!documentId) return;
    setBusy(true);
    setError("");
    try {
      const { data } = await api.post<SprintPlanResponse>("/revision/sprint", { document_id: documentId, exam_date: examDate });
      setPlan(data);
      setPlanEmpty(false);
    } catch (err) {
      setError(getApiError(err, "Could not create your study plan."));
    } finally {
      setBusy(false);
    }
  }

  async function toggleItem(itemId: number) {
    if (pendingItemIds.includes(itemId)) return;
    setPendingItemIds((current) => [...current, itemId]);
    try {
      const { data } = await api.patch<ToggleItemResponse>(`/revision/items/${itemId}/toggle`);
      setPlan((current) => current ? ({ ...current, days: current.days.map((day) => ({ ...day, items: day.items.map((item) => item.id === data.item_id ? { ...item, completed: data.completed } : item) })) }) : current);
    } catch (err) {
      setError(getApiError(err, "Could not update this study block."));
    } finally {
      setPendingItemIds((current) => current.filter((id) => id !== itemId));
    }
  }

  const selectedDocument = documents.find((document) => document.id === documentId);
  const completedCount = plan?.days.flatMap((day) => day.items).filter((item) => item.completed).length ?? 0;
  const totalCount = plan?.days.flatMap((day) => day.items).length ?? 0;

  return (
    <div className="space-y-6">
      <header><p className="text-sm font-semibold uppercase tracking-wide text-indigo-600">Personalized timetable</p><h1 className="mt-1 text-3xl font-bold text-slate-950">Exam sprint</h1><p className="mt-2 text-sm text-slate-600">The plan gives weak topics priority and uses the session length and daily study time from your profile.</p></header>
      {error && <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</p>}
      {planLoading && <p role="status" className="text-sm text-slate-600">Checking for a saved sprint plan…</p>}
      {loading ? <div className="flex items-center gap-2 text-sm text-slate-500"><LoaderCircle className="h-4 w-4 animate-spin" /> Loading your plan…</div> : documents.length === 0 ? <div className="rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-600">Upload and process a PDF before building a sprint plan. <Link className="font-semibold text-indigo-700" href="/upload">Upload a PDF</Link></div> : <>
        <form onSubmit={generatePlan} className="grid gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm md:grid-cols-[1fr_220px_auto] md:items-end">
          <label className="text-sm font-medium text-slate-700">Study material<select value={documentId} onChange={(event) => setDocumentId(event.target.value ? Number(event.target.value) : "")} className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5"><option value="">Choose a ready PDF</option>{documents.map((document) => <option key={document.id} value={document.id} disabled={document.status !== "ready"}>{document.title}{document.status !== "ready" ? ` · ${document.status}` : ""}</option>)}</select></label>
          <label className="text-sm font-medium text-slate-700">Exam date<input type="date" required min={dateInDays(0)} value={examDate} onChange={(event) => setExamDate(event.target.value)} className="mt-1.5 w-full rounded-lg border border-slate-300 px-3 py-2.5" /></label>
          <button type="submit" disabled={!documentId || selectedDocument?.status !== "ready" || busy} className="inline-flex items-center justify-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50">{busy ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <RotateCcw className="h-4 w-4" />} {plan ? "Rebuild plan" : "Create my plan"}</button>
          {profile && <p className="text-xs text-slate-500 md:col-span-3">Your profile: {profile.preferred_session_minutes}-minute sessions · {profile.default_daily_hours} study hours per day. <Link className="font-semibold text-indigo-700" href="/settings">Edit preferences</Link></p>}
        </form>

        {planEmpty && selectedDocument?.status === "ready" && <p role="status" className="rounded-xl border border-indigo-100 bg-indigo-50 p-4 text-sm text-indigo-900">No sprint plan exists for this PDF yet. Choose an exam date and create one when you are ready.</p>}

        {!selectedDocument && <p className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">Your PDFs are still processing. A sprint plan will be available when one is ready.</p>}
        {selectedDocument && selectedDocument.status !== "ready" && <p className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">This PDF is {selectedDocument.status}. Wait for processing to finish before creating a plan.</p>}
        {plan && <>
          <section className="flex flex-wrap items-center justify-between gap-4 rounded-2xl bg-indigo-700 p-5 text-white"><div className="flex items-center gap-3"><CalendarClock className="h-8 w-8 text-indigo-200" /><div><h2 className="font-semibold">{plan.document_title}</h2><p className="text-sm text-indigo-100">Exam: {plan.exam_date} · {plan.daily_hours} h per day · {profile?.preferred_session_minutes ?? 30} min per block</p></div></div><div className="text-right"><p className="text-2xl font-bold">{completedCount}/{totalCount}</p><p className="text-xs text-indigo-100">blocks complete</p></div></section>
          {plan.days.map((day) => <section key={day.day_number} className="overflow-hidden rounded-2xl border border-slate-200 bg-white"><header className="flex items-center justify-between border-b border-slate-100 px-5 py-4"><div><h3 className="font-semibold text-slate-900">Day {day.day_number}</h3><p className="text-xs text-slate-500">{day.scheduled_date} · {day.total_minutes} minutes</p></div><span className="text-xs font-medium text-slate-500">{day.items.filter((item) => item.completed).length}/{day.items.length} complete</span></header><ul className="divide-y divide-slate-100">{day.items.map((item) => <li key={item.id} className="flex flex-wrap items-center justify-between gap-3 p-4"><div className="flex min-w-0 items-start gap-3"><button type="button" aria-label={item.completed ? "Mark block incomplete" : "Mark block complete"} disabled={pendingItemIds.includes(item.id)} aria-busy={pendingItemIds.includes(item.id)} onClick={() => void toggleItem(item.id)} className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded border disabled:cursor-wait disabled:opacity-50 ${item.completed ? "border-emerald-600 bg-emerald-600 text-white" : "border-slate-300 text-transparent hover:border-indigo-500"}`}><Check className="h-3.5 w-3.5" /></button><div><p className={`font-medium ${item.completed ? "text-slate-400 line-through" : "text-slate-900"}`}>{item.topic_name}</p><p className="mt-1 text-xs text-slate-500">{item.duration_minutes} min · {item.priority} priority{item.accuracy !== null ? ` · ${item.accuracy}% accuracy` : " · not tested"}{item.focus_pages.length ? ` · pages ${item.focus_pages.join(", ")}` : ""}</p></div></div>{item.is_weak && <span className="rounded-full bg-rose-100 px-2.5 py-1 text-xs font-semibold text-rose-700">Needs practice</span>}</li>)}</ul></section>)}
        </>}
      </>}
    </div>
  );
}
