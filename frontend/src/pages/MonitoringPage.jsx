import { useEffect, useState } from "react";
import { adminApi } from "../services/api";
import { StatCard } from "../components/StatCard";

export function MonitoringPage() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    adminApi
      .getMonitoring()
      .then((res) => setData(res))
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <p className="text-sm text-slate-500">Loading usage monitoring...</p>;
  if (error) return <div className="rounded-lg bg-rose-50 p-3 text-sm text-rose-700">{error}</div>;
  if (!data) return null;

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <StatCard label="Total Tuition Requests" value={data.total_tuition_requests} />
        <StatCard
          label="Failed Message Deliveries"
          value={data.failed_deliveries_count}
          accent={data.failed_deliveries_count > 0 ? "text-rose-600" : "text-emerald-600"}
        />
        <StatCard label="Audit Events Recorded" value={data.recent_audit_events_count} />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900">Messages by Delivery Status</h3>
          <div className="mt-3 space-y-2 text-sm">
            {Object.keys(data.messages_by_status).length === 0 ? (
              <p className="text-slate-500">No messages recorded yet.</p>
            ) : (
              Object.entries(data.messages_by_status).map(([status, count]) => (
                <div key={status} className="flex justify-between border-b border-slate-100 pb-1.5">
                  <span className="capitalize text-slate-600">{status}</span>
                  <span className="font-semibold text-slate-900">{count}</span>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900">Tuition Requests by State</h3>
          <div className="mt-3 space-y-2 text-sm">
            {Object.keys(data.requests_by_status).length === 0 ? (
              <p className="text-slate-500">No tuition requests recorded yet.</p>
            ) : (
              Object.entries(data.requests_by_status).map(([status, count]) => (
                <div key={status} className="flex justify-between border-b border-slate-100 pb-1.5">
                  <span className="text-slate-600">{status}</span>
                  <span className="font-semibold text-slate-900">{count}</span>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
