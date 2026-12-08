import { useCallback, useEffect, useState } from "react";
import { adminApi } from "../services/api";
import { StatusBadge } from "../components/StatusBadge";

export function SchedulesPage() {
  const [schedules, setSchedules] = useState([]);
  const [reasons, setReasons] = useState({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [feedback, setFeedback] = useState("");

  const loadSchedules = useCallback(() => {
    setLoading(true);
    adminApi
      .getSchedules()
      .then((rows) => setSchedules(rows))
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    loadSchedules();
  }, [loadSchedules]);

  async function handleCancel(scheduleId) {
    setError("");
    setFeedback("");
    try {
      await adminApi.cancelSchedule(scheduleId, reasons[scheduleId] || "");
      setFeedback(`Schedule #${scheduleId} cancelled.`);
      loadSchedules();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="space-y-4">
      {feedback ? <div className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">{feedback}</div> : null}
      {error ? <div className="rounded-lg bg-rose-50 p-3 text-sm text-rose-700">{error}</div> : null}
      {loading ? <p className="text-sm text-slate-500">Loading approved schedules...</p> : null}
      {!loading && schedules.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-500">
          No approved schedules yet. Schedules appear here only after owner approval.
        </div>
      ) : null}

      <div className="space-y-3">
        {schedules.map((s) => (
          <div key={s.id} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="text-sm font-semibold text-slate-900">
                  Schedule #{s.id} (Request #{s.tuition_request_id})
                </p>
                <p className="mt-1 text-sm text-slate-700">{s.schedule_details}</p>
                <p className="mt-1 text-xs text-slate-500">
                  Approved at: {new Date(s.approved_at).toLocaleString()}
                </p>
              </div>
              <StatusBadge status={s.status} />
            </div>
            {s.status === "confirmed" ? (
              <div className="mt-3 flex flex-wrap gap-2 border-t border-slate-100 pt-3">
                <input
                  type="text"
                  placeholder="Cancellation reason (optional)"
                  value={reasons[s.id] || ""}
                  onChange={(e) => setReasons((prev) => ({ ...prev, [s.id]: e.target.value }))}
                  className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs focus:border-blue-500 focus:outline-none"
                />
                <button
                  type="button"
                  onClick={() => handleCancel(s.id)}
                  className="rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-500"
                >
                  Cancel Schedule
                </button>
              </div>
            ) : null}
          </div>
        ))}
      </div>
    </div>
  );
}
