"use client";

import { useEffect, useRef, useState } from "react";
import { Pause, Play, RotateCcw, X } from "lucide-react";

export function PomodoroModal({
  open,
  onClose,
  defaultMinutes = 25,
  topicLabel,
}: {
  open: boolean;
  onClose: () => void;
  defaultMinutes?: number;
  topicLabel?: string;
}) {
  const [secondsLeft, setSecondsLeft] = useState(defaultMinutes * 60);
  const [running, setRunning] = useState(false);
  const [mode, setMode] = useState<"focus" | "break">("focus");
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    if (!open) {
      setRunning(false);
      return;
    }
    setSecondsLeft(defaultMinutes * 60);
    setMode("focus");
  }, [open, defaultMinutes]);

  useEffect(() => {
    if (!running) return;

    intervalRef.current = setInterval(() => {
      setSecondsLeft((s) => {
        if (s <= 1) {
          // Auto-switch focus <-> break
          setMode((prev) => {
            const next = prev === "focus" ? "break" : "focus";
            setSecondsLeft(next === "focus" ? defaultMinutes * 60 : 5 * 60);
            return next;
          });
          return 0;
        }
        return s - 1;
      });
    }, 1000);

    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current);
    };
  }, [running, defaultMinutes]);

  if (!open) return null;

  const mins = Math.floor(secondsLeft / 60);
  const secs = secondsLeft % 60;
  const pct = mode === "focus" ? ((defaultMinutes * 60 - secondsLeft) / (defaultMinutes * 60)) * 100 : 0;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-xs">
      <div className="w-full max-w-sm rounded-2xl border border-slate-200 bg-white p-6 shadow-xl">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-bold text-slate-900">
            {mode === "focus" ? "Focus Session" : "Short Break"}
          </h2>
          <button onClick={onClose} className="rounded-lg p-1 text-slate-500 hover:bg-slate-100" aria-label="Close timer">
            <X className="h-4 w-4" />
          </button>
        </div>
        {topicLabel && (
          <p className="mt-1 text-xs text-indigo-700 font-medium">Studying: {topicLabel}</p>
        )}
        <div className="my-6 text-center">
          <p className="text-5xl font-bold tabular-nums text-slate-900">
            {String(mins).padStart(2, "0")}:{String(secs).padStart(2, "0")}
          </p>
          <div className="mt-3 h-2 w-full overflow-hidden rounded-full bg-slate-100">
            <div
              className="h-full bg-indigo-600 transition-all"
              style={{ width: `${Math.min(100, pct)}%` }}
            />
          </div>
        </div>
        <div className="flex items-center justify-center gap-2">
          <button
            type="button"
            onClick={() => setRunning((r) => !r)}
            className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-5 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
          >
            {running ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
            {running ? "Pause" : "Start"}
          </button>
          <button
            type="button"
            onClick={() => {
              setRunning(false);
              setMode("focus");
              setSecondsLeft(defaultMinutes * 60);
            }}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            <RotateCcw className="h-4 w-4" /> Reset
          </button>
        </div>
      </div>
    </div>
  );
}
