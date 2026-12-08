import { useEffect, useState } from "react";
import { adminApi } from "../services/api";

export function SecurityAuditPage({ ownerId, onLogout }) {
  const [logs, setLogs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    adminApi
      .getAuditLogs(100)
      .then((rows) => setLogs(rows))
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">Active Owner Session</h3>
          <p className="mt-1 text-xs text-slate-500">
            Signed in as <span className="font-semibold text-slate-800">{ownerId}</span> · Fail-closed HS256 Bearer auth
          </p>
        </div>
        <button
          type="button"
          onClick={onLogout}
          className="rounded-lg border border-slate-300 px-3.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          Sign Out Session
        </button>
      </div>

      {error ? <div className="rounded-lg bg-rose-50 p-3 text-sm text-rose-700">{error}</div> : null}

      <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
        <table className="min-w-full divide-y divide-slate-200 text-sm">
          <thead className="bg-slate-50 text-left text-xs font-semibold uppercase text-slate-500">
            <tr>
              <th className="px-4 py-3">Timestamp</th>
              <th className="px-4 py-3">Actor</th>
              <th className="px-4 py-3">Action</th>
              <th className="px-4 py-3">Target</th>
              <th className="px-4 py-3">Details</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {loading ? (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center text-slate-500">
                  Loading audit logs...
                </td>
              </tr>
            ) : logs.length === 0 ? (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center text-slate-500">
                  No audit events recorded yet.
                </td>
              </tr>
            ) : (
              logs.map((entry) => (
                <tr key={entry.id} className="hover:bg-slate-50">
                  <td className="px-4 py-3 text-xs text-slate-500">
                    {new Date(entry.timestamp).toLocaleString()}
                  </td>
                  <td className="px-4 py-3 font-medium text-slate-800">{entry.owner_id}</td>
                  <td className="px-4 py-3 font-mono text-xs text-blue-700">{entry.action}</td>
                  <td className="px-4 py-3 text-xs text-slate-600">
                    {entry.target_type} #{entry.target_id}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-500">
                    {entry.metadata_json ? JSON.stringify(entry.metadata_json) : "—"}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
