const STATUS_STYLES = {
  approved: "bg-emerald-50 text-emerald-700 border-emerald-200",
  confirmed: "bg-emerald-50 text-emerald-700 border-emerald-200",
  read: "bg-emerald-50 text-emerald-700 border-emerald-200",
  delivered: "bg-sky-50 text-sky-700 border-sky-200",
  sent: "bg-blue-50 text-blue-700 border-blue-200",
  pending_approval: "bg-amber-50 text-amber-700 border-amber-200",
  awaiting_contact_agreement: "bg-indigo-50 text-indigo-700 border-indigo-200",
  needs_more_information: "bg-orange-50 text-orange-700 border-orange-200",
  collecting: "bg-slate-100 text-slate-700 border-slate-200",
  received: "bg-slate-100 text-slate-700 border-slate-200",
  rejected: "bg-rose-50 text-rose-700 border-rose-200",
  cancelled: "bg-rose-50 text-rose-700 border-rose-200",
  failed: "bg-rose-50 text-rose-700 border-rose-200",
};

export function StatusBadge({ status }) {
  const key = (status || "").toLowerCase();
  const classes = STATUS_STYLES[key] || "bg-slate-100 text-slate-700 border-slate-200";
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${classes}`}
    >
      {status || "unknown"}
    </span>
  );
}
