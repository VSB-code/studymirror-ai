"use client";

import { useEffect, useState } from "react";
import { AArrowDown, AArrowUp, Contrast, Eye, Moon, Sun, Timer, Waves } from "lucide-react";
import { useAppStore } from "@/store/useAppStore";
import { PomodoroModal } from "@/features/wellbeing/PomodoroModal";

export function AccessibilityToolbar() {
  const {
    dyslexicFont,
    theme,
    highContrast,
    reduceMotion,
    fontScale,
    toggleDyslexic,
    toggleTheme,
    toggleHighContrast,
    toggleReduceMotion,
    increaseFontScale,
    decreaseFontScale,
    resetFontScale,
  } = useAppStore();
  const [pomoOpen, setPomoOpen] = useState(false);

  useEffect(() => {
    document.documentElement.classList.toggle("font-dyslexic", dyslexicFont);
    document.documentElement.classList.toggle("high-contrast", highContrast);
    document.documentElement.style.setProperty("--font-scale", String(fontScale));
  }, [dyslexicFont, highContrast, fontScale]);

  return (
    <>
      <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Accessibility controls">
        <button
          type="button"
          onClick={toggleTheme}
          aria-label={`Switch to ${theme === "light" ? "dark" : "light"} theme`}
          title={`Switch to ${theme === "light" ? "dark" : "light"} theme`}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
        >
          {theme === "light" ? <Moon className="h-3.5 w-3.5" /> : <Sun className="h-3.5 w-3.5" />}
          <span>Theme</span>
        </button>
        <button
          type="button"
          onClick={toggleDyslexic}
          aria-pressed={dyslexicFont}
          title="Toggle OpenDyslexic typeface"
          className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
            dyslexicFont
              ? "border-indigo-600 bg-indigo-600 text-white"
              : "border-slate-300 bg-white text-slate-700 hover:bg-slate-100"
          }`}
        >
          <Eye className="h-3.5 w-3.5" />
          <span>Dyslexic</span>
        </button>
        <div className="inline-flex items-center rounded-lg border border-slate-300 bg-white">
          <button
            type="button"
            onClick={decreaseFontScale}
            aria-label="Decrease text size"
            className="p-1.5 text-slate-600 hover:bg-slate-100"
          >
            <AArrowDown className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={resetFontScale}
            title="Reset text size"
            className="px-2 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-100"
          >
            {Math.round(fontScale * 100)}%
          </button>
          <button
            type="button"
            onClick={increaseFontScale}
            aria-label="Increase text size"
            className="p-1.5 text-slate-600 hover:bg-slate-100"
          >
            <AArrowUp className="h-3.5 w-3.5" />
          </button>
        </div>
        <button
          type="button"
          onClick={toggleHighContrast}
          aria-pressed={highContrast}
          title="Toggle High Contrast Mode"
          className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
            highContrast
              ? "border-amber-500 bg-amber-500 text-slate-950"
              : "border-slate-300 bg-white text-slate-700 hover:bg-slate-100"
          }`}
        >
          <Contrast className="h-3.5 w-3.5" />
          <span>Contrast</span>
        </button>
        <button
          type="button"
          onClick={toggleReduceMotion}
          aria-pressed={reduceMotion}
          title="Reduce interface motion"
          className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium ${reduceMotion ? "border-indigo-600 bg-indigo-600 text-white" : "border-slate-300 bg-white text-slate-700 hover:bg-slate-100"}`}
        >
          <Waves aria-hidden="true" className="h-3.5 w-3.5" />
          <span>Reduce motion</span>
        </button>
        <button
          type="button"
          onClick={() => setPomoOpen(true)}
          title="Open 25/5 Pomodoro Focus Timer"
          className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-300 bg-emerald-50 px-2.5 py-1.5 text-xs font-semibold text-emerald-800 hover:bg-emerald-100"
        >
          <Timer className="h-3.5 w-3.5" />
          <span>Focus</span>
        </button>
      </div>
      <PomodoroModal open={pomoOpen} onClose={() => setPomoOpen(false)} />
    </>
  );
}
