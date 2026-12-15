"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import { BookOpen, LoaderCircle, Send } from "lucide-react";
import { api, getApiError } from "@/lib/api";
import type { ChatAskResponse, ChatMessage, DocumentOut } from "@/types/api";

export default function ChatPage() {
  const [documents, setDocuments] = useState<DocumentOut[]>([]);
  const [documentId, setDocumentId] = useState<number | "">("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [conversationId, setConversationId] = useState<number | null>(null);
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const requestedId = Number(new URLSearchParams(window.location.search).get("document_id"));
    api.get<DocumentOut[]>("/documents").then(({ data }) => {
      setDocuments(data);
      const ready = data.filter((document) => document.status === "ready");
      setDocumentId(Number.isFinite(requestedId) && ready.some((doc) => doc.id === requestedId) ? requestedId : ready[0]?.id ?? "");
    }).catch((err: unknown) => setError(getApiError(err, "Could not load study materials."))).finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (!documentId) { setMessages([]); setConversationId(null); return; }
    let active = true;
    setMessages([]);
    setConversationId(null);
    api.get<ChatMessage[]>(`/chat/history/${documentId}`).then(({ data }) => {
      if (!active) return;
      setMessages(data);
      setConversationId(data[0]?.conversation_id ?? null);
    }).catch((err: unknown) => { if (active) setError(getApiError(err, "Could not load chat history.")); });
    return () => { active = false; };
  }, [documentId]);

  useEffect(() => { bottomRef.current?.scrollIntoView({ behavior: "smooth" }); }, [messages]);

  async function ask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const cleanQuestion = question.trim();
    if (!documentId || cleanQuestion.length < 2) return;
    setSending(true);
    setError("");
    setQuestion("");
    const localId = -Date.now();
    setMessages((current) => [...current, { id: localId, role: "user", content: cleanQuestion, citations: [] }]);
    try {
      const payload: { document_id: number; question: string; conversation_id?: number } = { document_id: documentId, question: cleanQuestion };
      if (conversationId !== null) payload.conversation_id = conversationId;
      const { data } = await api.post<ChatAskResponse>("/chat/ask", payload);
      setConversationId(data.conversation_id);
      setMessages((current) => [...current, { id: localId - 1, conversation_id: data.conversation_id, role: "assistant", content: data.answer, citations: data.citations }]);
    } catch (err) {
      setError(getApiError(err, "Could not answer that question."));
    } finally {
      setSending(false);
    }
  }

  const selectedDocument = documents.find((document) => document.id === documentId);

  return (
    <div className="mx-auto flex h-[calc(100vh-10rem)] min-h-[520px] max-w-4xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-5 py-4"><div><p className="text-xs font-semibold uppercase tracking-wide text-indigo-600">Grounded learning assistant</p><h1 className="mt-0.5 text-xl font-bold text-slate-950">Chat with your PDF</h1></div><select aria-label="Choose a study material" value={documentId} onChange={(event) => setDocumentId(event.target.value ? Number(event.target.value) : "")} className="max-w-xs rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"><option value="">Choose a ready PDF</option>{documents.map((document) => <option key={document.id} value={document.id} disabled={document.status !== "ready"}>{document.title}{document.status !== "ready" ? ` · ${document.status}` : ""}</option>)}</select></header>
      <div className="flex-1 space-y-5 overflow-y-auto bg-slate-50/60 p-5">
        {error && <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</p>}
        {loading ? <div className="flex items-center gap-2 text-sm text-slate-500"><LoaderCircle className="h-4 w-4 animate-spin" /> Loading your materials…</div> : !selectedDocument ? <div className="py-12 text-center"><BookOpen className="mx-auto h-8 w-8 text-indigo-500" /><p className="mt-3 font-semibold text-slate-900">No ready PDF yet</p><p className="mt-1 text-sm text-slate-500">Upload a document and start a grounded conversation.</p></div> : selectedDocument.status !== "ready" ? <p className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">This PDF is {selectedDocument.status}; chat will be available when processing finishes.</p> : messages.length === 0 ? <div className="mx-auto max-w-lg py-12 text-center"><BookOpen className="mx-auto h-9 w-9 text-indigo-500" /><h2 className="mt-3 font-semibold text-slate-900">Ask about {selectedDocument.title}</h2><p className="mt-1 text-sm text-slate-500">Answers use the indexed PDF and include page citations. Your explanation style preference is applied automatically.</p></div> : messages.map((message) => <article key={message.id} className={`max-w-[88%] rounded-2xl p-4 ${message.role === "user" ? "ml-auto bg-indigo-600 text-white" : "border border-slate-200 bg-white text-slate-800"}`}><p className="whitespace-pre-wrap text-sm leading-6">{message.content}</p>{message.citations.length > 0 && <div className={`mt-3 space-y-2 border-t pt-3 ${message.role === "user" ? "border-indigo-400" : "border-slate-100"}`}><p className="text-xs font-semibold">Sources</p>{message.citations.map((citation, index) => <div key={`${citation.chunk_id}-${index}`} className={`rounded-lg p-2 text-xs ${message.role === "user" ? "bg-indigo-500" : "bg-slate-50 text-slate-600"}`}><span className="font-semibold">Page {citation.page_number}</span><span className="ml-2">{citation.snippet}</span></div>)}</div>}</article>)}
        {sending && <div className="flex items-center gap-2 text-sm text-slate-500"><LoaderCircle className="h-4 w-4 animate-spin" /> Looking through your material…</div>}
        <div ref={bottomRef} />
      </div>
      <form onSubmit={ask} className="flex items-end gap-3 border-t border-slate-200 bg-white p-4"><label className="sr-only" htmlFor="chat-question">Your question</label><textarea id="chat-question" rows={2} maxLength={2000} value={question} onChange={(event) => setQuestion(event.target.value)} placeholder="Ask a question about your PDF…" disabled={!selectedDocument || selectedDocument.status !== "ready" || sending} className="max-h-36 min-h-12 flex-1 resize-y rounded-xl border border-slate-300 px-3 py-2.5 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100 disabled:bg-slate-50" /><button type="submit" disabled={!documentId || !question.trim() || sending || selectedDocument?.status !== "ready"} aria-label="Send question" className="inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-indigo-600 text-white hover:bg-indigo-700 disabled:opacity-50"><Send className="h-4 w-4" /></button></form>
    </div>
  );
}
