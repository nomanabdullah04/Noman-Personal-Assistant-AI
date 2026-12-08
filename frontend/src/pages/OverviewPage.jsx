import { useEffect, useState } from "react";
import { adminApi } from "../services/api";
import { StatCard } from "../components/StatCard";

export function OverviewPage({ onNavigate }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    adminApi
      .getOverview()
      .then((res) => {
        if (active) setData(res);
      })
      .catch((err) => {
        if (active) setError(err.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  if (loading) return <p className="text-sm text-slate-500">Loading dashboard overview...</p>;
  if (error) return <div className="rounded-lg bg-rose-50 p-4 text-sm text-rose-700">{error}</div>;
  if (!data) return null;

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <StatCard label="Total Contacts" value={data.total_contacts} hint="Unique WhatsApp contacts" />
        <StatCard label="Total Messages" value={data.total_messages} hint="Incoming & outgoing messages" />
        <StatCard
          label="Pending Approvals"
          value={data.pending_approvals_count}
          accent="text-amber-600"
          hint="Awaiting Vaiya's review"
        />
        <StatCard
          label="Awaiting Student Agreement"
          value={data.awaiting_agreement_count}
          accent="text-indigo-600"
          hint="Alternate times proposed"
        />
        <StatCard
          label="Confirmed Schedules"
          value={data.approved_schedules_count}
          accent="text-emerald-600"
          hint="Owner-approved tuition slots"
        />
        <StatCard
          label="Collecting Inquiries"
          value={data.active_collecting_count}
          hint="Incomplete tuition intakes"
        />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900">Runtime Configuration Status</h3>
          <dl className="mt-4 space-y-2.5 text-sm">
            <div className="flex justify-between">
              <dt className="text-slate-500">Primary AI Provider</dt>
              <dd className="font-medium text-slate-900">{data.ai_primary_provider}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-500">Fallback AI Provider</dt>
              <dd className="font-medium text-slate-900">{data.ai_fallback_provider}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-500">WhatsApp Cloud API</dt>
              <dd
                className={`font-medium ${
                  data.whatsapp_configured ? "text-emerald-600" : "text-amber-600"
                }`}
              >
                {data.whatsapp_configured ? "Configured in .env" : "Pending .env tokens"}
              </dd>
            </div>
          </dl>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900">Quick Actions</h3>
          <div className="mt-4 flex flex-wrap gap-2.5">
            <button
              type="button"
              onClick={() => onNavigate("approvals")}
              className="rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-blue-500"
            >
              Review Pending Approvals ({data.pending_approvals_count})
            </button>
            <button
              type="button"
              onClick={() => onNavigate("conversations")}
              className="rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Inspect Conversations
            </button>
            <button
              type="button"
              onClick={() => onNavigate("memory")}
              className="rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Manage Contact Memory
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
