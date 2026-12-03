import { useEffect, useState, type FormEvent } from "react";
import { Save } from "lucide-react";
import { api } from "../api/client";
import type { SettingsPayload } from "../types/api";

export function SettingsPage() {
  const [settings, setSettings] = useState<SettingsPayload | null>(null);
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getSettings()
      .then(setSettings)
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load settings"));
  }, []);

  const handleSave = async (e: FormEvent) => {
    e.preventDefault();
    if (!settings) return;
    setSaving(true);
    setSavedMsg(null);
    setError(null);
    try {
      const updated = await api.updateSettings({
        default_repo_url: settings.default_repo_url,
        default_branch: settings.default_branch,
        pinned_commit_sha: settings.pinned_commit_sha,
        harbor_verifier_mode: settings.harbor_verifier_mode,
        test_timeout_sec: settings.test_timeout_sec,
      });
      setSettings(updated);
      setSavedMsg("Settings persisted to SQLite.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Save failed");
    } finally {
      setSaving(false);
    }
  };

  if (!settings) {
    return <div className="text-sm text-slate-400">Loading settings...</div>;
  }

  return (
    <div className="space-y-8 max-w-3xl">
      <div className="border-b border-slate-800 pb-5">
        <h2 className="text-xl font-bold text-white">Platform Settings</h2>
        <p className="text-sm text-slate-400 mt-1">
          Configure default repository target, Harbor v0.25.0 verifier mode, and execution timeouts. Server-side secrets are managed outside the UI.
        </p>
      </div>

      {error && (
        <div className="p-4 rounded-md border border-rose-900/60 bg-rose-950/30 text-sm text-rose-300">
          {error}
        </div>
      )}
      {savedMsg && (
        <div className="p-4 rounded-md border border-emerald-900/60 bg-emerald-950/20 text-sm text-emerald-300">
          {savedMsg}
        </div>
      )}

      <form
        onSubmit={handleSave}
        className="p-6 rounded-lg border border-slate-800 bg-[#111827] space-y-5"
      >
        <label className="space-y-1.5 text-xs block">
          <span className="text-slate-400 block">Default Target Repository URL</span>
          <input
            type="text"
            value={settings.default_repo_url}
            onChange={(e) =>
              setSettings({ ...settings, default_repo_url: e.target.value })
            }
            className="w-full px-3 py-2 rounded-md border border-slate-700 bg-[#0A0E17] font-mono text-xs text-slate-100"
          />
        </label>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <label className="space-y-1.5 text-xs block">
            <span className="text-slate-400 block">Default Branch</span>
            <input
              type="text"
              value={settings.default_branch}
              onChange={(e) =>
                setSettings({ ...settings, default_branch: e.target.value })
              }
              className="w-full px-3 py-2 rounded-md border border-slate-700 bg-[#0A0E17] font-mono text-xs text-slate-100"
            />
          </label>
          <label className="space-y-1.5 text-xs block">
            <span className="text-slate-400 block">Pinned Baseline Commit SHA (optional)</span>
            <input
              type="text"
              value={settings.pinned_commit_sha}
              onChange={(e) =>
                setSettings({ ...settings, pinned_commit_sha: e.target.value })
              }
              placeholder="Auto-resolve HEAD if blank"
              className="w-full px-3 py-2 rounded-md border border-slate-700 bg-[#0A0E17] font-mono text-xs text-slate-100"
            />
          </label>
          <label className="space-y-1.5 text-xs block">
            <span className="text-slate-400 block">Harbor Verifier Mode</span>
            <select
              value={settings.harbor_verifier_mode}
              onChange={(e) =>
                setSettings({
                  ...settings,
                  harbor_verifier_mode: e.target.value as "separate" | "shared",
                })
              }
              className="w-full px-3 py-2 rounded-md border border-slate-700 bg-[#0A0E17] text-xs text-slate-100"
            >
              <option value="separate">separate (Harbor v0.25.0 recommended)</option>
              <option value="shared">shared</option>
            </select>
          </label>
          <label className="space-y-1.5 text-xs block">
            <span className="text-slate-400 block">Vitest Timeout (seconds)</span>
            <input
              type="number"
              min={30}
              max={1800}
              value={settings.test_timeout_sec}
              onChange={(e) =>
                setSettings({
                  ...settings,
                  test_timeout_sec: Number(e.target.value) || 180,
                })
              }
              className="w-full px-3 py-2 rounded-md border border-slate-700 bg-[#0A0E17] font-mono text-xs text-slate-100"
            />
          </label>
        </div>

        <div className="pt-3 border-t border-slate-800 flex items-center justify-between">
          <div className="text-xs text-slate-400 font-mono">
            Harbor v{settings.harbor_version} · Model {settings.gemini_model} · Gemini key{" "}
            {settings.capabilities.gemini_configured ? "present on server" : "not configured"}
          </div>
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-md text-xs font-semibold bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white"
          >
            <Save className="w-3.5 h-3.5" />
            <span>{saving ? "Saving..." : "Save Settings"}</span>
          </button>
        </div>
      </form>
    </div>
  );
}
