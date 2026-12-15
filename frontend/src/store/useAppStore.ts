import { create } from "zustand";
import { persist } from "zustand/middleware";

interface AppState {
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
  dyslexicFont: boolean;
  highContrast: boolean;
  reduceMotion: boolean;
  fontScale: number;
}) {
  if (typeof document === "undefined") return;
  document.documentElement.classList.toggle("font-dyslexic", state.dyslexicFont);
  document.documentElement.classList.toggle("high-contrast", state.highContrast);
  document.documentElement.classList.toggle("reduce-motion", state.reduceMotion);
  document.documentElement.style.setProperty("--font-scale", String(state.fontScale));
}

export const useAppStore = create<AppState>()(
  persist(
    (set, get) => ({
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
      onRehydrateStorage: () => (state) => {
        if (state) applyDomPrefs(state);
      },
    }
  )
);
