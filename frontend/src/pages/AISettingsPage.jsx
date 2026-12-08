import { useEffect, useState } from "react";
import { adminApi } from "../services/api";

export function AISettingsPage() {
  const [settings, setSettings] = useState(null);
  const [providers, setProviders] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [feedback, setFeedback] = useState("");

  useEffect(() => {
    adminApi
      .getAISettings()
      .then((res) => {
        setSettings(res);
        setProviders(res.providers || []);
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  function updateProvider(index, patch) {
    setProviders((prev) => prev.map((p, i) => (i === index ? { ...p, ...patch } : p)));
  }

  async function handleSave(event) {
    event.preventDefault();
    setError("");
    setFeedback("");
    try {
      const updated = await adminApi.updateAISettings(
        providers.map((p) => ({
          provider_name: p.provider_name,
          model_name: p.model_name,
          enabled: p.enabled,
          priority: Number(p.priority),
          settings_json: p.settings_json || null,
        }))
      );
      setSettings(updated);
      setProviders(updated.providers || []);
      setFeedback("AI provider configuration updated (API keys remain safely in .env).");
    } catch (err) {
      setError(err.message);
    }
  }

  if (loading) return <p className="text-sm text-slate-500">Loading AI model settings...</p>;

  return (
    <div className="space-y-4">
      {feedback ? <div className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">{feedback}</div> : null}
      {error ? <div className="rounded-lg bg-rose-50 p-3 text-sm text-rose-700">{error}</div> : null}

      {settings ? (
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900">Active Environment Routing</h3>
          <div className="mt-3 grid grid-cols-1 gap-3 text-sm sm:grid-cols-4">
            <div><span className="text-slate-500">Primary:</span> {settings.primary_provider}</div>
            <div><span className="text-slate-500">Fallback:</span> {settings.fallback_provider}</div>
            <div>
              <span className="text-slate-500">Groq Key (.env):</span>{" "}
              {settings.groq_configured ? "Present" : "Not Set"}
            </div>
            <div><span className="text-slate-500">Timeout:</span> {settings.request_timeout_seconds}s</div>
          </div>
        </div>
      ) : null}

      <form onSubmit={handleSave} className="space-y-3">
        {providers.map((provider, idx) => (
          <div key={provider.provider_name} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h4 className="text-sm font-semibold uppercase tracking-wide text-slate-900">
                {provider.provider_name}
              </h4>
              <label className="flex items-center gap-2 text-sm text-slate-700">
                <input
                  type="checkbox"
                  checked={provider.enabled}
                  onChange={(e) => updateProvider(idx, { enabled: e.target.checked })}
                  className="h-4 w-4 rounded border-slate-300 text-blue-600"
                />
                Enabled
              </label>
            </div>
            <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-medium text-slate-500">Model Name</label>
                <input
                  type="text"
                  required
                  value={provider.model_name}
                  onChange={(e) => updateProvider(idx, { model_name: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-500">Priority (1 = highest)</label>
                <input
                  type="number"
                  min={1}
                  max={100}
                  required
                  value={provider.priority}
                  onChange={(e) => updateProvider(idx, { priority: Number(e.target.value) })}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
                />
              </div>
            </div>
          </div>
        ))}
        <button
          type="submit"
          className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-500"
        >
          Save Provider Settings
        </button>
      </form>
    </div>
  );
}
