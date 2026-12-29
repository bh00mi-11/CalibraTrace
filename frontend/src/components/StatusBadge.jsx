import React from "react";

const STYLES = {
  within_available_margin: "bg-teal-50 text-teal-800 border-teal-200",
  could_flip: "bg-amber-50 text-amber-800 border-amber-300",
  not_enough_data: "bg-slate-100 text-slate-700 border-slate-300",
  awaiting_review: "bg-blue-50 text-blue-800 border-blue-200",
  completed: "bg-teal-50 text-teal-800 border-teal-200",
  interrupted: "bg-amber-50 text-amber-800 border-amber-300",
  failed: "bg-red-50 text-red-800 border-red-300",
  running: "bg-indigo-50 text-indigo-800 border-indigo-200",
  created: "bg-slate-100 text-slate-700 border-slate-300",
};

export function StatusBadge({ value }) {
  const cls = STYLES[value] || "bg-slate-100 text-slate-700 border-slate-300";
  return (
    <span className={`inline-flex items-center px-2 py-0.5 text-xs font-medium rounded border ${cls}`}>
      {value}
    </span>
  );
}
