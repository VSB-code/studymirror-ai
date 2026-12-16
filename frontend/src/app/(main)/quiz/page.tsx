"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { ArrowLeft, CheckCircle2, LoaderCircle, RotateCcw, Target } from "lucide-react";
import { api, getApiError } from "@/lib/api";
import { ReadAloudButton } from "@/features/accessibility/ReadAloudButton";
import type { DocumentOut, QuizAttemptResponse, QuizOut } from "@/types/api";

export default function QuizPage() {
  const [documents, setDocuments] = useState<DocumentOut[]>([]);
  const [documentId, setDocumentId] = useState<number | "">("");
  const [weakOnly, setWeakOnly] = useState(false);
  const [autoGenerate, setAutoGenerate] = useState(false);
  const [quiz, setQuiz] = useState<QuizOut | null>(null);
  const [answers, setAnswers] = useState<Record<number, string>>({});
  const [result, setResult] = useState<QuizAttemptResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const autoGenerateStarted = useRef(false);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const requestedId = Number(params.get("document_id"));
    const weakDrillRequested = params.get("weak_only") === "true";
    setWeakOnly(weakDrillRequested);
    setAutoGenerate(weakDrillRequested);
    api.get<DocumentOut[]>("/documents").then(({ data }) => {
      setDocuments(data);
      if (Number.isFinite(requestedId) && requestedId > 0) setDocumentId(requestedId);
      else setDocumentId(data.find((document) => document.status === "ready")?.id ?? "");
    }).catch((err: unknown) => setError(getApiError(err, "Could not load study materials.")));
  }, []);

  const generateQuiz = useCallback(async (forceWeakOnly = weakOnly) => {
    if (!documentId) return;
    setBusy(true);
    setError("");
    setQuiz(null);
    setResult(null);
    setAnswers({});
    try {
      const { data } = await api.post<QuizOut>(`/quiz/generate/${documentId}`, null, { params: { num_questions: 5, weak_only: forceWeakOnly } });
      setQuiz(data);
    } catch (err) {
      setError(getApiError(err, "Could not generate the quiz."));
    } finally {
      setBusy(false);
    }
  }, [documentId, weakOnly]);

  const selectedDocument = documents.find((document) => document.id === documentId);

  useEffect(() => {
    if (!autoGenerate || !documentId || selectedDocument?.status !== "ready" || autoGenerateStarted.current) return;
    autoGenerateStarted.current = true;
    setAutoGenerate(false);
    void generateQuiz(true);
  }, [autoGenerate, documentId, selectedDocument?.status, generateQuiz]);

  async function submitQuiz(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!quiz) return;
    const submitted = Object.entries(answers).map(([questionId, selectedAnswer]) => ({ question_id: Number(questionId), selected_answer: selectedAnswer }));
    if (!submitted.length) {
      setError("Choose at least one answer before submitting.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const { data } = await api.post<QuizAttemptResponse>("/quiz/attempt", { quiz_id: quiz.id, answers: submitted });
      setResult(data);
    } catch (err) {
      setError(getApiError(err, "Could not submit your answers."));
    } finally {
      setBusy(false);
    }
  }

  const generatedQuestions = quiz?.questions ?? [];

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <header><p className="text-sm font-semibold uppercase tracking-wide text-indigo-600">Adaptive practice</p><h1 className="mt-1 text-3xl font-bold text-slate-950">Diagnostic quiz</h1><p className="mt-2 text-sm text-slate-600">Questions are generated from your PDF. Weak-topic drills use topics with enough recorded answers that fall below the configured accuracy threshold.</p></header>

        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="grid gap-4 sm:grid-cols-[1fr_auto] sm:items-end">
          <label className="block text-sm font-medium text-slate-700">Study material<select value={documentId} onChange={(event) => setDocumentId(event.target.value ? Number(event.target.value) : "")} className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm"><option value="">Choose a ready PDF</option>{documents.map((document) => <option key={document.id} value={document.id} disabled={document.status !== "ready"}>{document.title}{document.status !== "ready" ? ` · ${document.status}` : ""}</option>)}</select></label>
          <button type="button" onClick={() => void generateQuiz(weakOnly)} disabled={!documentId || selectedDocument?.status !== "ready" || busy} className="inline-flex items-center justify-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50">{busy && !quiz ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <RotateCcw className="h-4 w-4" />} {weakOnly ? "Generate weak-topic drill" : "Generate quiz"}</button>
        </div>
          <label className="mt-4 flex cursor-pointer items-start gap-3 rounded-xl bg-indigo-50 p-3.5 text-sm text-indigo-950"><input type="checkbox" checked={weakOnly} onChange={(event) => setWeakOnly(event.target.checked)} className="mt-0.5 h-4 w-4 accent-indigo-600" /><span><span className="font-semibold">Drill weak topics only</span><span className="mt-0.5 block text-indigo-800">Topics need enough recorded answers to be classified as weak. The quiz will explain if none qualify yet.</span></span></label>
      </section>

      {selectedDocument && selectedDocument.status !== "ready" && <p className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">This PDF is {selectedDocument.status}. Quizzes are available when processing finishes.</p>}

      {error && <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</p>}

      {quiz && !result && <form onSubmit={submitQuiz} className="space-y-4"><div><h2 className="text-xl font-semibold text-slate-900">{quiz.title}</h2><p className="mt-1 text-sm text-slate-500">Choose an answer for each question. Unanswered questions are marked incorrect.</p></div>{generatedQuestions.map((question, index) => <fieldset key={question.id} className="rounded-2xl border border-slate-200 bg-white p-5"><legend className="font-semibold text-slate-900">{index + 1}. {question.prompt}</legend><div className="mb-3 mt-2 flex items-center justify-between gap-3"><p className="text-xs text-slate-500">{question.topic_name}{question.source_page ? ` · page ${question.source_page}` : ""}</p><ReadAloudButton text={`${question.prompt}. ${question.options.join(". ")}`} /></div><div className="space-y-2">{question.options.map((option, optionIndex) => { const letter = String.fromCharCode(65 + optionIndex); return <label key={`${question.id}-${letter}`} className={`flex cursor-pointer items-start gap-3 rounded-lg border p-3 text-sm ${answers[question.id] === letter ? "border-indigo-400 bg-indigo-50 text-indigo-950" : "border-slate-200 hover:bg-slate-50"}`}><input type="radio" name={`question-${question.id}`} value={letter} checked={answers[question.id] === letter} onChange={() => setAnswers((current) => ({ ...current, [question.id]: letter }))} className="mt-0.5 accent-indigo-600" /><span>{option}</span></label>; })}</div></fieldset>)}<button type="submit" disabled={busy} className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50">{busy && <LoaderCircle className="h-4 w-4 animate-spin" />} Submit answers</button></form>}

      {result && quiz && <section className="space-y-5"><div className="rounded-2xl bg-emerald-50 p-6"><div className="flex items-center gap-3"><CheckCircle2 className="h-7 w-7 text-emerald-700" /><div><h2 className="text-xl font-bold text-emerald-950">Quiz complete · {result.score}%</h2><p className="text-sm text-emerald-800">{result.correct_count} of {result.total_questions} correct. Your topic progress has been updated.</p></div></div></div>{result.weak_topics.length > 0 && <div className="rounded-2xl border border-rose-200 bg-white p-5"><h3 className="font-semibold text-slate-900">Topics to strengthen</h3><ul className="mt-2 space-y-1 text-sm text-slate-700">{result.weak_topics.map((topic) => <li key={topic.topic_id}>{topic.topic_name} · {topic.accuracy}%</li>)}</ul><button type="button" onClick={() => { setWeakOnly(true); void generateQuiz(true); }} disabled={busy} className="mt-4 inline-flex items-center gap-2 rounded-lg bg-rose-600 px-3.5 py-2 text-sm font-semibold text-white hover:bg-rose-700 disabled:opacity-50"><Target className="h-4 w-4" /> Drill weak topics</button></div>}<div className="space-y-3">{result.graded_questions.map((graded, index) => { const q = quiz.questions.find((item) => item.id === graded.question_id); const correctOption = q?.options.find((option, optionIndex) => String.fromCharCode(65 + optionIndex) === graded.correct_answer); return <article key={graded.question_id} className="rounded-xl border border-slate-200 bg-white p-4"><p className="font-medium text-slate-900">{index + 1}. {q?.prompt}</p><p className={`mt-2 text-sm font-semibold ${graded.is_correct ? "text-emerald-700" : "text-rose-700"}`}>{graded.is_correct ? "Correct" : `Correct answer: ${correctOption ?? graded.correct_answer}`}</p><p className="mt-1 text-sm leading-6 text-slate-600">{graded.explanation}{graded.source_page ? ` (Page ${graded.source_page})` : ""}</p></article>; })}</div><div className="flex flex-wrap gap-3"><button type="button" onClick={() => void generateQuiz(false)} disabled={busy} className="inline-flex items-center gap-2 rounded-lg border border-slate-300 px-3.5 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"><RotateCcw className="h-4 w-4" /> Try another quiz</button><Link href="/weaknesses" className="inline-flex items-center gap-2 rounded-lg border border-slate-300 px-3.5 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"><ArrowLeft className="h-4 w-4" /> View topic progress</Link></div></section>}
    </div>
  );
}
