"use client";

import { Suspense, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { useSearchParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BookOpen,
  Bot,
  Calculator,
  Check,
  CheckCircle2,
  Compass,
  Copy,
  FileText,
  History,
  Loader2,
  Plus,
  Send,
  Sparkles,
  X,
} from "lucide-react";
import { API_BASE_URL, API_CONFIGURATION_ERROR, api, getApiError } from "@/lib/api";
import { getStoredUser, getToken } from "@/lib/auth";
import { parseSSEBlocks } from "@/lib/sse";
import { MarkdownRenderer } from "@/features/chat/MarkdownRenderer";
import { SourceCitation } from "@/features/chat/SourceCitation";
import { ReadAloudButton } from "@/features/accessibility/ReadAloudButton";
import type {
  BuddyMode,
  ChatMessage,
  Citation,
  ConversationSummary,
  DocumentOut,
} from "@/types/api";

interface BuddyMessage extends ChatMessage {
  followUps?: string[];
  streaming?: boolean;
  error?: boolean;
  grounded?: boolean;
}

const MODES: {
  id: BuddyMode;
  label: string;
  desc: string;
  icon: React.ComponentType<{ className?: string }>;
  starters: string[];
}[] = [
  {
    id: "learn",
    label: "Learn",
    desc: "Beginner-to-advanced concept mastery",
    icon: BookOpen,
    starters: [
      "Explain normalization from 1NF to BCNF step by step",
      "How does Write-Ahead Logging guarantee durability?",
    ],
  },
  {
    id: "solve",
    label: "Solve",
    desc: "Step-by-step math, physics & CS problems",
    icon: Calculator,
    starters: [
      "Derive the time complexity of B+ Tree range search",
      "Solve a projectile launched at 20 m/s at 45 degrees",
    ],
  },
  {
    id: "real_life",
    label: "Real-Life",
    desc: "Practical engineering & everyday examples",
    icon: Compass,
    starters: [
      "How do banks use ACID transactions during UPI transfers?",
      "Where are B+ Trees used in real databases like PostgreSQL?",
    ],
  },
  {
    id: "test",
    label: "Test",
    desc: "Interactive diagnostic knowledge checks",
    icon: CheckCircle2,
    starters: [
      "Quiz me on Strict Two-Phase Locking without showing the answer first",
      "Give me a tricky BCNF scenario and grade my response",
    ],
  },
];

const CHAT_CLIENT_TIMEOUT_MS = 90_000;

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    await navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  return (
    <button
      type="button"
      onClick={handleCopy}
      className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2 py-1 text-xs font-medium text-slate-600 hover:bg-slate-50 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
    >
      {copied ? <Check className="h-3 w-3 text-emerald-500" /> : <Copy className="h-3 w-3" />}
      {copied ? "Copied" : "Copy"}
    </button>
  );
}

function ChatWorkspace() {
  const searchParams = useSearchParams();
  const queryClient = useQueryClient();

  const [mode, setMode] = useState<BuddyMode>("learn");
  const [selectedDocId, setSelectedDocId] = useState<number | null>(null);
  const [grounded, setGrounded] = useState(true);
  const [simplify, setSimplify] = useState(false);
  const [language, setLanguage] = useState("English");

  const [conversationId, setConversationId] = useState<number | null>(null);
  const [messages, setMessages] = useState<BuddyMessage[]>([]);
  const [input, setInput] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [streamStatus, setStreamStatus] = useState("Thinking...");

  const bottomRef = useRef<HTMLDivElement | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const sendingRef = useRef(false);
  const manualNewChatRef = useRef(false);
  const initialQueryHandled = useRef(false);

  // Hydrate saved study preferences
  useEffect(() => {
    const user = getStoredUser() as (ReturnType<typeof getStoredUser> & {
      explanation_style?: string;
      preferred_language?: string
    }) | null;
    if (user?.explanation_style === "simplified") setSimplify(true);
    if (user?.preferred_language) setLanguage(user.preferred_language);
  }, []);

  const { data: docs = [] } = useQuery({
    queryKey: ["documents"],
    queryFn: async () => (await api.get<DocumentOut[]>("/documents")).data,
  });
  const readyDocs = docs.filter((d) => d.status === "ready");

  useEffect(() => {
    if (!selectedDocId && readyDocs.length > 0) {
      setSelectedDocId(readyDocs[0].id);
    } else if (readyDocs.length === 0) {
      setGrounded(false);
    }
  }, [readyDocs, selectedDocId]);

  const conversationsQuery = useQuery({
    queryKey: ["conversations", selectedDocId, grounded],
    enabled: Boolean(selectedDocId) || !grounded,
    queryFn: async () => {
      if (grounded && selectedDocId) {
        return (await api.get<ConversationSummary[]>(`/chat/conversations?document_id=${selectedDocId}`)).data;
      }
      return (await api.get<ConversationSummary[]>("/chat/conversations?general_only=true")).data;
    },
  });
  const conversations = useMemo(() => conversationsQuery.data ?? [], [conversationsQuery.data]);

  // Auto-load latest conversation when switching documents
  useEffect(() => {
    if (manualNewChatRef.current) {
      manualNewChatRef.current = false;
      return;
    }

    if (!selectedDocId && grounded) {
      setMessages([]);
      setConversationId(null);
      return;
    }

    if (!conversationsQuery.isSuccess) return;

    const loadHistory = async () => {
      try {
        const latestConversation = conversations[0];
        if (latestConversation) {
          const { data } = await api.get<ChatMessage[]>(`/chat/conversations/${latestConversation.id}/messages`);
          setConversationId(latestConversation.id);
          setMessages(
            data.map((message) => ({
              ...message,
              grounded: Boolean(latestConversation.document_id),
            }))
          );
        } else {
          setMessages([]);
          setConversationId(null);
        }
      } catch {
        setMessages([]);
      }
    };

    loadHistory();
  }, [selectedDocId, grounded, conversationsQuery.isSuccess, conversations]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isStreaming]);

  const loadConversation = async (convId: number) => {
    try {
      const { data } = await api.get<ChatMessage[]>(`/chat/conversations/${convId}/messages`);
      const selectedConversation = conversations.find((conversation) => conversation.id === convId);
      setConversationId(convId);
      setMessages(
        data.map((message) => ({
          ...message,
          grounded: Boolean(selectedConversation?.document_id),
        }))
      );
      setShowHistory(false);
      setError(null);
    } catch (err) {
      setError(getApiError(err, "Could not load conversation history."));
    }
  };

  const startNewChat = () => {
    if (abortRef.current) {
      abortRef.current.abort();
      abortRef.current = null;
    }
    manualNewChatRef.current = true;
    setConversationId(null);
    setMessages([]);
    setError(null);
    setShowHistory(false);
    setIsStreaming(false);
  };

  const sendPrompt = async (promptText: string) => {
    const trimmed = promptText.trim();
    if (!trimmed || isStreaming || sendingRef.current) return;
    if (API_CONFIGURATION_ERROR) {
      setError(API_CONFIGURATION_ERROR);
      return;
    }
    if (grounded && !selectedDocId) {
      setError("Select an indexed PDF or switch Grounded Mode OFF to ask general questions.");
      return;
    }

    sendingRef.current = true;
    setError(null);
    setInput("");
    setIsStreaming(true);
    setStreamStatus(grounded && selectedDocId ? "Starting PDF search..." : "Connecting to AI Buddy...");

    const userMsgId = Date.now();
    const assistantMsgId = userMsgId + 1;

    setMessages((prev) => [
      ...prev,
      { id: userMsgId, role: "user", content: trimmed, citations: [], created_at: new Date().toISOString() },
      {
        id: assistantMsgId,
        role: "assistant",
        content: "",
        citations: [],
        grounded: grounded && Boolean(selectedDocId),
        streaming: true,
        created_at: new Date().toISOString(),
      },
    ]);

    const controller = new AbortController();
    abortRef.current = controller;
    let timedOut = false;
    const timeoutId = window.setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, CHAT_CLIENT_TIMEOUT_MS);

    try {
      const token = getToken();
      const response = await fetch(`${API_BASE_URL}/chat/stream`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({
          question: trimmed,
          document_id: selectedDocId,
          conversation_id: conversationId,
          mode,
          grounded: grounded && Boolean(selectedDocId),
          simplify,
          language,
        }),
        signal: controller.signal,
      });

      if (!response.ok || !response.body) {
        let detail = "AI Buddy failed to respond. Please retry.";
        try {
          const errJson = await response.json();
          if (typeof errJson?.detail === "string") detail = errJson.detail;
        } catch {
          // ignore parse error
        }
        throw new Error(detail);
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let receivedDone = false;

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const { events, remainder } = parseSSEBlocks(buffer, "");
        buffer = remainder;

        for (const event of events) {
          if (!event.data) continue;
          const parsed = JSON.parse(event.data);

          if (event.event === "meta") {
            if (parsed.conversation_id) setConversationId(parsed.conversation_id);
            if (typeof parsed.grounded === "boolean") {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantMsgId ? { ...m, grounded: parsed.grounded } : m
                )
              );
            }
            if (Array.isArray(parsed.citations)) {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantMsgId ? { ...m, citations: parsed.citations as Citation[] } : m
                )
              );
            }
          } else if (event.event === "status" && typeof parsed.message === "string") {
            setStreamStatus(parsed.message);
          } else if (event.event === "token" && typeof parsed.text === "string") {
            setStreamStatus("Writing your answer...");
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId ? { ...m, content: m.content + parsed.text } : m
              )
            );
          } else if (event.event === "done") {
            receivedDone = true;
            if (parsed.conversation_id) setConversationId(parsed.conversation_id);
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId
                  ? {
                      ...m,
                      citations: Array.isArray(parsed.citations) ? parsed.citations : m.citations,
                      grounded: typeof parsed.grounded === "boolean" ? parsed.grounded : m.grounded,
                      followUps: Array.isArray(parsed.follow_ups) ? parsed.follow_ups : [],
                      status: "completed",
                      streaming: false,
                    }
                  : m
              )
            );
            if (selectedDocId || !grounded) {
              queryClient.invalidateQueries({ queryKey: ["conversations", selectedDocId, grounded] });
            }
          } else if (event.event === "error") {
            throw new Error(parsed.detail || "Stream interrupted.");
          }
        }
      }

      if (buffer.trim()) {
        const { events } = parseSSEBlocks(buffer, "");
        for (const event of events) {
          if (event.event === "done" && event.data) {
            const parsed = JSON.parse(event.data);
            receivedDone = true;
            if (parsed.conversation_id) setConversationId(parsed.conversation_id);
          }
        }
      }
      if (!receivedDone) {
        throw new Error("The response stream ended before AI Buddy finished. Please retry.");
      }
    } catch (err: unknown) {
      if (err instanceof Error && err.name === "AbortError") {
        const stopMessage = timedOut
          ? "AI Buddy took too long to respond. Please retry, or use a more specific question."
          : "Response stopped. You can ask another question whenever you're ready.";
        if (timedOut) setError(stopMessage);
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantMsgId
              ? {
                  ...m,
                  content: m.content || stopMessage,
                  status: timedOut ? "failed" : "interrupted",
                  error: timedOut,
                  streaming: false,
                }
              : m
          )
        );
      } else {
        const msg = err instanceof Error ? err.message : "Could not reach AI Buddy.";
        const recoveryHint =
          grounded && mode !== "solve"
            ? "Please retry, or switch off Grounded PDF Citations to ask generally."
            : "Please retry.";
        setError(msg);
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantMsgId
              ? {
                  ...m,
                  content: m.content
                    ? `${m.content}\n\n**Response interrupted:** ${msg}`
                    : `**AI Buddy couldn't reply:** ${msg}\n\n${recoveryHint}`,
                  error: true,
                  status: "failed",
                  streaming: false,
                }
              : m
          )
        );
      }
    } finally {
      window.clearTimeout(timeoutId);
      setMessages((prev) =>
        prev.map((m) => (m.id === assistantMsgId ? { ...m, streaming: false } : m))
      );
      setIsStreaming(false);
      sendingRef.current = false;
      abortRef.current = null;
    }
  };

  const stopStreaming = () => {
    if (abortRef.current) {
      abortRef.current.abort();
      abortRef.current = null;
    }
  };

  // Handle ?q=... launched from Dashboard Quick Ask
  useEffect(() => {
    const q = searchParams.get("q");
    if (q && !initialQueryHandled.current) {
      initialQueryHandled.current = true;
      setInput(q);
    }
  }, [searchParams]);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    sendPrompt(input);
  };

  const activeModeMeta = MODES.find((m) => m.id === mode) ?? MODES[0];

  return (
    <div className="flex h-[calc(100vh-7.5rem)] gap-4">
      {/* Main Conversational Workspace */}
      <div className="flex min-w-0 flex-1 flex-col gap-3">
        {/* Top Bar: 4 Modes + Document & Grounding Controls */}
        <div className="rounded-2xl border border-slate-200 bg-white p-3.5 shadow-sm dark:border-slate-700 dark:bg-slate-800">
          {/* 4 AI Buddy Modes */}
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="AI Buddy mode">
              {MODES.map(({ id, label, icon: Icon }) => {
                const active = mode === id;
                return (
                  <button
                    key={id}
                    type="button"
                    role="tab"
                    aria-selected={active}
                    onClick={() => setMode(id)}
                    className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold transition ${
                      active
                        ? "bg-gradient-to-r from-indigo-600 to-purple-600 text-white shadow-sm"
                        : "border border-slate-300 bg-white text-slate-600 hover:bg-slate-50 dark:border-slate-600 dark:bg-slate-700 dark:text-slate-300 dark:hover:bg-slate-600"
                    }`}
                  >
                    <Icon className="h-3.5 w-3.5" />
                    {label}
                  </button>
                );
              })}
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={startNewChat}
                className="inline-flex items-center gap-1 rounded-xl border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50 dark:border-slate-600 dark:bg-slate-700 dark:text-slate-300 dark:hover:bg-slate-600"
              >
                <Plus className="h-3.5 w-3.5" />
                New Chat
              </button>
              <button
                type="button"
                onClick={() => setShowHistory((h) => !h)}
                aria-pressed={showHistory}
                className={`inline-flex items-center gap-1 rounded-xl border px-2.5 py-1.5 text-xs font-medium transition ${
                  showHistory
                    ? "border-indigo-500 bg-indigo-50 text-indigo-600 dark:bg-indigo-500/20 dark:text-indigo-300"
                    : "border-slate-300 bg-white text-slate-600 hover:bg-slate-50 dark:border-slate-600 dark:bg-slate-700 dark:text-slate-300 dark:hover:bg-slate-600"
                }`}
              >
                <History className="h-3.5 w-3.5" />
                History
              </button>
            </div>
          </div>

          {/* Grounded Context + Accessibility Controls */}
          <div className="flex flex-wrap items-center gap-2.5 border-t border-slate-200 pt-2.5 text-xs dark:border-slate-700">
            <div className="flex items-center gap-2">
              <FileText className="h-3.5 w-3.5 text-indigo-500" />
              <select
                value={selectedDocId ?? ""}
                onChange={(e) => {
                  const val = e.target.value ? Number(e.target.value) : null;
                  setSelectedDocId(val);
                  setConversationId(null);
                  setMessages([]);
                  setError(null);
                }}
                aria-label="Select course PDF"
                className="max-w-[220px] truncate rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium dark:border-slate-600 dark:bg-slate-700 dark:text-slate-200"
              >
                {readyDocs.length === 0 && <option value="">No indexed PDFs</option>}
                {readyDocs.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.title} ({d.page_count}p)
                  </option>
                ))}
              </select>
            </div>

            <button
              type="button"
              disabled={!selectedDocId}
              onClick={() => setGrounded((g) => !g)}
              aria-pressed={grounded}
              title={mode === "solve"
                ? "Solve self-contained math problems directly; PDF citations are used when the selected material provides relevant formulas or methods."
                : "Use the selected PDF as the source for grounded answers."}
              className={`rounded-lg border px-2.5 py-1 font-medium transition disabled:opacity-40 ${
                grounded && selectedDocId
                  ? "border-emerald-500 bg-emerald-50 text-emerald-600 dark:bg-emerald-500/20 dark:text-emerald-400"
                  : "border-slate-300 bg-white text-slate-600 dark:border-slate-600 dark:bg-slate-700 dark:text-slate-300"
              }`}
            >
              {grounded && selectedDocId ? "Grounded PDF Citations: ON" : "General Mode (No PDF Lock)"}
            </button>

            <button
              type="button"
              onClick={() => setSimplify((s) => !s)}
              aria-pressed={simplify}
              className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 font-medium transition ${
                simplify
                  ? "border-amber-500 bg-amber-50 text-amber-600 dark:bg-amber-500/20 dark:text-amber-400"
                  : "border-slate-300 bg-white text-slate-600 dark:border-slate-600 dark:bg-slate-700 dark:text-slate-300"
              }`}
            >
              <Sparkles className="h-3 w-3" />
              Simplify: {simplify ? "ON" : "OFF"}
            </button>

            <select
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              aria-label="Explanation language"
              className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-xs font-medium dark:border-slate-600 dark:bg-slate-700 dark:text-slate-200"
            >
              <option value="English">English</option>
              <option value="Hindi">Hindi</option>
              <option value="Spanish">Spanish</option>
              <option value="French">French</option>
              <option value="Arabic">Arabic</option>
            </select>
          </div>
        </div>

        {/* Message Feed */}
        <div className="flex-1 space-y-4 overflow-y-auto rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-700 dark:bg-slate-800 sm:p-5">
          {messages.length === 0 ? (
            <div className="flex h-full flex-col items-center justify-center text-center">
              <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-r from-indigo-600 to-purple-600 text-white shadow-lg">
                <Bot className="h-6 w-6" />
              </div>
              <h2 className="text-base font-bold text-slate-900 dark:text-slate-100">
                AI Buddy · {activeModeMeta.label} Mode
              </h2>
              <p className="mt-1 max-w-md text-xs text-slate-600 dark:text-slate-400">
                {activeModeMeta.desc}.{" "}
                  {grounded && selectedDocId
                    ? mode === "real_life"
                      ? "PDF theory is cited, then clearly separated from practical examples."
                      : mode === "solve"
                        ? "Solve self-contained problems step by step; cite your PDF when its formulas or methods are relevant."
                        : "Answers are grounded in your selected PDF with verified page citations."
                  : "Ask any concept, math/physics derivation, or practice prompt."}
              </p>

              <div className="mt-5 grid w-full max-w-xl gap-2 sm:grid-cols-2">
                {activeModeMeta.starters.map((starter) => (
                  <button
                    key={starter}
                    type="button"
                    onClick={() => sendPrompt(starter)}
                    disabled={isStreaming}
                    className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-left text-xs text-slate-600 transition hover:border-slate-300 hover:bg-slate-100 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
                  >
                    {starter}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((msg) => (
              <div
                key={msg.id}
                className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
              >
                <div
                  className={`max-w-3xl rounded-2xl px-4 py-3.5 ${
                    msg.error
                      || msg.status === "failed"
                      || msg.status === "interrupted"
                      ? "w-full border border-rose-300 bg-rose-50 text-rose-900 dark:border-rose-500/40 dark:bg-rose-500/10 dark:text-rose-200"
                      : msg.role === "user"
                      ? "bg-gradient-to-r from-indigo-600 to-purple-600 text-sm text-white shadow-sm"
                      : "w-full border border-slate-200 bg-slate-50 dark:border-slate-700 dark:bg-slate-900/50"
                  }`}
                >
                  {msg.role === "user" ? (
                    <p className="whitespace-pre-wrap leading-relaxed">{msg.content}</p>
                  ) : (
                    <>
                      {msg.content ? (
                        <MarkdownRenderer content={msg.content} />
                      ) : (
                        <div className="flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
                          <Loader2 className="h-3.5 w-3.5 animate-spin text-indigo-500" />
                          {streamStatus}
                        </div>
                      )}

                      {(msg.status === "failed" || msg.status === "interrupted") && (
                        <p className="mt-2 text-xs font-semibold text-rose-700 dark:text-rose-300" role="status">
                          {msg.status === "failed" ? "This reply failed." : "This reply was interrupted; the visible text may be incomplete."}
                        </p>
                      )}

                      <SourceCitation
                        citations={msg.citations}
                        grounded={msg.grounded && msg.status === "completed"}
                      />

                      {/* Action Row: Copy + Read-Aloud */}
                      {!msg.streaming && msg.content && !msg.error && msg.status !== "failed" && msg.status !== "interrupted" && (
                        <div className="mt-3 flex flex-wrap items-center gap-2">
                          <CopyButton text={msg.content} />
                          <ReadAloudButton text={msg.content} language={language} />
                        </div>
                      )}

                      {/* Follow-Up Suggestion Chips */}
                      {!msg.streaming && msg.followUps && msg.followUps.length > 0 && (
                        <div className="mt-3 flex flex-wrap gap-1.5 border-t border-slate-200 pt-2.5 dark:border-slate-700">
                          {msg.followUps.map((chip) => (
                            <button
                              key={chip}
                              type="button"
                              disabled={isStreaming}
                              onClick={() => sendPrompt(chip)}
                              className="rounded-full border border-indigo-300 bg-indigo-50 px-3 py-1 text-[11px] font-medium text-indigo-600 transition hover:bg-indigo-100 disabled:opacity-40 dark:border-indigo-500/30 dark:bg-indigo-500/10 dark:text-indigo-300 dark:hover:bg-indigo-500/20"
                            >
                              {chip}
                            </button>
                          ))}
                        </div>
                      )}
                    </>
                  )}
                </div>
              </div>
            ))
          )}
          <div ref={bottomRef} />
        </div>

        {error && (
          <div
            role="alert"
            className="rounded-xl border border-rose-300 bg-rose-50 px-4 py-2.5 text-xs text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-400"
          >
            {error}
          </div>
        )}

        {/* Composer */}
        <form onSubmit={handleSubmit} className="flex gap-2">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            disabled={isStreaming}
            placeholder={`Ask in ${activeModeMeta.label} mode...`}
            className="flex-1 rounded-2xl border border-slate-300 bg-white px-4 py-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100 dark:placeholder:text-slate-500"
          />
          {isStreaming ? (
            <button
              type="button"
              onClick={stopStreaming}
              className="inline-flex items-center gap-2 rounded-2xl border border-rose-500 bg-rose-50 px-5 py-3 text-sm font-semibold text-rose-600 shadow-sm transition hover:bg-rose-100 dark:bg-rose-500/20 dark:hover:bg-rose-500/30"
            >
              <X className="h-4 w-4" />
              Stop
            </button>
          ) : (
            <button
              type="submit"
              disabled={!input.trim() || isStreaming}
              className="inline-flex items-center gap-2 rounded-2xl bg-gradient-to-r from-indigo-600 to-purple-600 px-5 py-3 text-sm font-semibold text-white shadow-sm transition hover:opacity-95 disabled:opacity-45"
            >
              <Send className="h-4 w-4" />
              Send
            </button>
          )}
        </form>
      </div>

      {/* Collapsible Conversation History Panel */}
      {showHistory && (
        <aside className="hidden w-72 shrink-0 flex-col rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-700 dark:bg-slate-800 md:flex">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Conversation History
            </h2>
            <button
              type="button"
              onClick={startNewChat}
              className="text-xs font-semibold text-indigo-600 hover:underline dark:text-indigo-400"
            >
              + New
            </button>
          </div>
          {conversations.length === 0 ? (
            <p className="text-xs text-slate-500 dark:text-slate-400">
              No saved sessions yet.
            </p>
          ) : (
            <ul className="flex-1 space-y-1.5 overflow-y-auto">
              {conversations.map((conv) => (
                <li key={conv.id}>
                  <button
                    type="button"
                    onClick={() => loadConversation(conv.id)}
                    className={`w-full rounded-xl border px-3 py-2 text-left text-xs transition ${
                      conversationId === conv.id
                        ? "border-indigo-500 bg-indigo-50 text-slate-900 dark:bg-indigo-500/20 dark:text-slate-100"
                        : "border-slate-200 text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-400 dark:hover:bg-slate-700"
                    }`}
                  >
                    <p className="truncate font-medium">{conv.title}</p>
                    <p className="mt-0.5 text-[10px] text-slate-500 dark:text-slate-500">
                      {new Date(conv.created_at).toLocaleDateString()}
                    </p>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </aside>
      )}

      {/* Mobile History Drawer */}
      {showHistory && (
        <div className="fixed inset-0 z-50 bg-black/50 md:hidden" onClick={() => setShowHistory(false)}>
          <aside
            className="absolute right-0 top-0 h-full w-80 max-w-full border-l border-slate-200 bg-white p-4 shadow-xl dark:border-slate-700 dark:bg-slate-800"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                History
              </h2>
              <button
                type="button"
                onClick={() => setShowHistory(false)}
                className="text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            {conversations.length === 0 ? (
              <p className="text-xs text-slate-500 dark:text-slate-400">No saved sessions yet.</p>
            ) : (
              <ul className="space-y-1.5 overflow-y-auto">
                {conversations.map((conv) => (
                  <li key={conv.id}>
                    <button
                      type="button"
                      onClick={() => {
                        loadConversation(conv.id);
                        setShowHistory(false);
                      }}
                      className="w-full rounded-xl border border-slate-200 px-3 py-2 text-left text-xs hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-700"
                    >
                      <p className="truncate font-medium text-slate-900 dark:text-slate-100">
                        {conv.title}
                      </p>
                      <p className="mt-0.5 text-[10px] text-slate-500">
                        {new Date(conv.created_at).toLocaleDateString()}
                      </p>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </aside>
        </div>
      )}
    </div>
  );
}

export default function ChatPage() {
  return (
    <Suspense
      fallback={
        <div className="flex h-64 items-center justify-center text-sm text-slate-500 dark:text-slate-400">
          Loading AI Buddy...
        </div>
      }
    >
      <ChatWorkspace />
    </Suspense>
  );
}
