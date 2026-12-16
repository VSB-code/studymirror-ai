(() => {
  try {
    const raw = localStorage.getItem("studymirror_prefs");
    if (!raw) return;
    const parsed = JSON.parse(raw);
    const prefs = parsed && typeof parsed === "object" ? parsed.state : null;
    if (!prefs || typeof prefs !== "object") return;
    const root = document.documentElement;
    root.dataset.theme = prefs.theme === "dark" ? "dark" : "light";
    if (typeof prefs.dyslexicFont === "boolean") {
      root.classList.toggle("font-dyslexic", prefs.dyslexicFont);
    }
    if (typeof prefs.highContrast === "boolean") {
      root.classList.toggle("high-contrast", prefs.highContrast);
    }
    if (typeof prefs.reduceMotion === "boolean") {
      root.classList.toggle("reduce-motion", prefs.reduceMotion);
    }
    if (typeof prefs.focusMode === "boolean") {
      root.classList.toggle("focus-mode", prefs.focusMode);
    }
    if (typeof prefs.fontScale === "number" && Number.isFinite(prefs.fontScale)) {
      const scale = Math.min(1.35, Math.max(0.85, prefs.fontScale));
      root.style.setProperty("--font-scale", String(scale));
    }
  } catch {
    // Invalid or unavailable local settings should never prevent the app loading.
  }
})();
