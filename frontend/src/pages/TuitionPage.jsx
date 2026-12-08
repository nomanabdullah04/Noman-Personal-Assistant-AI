import { useCallback, useEffect, useState } from "react";
import { adminApi } from "../services/api";
import { StatusBadge } from "../components/StatusBadge";

export function TuitionPage({ mode = "all" }) {
  const [statusFilter, setStatusFilter] = useState(mode === "pending" ? "pending_approval" : "");
  const [requests, setRequests] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [feedback, setFeedback] = useState("");
  const [forms, setForms] = useState({});

  useEffect(() => {
    setStatusFilter(mode === "pending" ? "pending_approval" : "");
  }, [mode]);

  const loadRequests = useCallback(() => {
    setLoading(true);
    setError("");
    adminApi
      .getTuitionRequests(statusFilter)
      .then((rows) => setRequests(rows))
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [statusFilter]);

  useEffect(() => {
    loadRequests();
  }, [loadRequests]);

  function getForm(id) {
    return forms[id] || { comments: "", proposed_days: "", proposed_time: "" };
  }

  function updateForm(id, patch) {
    setForms((prev) => ({
      ...prev,
      [id]: { ...getForm(id), ...patch },
    }));
  }

  async function handleDecision(requestId, decision) {
    setError("");
    setFeedback("");
    const form = getForm(requestId);
    try {
      const res = await adminApi.submitTuitionDecision(requestId, {
        decision,
        comments: form.comments || null,
        proposed_days: decision === "propose_alternate_time" ? form.proposed_days || null : null,
        proposed_time: decision === "propose_alternate_time" ? form.proposed_time || null : null,
      });
      setFeedback(`Request #${requestId} updated (${res.tuition_request.status}). ${res.contact_message}`);
      loadRequests();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="space-y-4">
      {mode !== "pending" ? (
        <div className="flex flex-wrap items-center gap-2">
          {["", "collecting", "pending_approval", "awaiting_contact_agreement", "needs_more_information", "approved", "rejected"].map(
            (st) => (
              <button
                key={st || "all"}
                type="button"
                onClick={() => setStatusFilter(st)}
                className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                  statusFilter === st
                    ? "border-blue-600 bg-blue-600 text-white"
                    : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                }`}
              >
                {st || "All"}
              </button>
            )
          )}
        </div>
      ) : null}

      {feedback ? (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">
          {feedback}
        </div>
      ) : null}
      {error ? <div className="rounded-lg bg-rose-50 p-3 text-sm text-rose-700">{error}</div> : null}
      {loading ? <p className="text-sm text-slate-500">Loading tuition requests...</p> : null}
      {!loading && requests.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-500">
          No tuition requests match this filter.
        </div>
      ) : null}

      <div className="space-y-4">
        {requests.map((req) => {
          const form = getForm(req.id);
          const canApproveOrPropose = req.status === "pending_approval";
          const canDecide = ["collecting", "pending_approval", "needs_more_information", "awaiting_contact_agreement"].includes(
            req.status
          );

          return (
            <div key={req.id} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-base font-semibold text-slate-900">
                    Request #{req.id} — {req.student_name || "Unnamed Student"}
                  </h3>
                  <p className="text-xs text-slate-500">
                    Contact ID: {req.contact_id} · Updated {new Date(req.updated_at).toLocaleString()}
                  </p>
                </div>
                <StatusBadge status={req.status} />
              </div>

              <div className="mt-4 grid grid-cols-1 gap-2 text-sm sm:grid-cols-2 lg:grid-cols-4">
                <div><span className="text-slate-500">Class:</span> {req.class_level || "—"}</div>
                <div><span className="text-slate-500">Institution:</span> {req.institution || "—"}</div>
                <div><span className="text-slate-500">Subjects:</span> {req.subjects || "—"}</div>
                <div><span className="text-slate-500">Mode:</span> {req.teaching_mode || "—"}</div>
                <div><span className="text-slate-500">Days:</span> {req.preferred_days || "—"}</div>
                <div><span className="text-slate-500">Time:</span> {req.preferred_time || "—"}</div>
                <div><span className="text-slate-500">Location:</span> {req.location || "—"}</div>
                <div>
                  <span className="text-slate-500">Proposed Alt:</span>{" "}
                  {req.proposed_days || req.proposed_time
                    ? `${req.proposed_days || ""} ${req.proposed_time || ""}`
                    : "—"}
                </div>
              </div>

              {req.notes ? (
                <p className="mt-2 rounded-lg bg-slate-50 p-2.5 text-xs text-slate-700">
                  <span className="font-medium">Notes:</span> {req.notes}
                </p>
              ) : null}

              {req.missing_fields?.length > 0 ? (
                <p className="mt-2 text-xs text-amber-700">
                  Missing details: {req.missing_fields.join(", ")}
                </p>
              ) : null}

              {canDecide ? (
                <div className="mt-4 space-y-3 border-t border-slate-100 pt-4">
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                    <input
                      type="text"
                      placeholder="Owner comments (optional)"
                      value={form.comments}
                      onChange={(e) => updateForm(req.id, { comments: e.target.value })}
                      className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs focus:border-blue-500 focus:outline-none"
                    />
                    <input
                      type="text"
                      placeholder="Alt days (e.g., Sun, Tue)"
                      value={form.proposed_days}
                      onChange={(e) => updateForm(req.id, { proposed_days: e.target.value })}
                      className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs focus:border-blue-500 focus:outline-none"
                    />
                    <input
                      type="text"
                      placeholder="Alt time (e.g., 6:30 PM)"
                      value={form.proposed_time}
                      onChange={(e) => updateForm(req.id, { proposed_time: e.target.value })}
                      className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs focus:border-blue-500 focus:outline-none"
                    />
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      disabled={!canApproveOrPropose}
                      onClick={() => handleDecision(req.id, "approve")}
                      className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-500 disabled:opacity-40"
                    >
                      Approve
                    </button>
                    <button
                      type="button"
                      disabled={!canApproveOrPropose}
                      onClick={() => handleDecision(req.id, "propose_alternate_time")}
                      className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-500 disabled:opacity-40"
                    >
                      Propose Alternate Time
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDecision(req.id, "request_more_information")}
                      className="rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-amber-500"
                    >
                      Request More Info
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDecision(req.id, "reject")}
                      className="rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-500"
                    >
                      Reject
                    </button>
                  </div>
                </div>
              ) : null}
            </div>
          );
        })}
      </div>
    </div>
  );
}
