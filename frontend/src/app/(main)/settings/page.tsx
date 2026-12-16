"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Check, LoaderCircle, Settings2 } from "lucide-react";
import { api, getApiError } from "@/lib/api";
import { updateStoredUser } from "@/lib/auth";
import type { User } from "@/types/api";

export default function SettingsPage() {
  const [user, setUser] = useState<User | null>(null);
  const [sessionMinutes, setSessionMinutes] = useState<25 | 30 | 45>(30);
  const [dailyHours, setDailyHours] = useState("2");
  const [explanationStyle, setExplanationStyle] = useState<"standard" | "simplified">("standard");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);

  const loadProfile = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const { data } = await api.get<User>("/auth/me");
      setUser(data);
      setSessionMinutes(data.preferred_session_minutes);
      setDailyHours(String(data.default_daily_hours));
      setExplanationStyle(data.explanation_style);
    } catch (err) {
      setError(getApiError(err, "Could not load your profile."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadProfile();
  }, [loadProfile]);

  async function savePreferences(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setError("");
    setSaved(false);
    try {
      const { data } = await api.patch<User>("/auth/me/preferences", {
        preferred_session_minutes: sessionMinutes,
        default_daily_hours: Number(dailyHours),
        explanation_style: explanationStyle,
      });
      setUser(data);
      updateStoredUser(data);
      setSaved(true);
    } catch (err) {
      setError(getApiError(err, "Could not save your preferences."));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <header>
        <p className="text-sm font-semibold uppercase tracking-wide text-indigo-600">Your study profile</p>
        <h1 className="mt-1 flex items-center gap-2 text-3xl font-bold text-slate-950">
          <Settings2 aria-hidden="true" className="h-7 w-7" /> Preferences
        </h1>
        <p className="mt-2 text-sm text-slate-600">Choose a study pace once. Your sprint plan and grounded explanations will use these preferences.</p>
      </header>

      {error && <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</p>}
      {loading ? (
        <div className="flex items-center gap-2 text-sm text-slate-500" role="status">
          <LoaderCircle className="h-4 w-4 animate-spin" /> Loading profile...
        </div>
      ) : !user ? (
        <button type="button" onClick={() => void loadProfile()} className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50">Try loading preferences again</button>
      ) : (
        <form onSubmit={savePreferences} className="space-y-6 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="border-b border-slate-100 pb-4">
            <p className="font-semibold text-slate-900">{user.name}</p>
            <p className="mt-1 text-sm text-slate-500">{user.email}</p>
          </div>

          <fieldset>
            <legend className="text-sm font-semibold text-slate-900">Preferred focus session</legend>
            <p className="mt-1 text-xs text-slate-500">This sets the length of each block in your revision plan.</p>
            <div className="mt-3 grid grid-cols-3 gap-3">
              {([25, 30, 45] as const).map((minutes) => (
                <label key={minutes} className={`cursor-pointer rounded-xl border p-3 text-center focus-within:ring-2 focus-within:ring-indigo-600 ${sessionMinutes === minutes ? "border-indigo-500 bg-indigo-50 text-indigo-800" : "border-slate-200 text-slate-700 hover:bg-slate-50"}`}>
                  <input type="radio" className="peer sr-only" name="session-length" value={minutes} checked={sessionMinutes === minutes} onChange={() => setSessionMinutes(minutes)} />
                  <span className="block text-lg font-bold">{minutes}</span><span className="text-xs">minutes</span>
                </label>
              ))}
            </div>
          </fieldset>

          <label className="block text-sm font-semibold text-slate-900">
            Default daily study time <span className="font-normal text-slate-500">(hours)</span>
            <input type="number" min="0.5" max="12" step="0.5" required value={dailyHours} onChange={(event) => setDailyHours(event.target.value)} className="mt-2 block w-full rounded-lg border border-slate-300 px-3 py-2.5 text-sm font-normal" />
            <span className="mt-1 block text-xs font-normal text-slate-500">Used when you build a sprint without entering a daily time.</span>
          </label>

          <fieldset>
            <legend className="text-sm font-semibold text-slate-900">Default explanation style</legend>
            <p className="mt-1 text-xs text-slate-500">Grounded Chat follows this automatically unless you request a different style.</p>
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              {(["standard", "simplified"] as const).map((style) => (
                <label key={style} className={`cursor-pointer rounded-xl border p-4 focus-within:ring-2 focus-within:ring-indigo-600 ${explanationStyle === style ? "border-indigo-500 bg-indigo-50" : "border-slate-200 hover:bg-slate-50"}`}>
                  <input type="radio" className="peer sr-only" name="explanation-style" value={style} checked={explanationStyle === style} onChange={() => setExplanationStyle(style)} />
                  <span className="font-semibold capitalize text-slate-900">{style}</span>
                  <span className="mt-1 block text-xs text-slate-500">{style === "standard" ? "Clear, detailed explanations." : "Shorter sentences and simpler wording."}</span>
                </label>
              ))}
            </div>
          </fieldset>

          <div className="flex flex-wrap items-center gap-3">
            <button type="submit" disabled={saving} className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50">
              {saving ? <LoaderCircle aria-hidden="true" className="h-4 w-4 animate-spin" /> : <Check aria-hidden="true" className="h-4 w-4" />}
              {saving ? "Saving..." : "Save preferences"}
            </button>
            {saved && <span role="status" className="text-sm font-medium text-emerald-700">Preferences saved.</span>}
          </div>
        </form>
      )}
    </div>
  );
}
