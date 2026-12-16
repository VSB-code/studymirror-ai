import { create } from "zustand";
import { persist } from "zustand/middleware";

interface AppState {
  theme: "light" | "dark";
  toggleTheme: () => void;
  focusMode: boolean;
  toggleFocusMode: () => void;
  selectedDocId: number | null;
  setSelectedDocId: (id: number | null) => void;
  dyslexicFont: boolean;
  highContrast: boolean;
  reduceMotion: boolean;
  fontScale: number;
  toggleDyslexic: () => void;
  toggleHighContrast: () => void;
  toggleReduceMotion: () => void;
  increaseFontScale: () => void;
  decreaseFontScale: () => void;
  resetFontScale: () => void;
}

function applyDomPrefs(state: {
  theme: "light" | "dark";
  dyslexicFont: boolean;
  highContrast: boolean;
  reduceMotion: boolean;
  focusMode: boolean;
  fontScale: number;
}) {
  if (typeof document === "undefined") return;
  document.documentElement.classList.toggle("font-dyslexic", state.dyslexicFont);
  document.documentElement.classList.toggle("high-contrast", state.highContrast);
  document.documentElement.classList.toggle("reduce-motion", state.reduceMotion);
  document.documentElement.classList.toggle("focus-mode", state.focusMode);
  document.documentElement.dataset.theme = state.theme;
  document.documentElement.style.setProperty("--font-scale", String(state.fontScale));
}

export const useAppStore = create<AppState>()(
  persist(
    (set, get) => ({
      theme: "light",
      toggleTheme: () => {
        const theme = get().theme === "light" ? "dark" : "light";
        set({ theme });
        applyDomPrefs({ ...get(), theme });
      },
      focusMode: false,
      toggleFocusMode: () => {
        const focusMode = !get().focusMode;
        set({ focusMode });
        applyDomPrefs({ ...get(), focusMode });
      },
      selectedDocId: null,
      setSelectedDocId: (id) => set({ selectedDocId: id }),
      dyslexicFont: false,
      highContrast: false,
      reduceMotion: false,
      fontScale: 1,
      toggleDyslexic: () => {
        const next = !get().dyslexicFont;
        set({ dyslexicFont: next });
        applyDomPrefs({ ...get(), dyslexicFont: next });
      },
      toggleHighContrast: () => {
        const next = !get().highContrast;
        set({ highContrast: next });
        applyDomPrefs({ ...get(), highContrast: next });
      },
      toggleReduceMotion: () => {
        const next = !get().reduceMotion;
        set({ reduceMotion: next });
        applyDomPrefs({ ...get(), reduceMotion: next });
      },
      increaseFontScale: () => {
        const next = Math.min(1.35, Number((get().fontScale + 0.1).toFixed(2)));
        set({ fontScale: next });
        applyDomPrefs({ ...get(), fontScale: next });
      },
      decreaseFontScale: () => {
        const next = Math.max(0.85, Number((get().fontScale - 0.1).toFixed(2)));
        set({ fontScale: next });
        applyDomPrefs({ ...get(), fontScale: next });
      },
      resetFontScale: () => {
        set({ fontScale: 1 });
        applyDomPrefs({ ...get(), fontScale: 1 });
      },
    }),
    {
      name: "studymirror_prefs",
      merge: (persisted, current) => {
        const saved = (persisted ?? {}) as Partial<AppState>;
        const scale = typeof saved.fontScale === "number" && Number.isFinite(saved.fontScale)
          ? Math.min(1.35, Math.max(0.85, saved.fontScale))
          : current.fontScale;
        return {
          ...current,
          theme: saved.theme === "dark" ? "dark" : "light",
          focusMode: typeof saved.focusMode === "boolean" ? saved.focusMode : false,
          selectedDocId: typeof saved.selectedDocId === "number" && saved.selectedDocId > 0
            ? saved.selectedDocId
            : null,
          dyslexicFont: typeof saved.dyslexicFont === "boolean" ? saved.dyslexicFont : false,
          highContrast: typeof saved.highContrast === "boolean" ? saved.highContrast : false,
          reduceMotion: typeof saved.reduceMotion === "boolean" ? saved.reduceMotion : false,
          fontScale: scale,
        };
      },
      onRehydrateStorage: () => (state) => {
        if (state) applyDomPrefs(state);
      },
    }
  )
);
