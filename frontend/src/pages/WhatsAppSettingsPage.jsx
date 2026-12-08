import { useEffect, useState } from "react";
import { adminApi } from "../services/api";

export function WhatsAppSettingsPage() {
  const [wa, setWa] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    adminApi
      .getWhatsAppSettings()
      .then((res) => setWa(res))
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <p className="text-sm text-slate-500">Loading WhatsApp Cloud API status...</p>;
  if (error) return <div className="rounded-lg bg-rose-50 p-3 text-sm text-rose-700">{error}</div>;
  if (!wa) return null;

  const checks = [
    { label: "WHATSAPP_ACCESS_TOKEN", ok: wa.has_access_token },
    { label: "WHATSAPP_PHONE_NUMBER_ID", ok: wa.has_phone_number_id },
    { label: "WHATSAPP_VERIFY_TOKEN", ok: wa.has_verify_token },
    { label: "WHATSAPP_APP_SECRET", ok: wa.has_app_secret },
  ];

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h3 className="text-sm font-semibold text-slate-900">Official Cloud API Readiness</h3>
        <p className="mt-1 text-xs text-slate-500">
          Tokens live strictly in backend <code className="rounded bg-slate-100 px-1">.env</code> and are never exposed to the browser.
        </p>

        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
          {checks.map((item) => (
            <div
              key={item.label}
              className="flex items-center justify-between rounded-lg border border-slate-200 px-3.5 py-2.5 text-sm"
            >
              <span className="font-mono text-xs text-slate-700">{item.label}</span>
              <span
                className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                  item.ok ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"
                }`}
              >
                {item.ok ? "Configured" : "Missing"}
              </span>
            </div>
          ))}
        </div>

        <dl className="mt-5 grid grid-cols-2 gap-3 border-t border-slate-100 pt-4 text-sm sm:grid-cols-4">
          <div>
            <dt className="text-xs text-slate-500">Graph API Version</dt>
            <dd className="font-medium">{wa.api_version}</dd>
          </div>
          <div>
            <dt className="text-xs text-slate-500">Signature Check</dt>
            <dd className="font-medium">{wa.verify_signature ? "Enforced" : "Disabled"}</dd>
          </div>
          <div>
            <dt className="text-xs text-slate-500">Send Timeout</dt>
            <dd className="font-medium">{wa.send_timeout_seconds}s</dd>
          </div>
          <div>
            <dt className="text-xs text-slate-500">Max Retries</dt>
            <dd className="font-medium">{wa.send_max_retries}</dd>
          </div>
        </dl>
      </div>
    </div>
  );
}
