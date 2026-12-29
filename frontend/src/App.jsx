import React, { useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  ClipboardCheck,
  FileText,
  Gauge,
  LayoutDashboard,
  PauseCircle,
  Play,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  Upload,
} from "lucide-react";
import { api } from "./api/client";
import { StatusBadge } from "./components/StatusBadge";

const NAV_ITEMS = [
  { id: "dashboard", label: "Overview", icon: LayoutDashboard },
  { id: "instruments", label: "Instruments", icon: Gauge },
  { id: "certificates", label: "Certificates", icon: Upload },
  { id: "investigations", label: "Investigations", icon: Activity },
  { id: "workspace", label: "Workspace", icon: ClipboardCheck },
  { id: "report", label: "Report & Review", icon: FileText },
];

const SAMPLE_CERT = JSON.stringify(
  {
    calibration_date: "2026-12-03",
    result_status: "fail",
    value_type: "error",
    reported_value: 4.0,
    unit: "g",
    uncertainty_value: 1.5,
    uncertainty_unit: "g",
    uncertainty_type: "expanded",
    coverage_factor: 2.0,
    applicable_conditions: "18-24 C, 0-6000 g range",
  },
  null,
  2
);

export default function App() {
  const [page, setPage] = useState("dashboard");
  const [instruments, setInstruments] = useState([]);
  const [certificates, setCertificates] = useState([]);
  const [investigations, setInvestigations] = useState([]);
  const [selectedInvId, setSelectedInvId] = useState("");
  const [invDetail, setInvDetail] = useState(null);
  const [invBatches, setInvBatches] = useState(null);
  const [invReport, setInvReport] = useState(null);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  // Certificate upload & confirm state
  const [certForm, setCertForm] = useState({
    instrument_id: "BAL-001",
    filename: "cert_bal001_20261203.json",
    raw_text: SAMPLE_CERT,
  });
  const [selectedCert, setSelectedCert] = useState(null);
  const [confirmForm, setConfirmForm] = useState({
    instrument_id: "BAL-001",
    calibration_date: "2026-12-03",
    result_status: "fail",
    value_type: "error",
    reported_value: 4.0,
    unit: "g",
    uncertainty_value: 1.5,
    uncertainty_unit: "g",
    uncertainty_type: "expanded",
    coverage_factor: 2.0,
    applicable_conditions: "18-24 C, 0-6000 g range",
  });

  // Investigation create state
  const [invCreate, setInvCreate] = useState({
    instrument_id: "BAL-001",
    certificate_id: "",
    period_start: "2026-12-01T00:00:00Z",
    period_end: "2026-12-03T23:59:59Z",
  });

  // Review state
  const [reviewerNotes, setReviewerNotes] = useState("");

  async function refreshAll() {
    setLoading(true);
    setError("");
    try {
      const [insts, certs, invs] = await Promise.all([
        api.listInstruments(),
        api.listCertificates(),
        api.listInvestigations(),
      ]);
      setInstruments(insts);
      setCertificates(certs);
      setInvestigations(invs);
      if (!selectedInvId && invs.length > 0) {
        setSelectedInvId(invs[0].id);
      }
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }

  async function loadInvestigationDetail(id) {
    if (!id) return;
    setError("");
    try {
      const [detail, batches] = await Promise.all([
        api.getInvestigation(id),
        api.getInvestigationBatches(id),
      ]);
      setInvDetail(detail);
      setInvBatches(batches);
      try {
        const rep = await api.getInvestigationReport(id);
        setInvReport(rep);
      } catch {
        setInvReport(null);
      }
    } catch (e) {
      setError(e.message);
    }
  }

  useEffect(() => {
    refreshAll();
  }, []);

  useEffect(() => {
    if (selectedInvId) {
      loadInvestigationDetail(selectedInvId);
    }
  }, [selectedInvId]);

  async function handleUploadCert(e) {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      const created = await api.uploadCertificate(certForm);
      setNotice(`Certificate ${created.id} uploaded. Review extracted fields and confirm below.`);
      setSelectedCert(created);
      const f = created.extracted_json?.fields || {};
      setConfirmForm({
        instrument_id: created.instrument_id,
        calibration_date: f.calibration_date || "2026-12-03",
        result_status: f.result_status || "fail",
        value_type: f.value_type || "error",
        reported_value: f.reported_value ?? "",
        unit: f.unit || "",
        uncertainty_value: f.uncertainty_value ?? "",
        uncertainty_unit: f.uncertainty_unit || "",
        uncertainty_type: f.uncertainty_type || "expanded",
        coverage_factor: f.coverage_factor ?? "",
        applicable_conditions: f.applicable_conditions || "",
      });
      await refreshAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleConfirmCert(e) {
    e.preventDefault();
    if (!selectedCert) return;
    setError("");
    setNotice("");
    try {
      const confirmed = await api.confirmCertificate(selectedCert.id, {
        ...confirmForm,
        reported_value: Number(confirmForm.reported_value),
        uncertainty_value: Number(confirmForm.uncertainty_value),
        coverage_factor: Number(confirmForm.coverage_factor),
      });
      setSelectedCert(confirmed);
      setNotice(`Certificate ${confirmed.id} confirmed by human.`);
      setInvCreate((prev) => ({ ...prev, certificate_id: confirmed.id }));
      await refreshAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleCreateInvestigation(e) {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      const created = await api.createInvestigation(invCreate);
      setNotice(`Investigation ${created.id} created.`);
      setSelectedInvId(created.id);
      await refreshAll();
      setPage("workspace");
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleInvAction(action, id, stopAfter = null) {
    setError("");
    setNotice("");
    try {
      if (action === "run") await api.runInvestigation(id, stopAfter);
      if (action === "interrupt") await api.interruptInvestigation(id);
      if (action === "resume") await api.resumeInvestigation(id);
      setNotice(`Action '${action}' completed for ${id}.`);
      await refreshAll();
      await loadInvestigationDetail(id);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleSubmitReview(e) {
    e.preventDefault();
    if (!selectedInvId) return;
    setError("");
    setNotice("");
    try {
      await api.reviewInvestigationReport(selectedInvId, {
        reviewer_notes: reviewerNotes,
        approve_draft: true,
      });
      setNotice(`Human review recorded for ${selectedInvId}.`);
      await refreshAll();
      await loadInvestigationDetail(selectedInvId);
    } catch (err) {
      setError(err.message);
    }
  }

  const awaitingReviewCount = investigations.filter((i) => i.status === "awaiting_review").length;
  const activeOrInterruptedCount = investigations.filter((i) =>
    ["running", "interrupted", "created"].includes(i.status)
  ).length;
  const totalQualityAlerts = investigations.reduce((acc, i) => acc + (i.quality_alerts_count || 0), 0);

  return (
    <div className="min-h-screen flex bg-slate-50 text-slate-900">
      {/* Dark Navy Sidebar */}
      <aside className="w-64 bg-slate-900 text-slate-200 flex flex-col shrink-0 border-r border-slate-800">
        <div className="px-5 py-4 border-b border-slate-800">
          <div className="text-sm font-semibold tracking-wide text-teal-400 uppercase">CalibraTrace</div>
          <div className="text-xs text-slate-400 mt-0.5">Calibration Impact Investigation</div>
        </div>
        <nav className="flex-1 p-3 space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = page === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setPage(item.id)}
                className={`w-full flex items-center gap-2.5 px-3 py-2 rounded text-sm font-medium transition-colors ${
                  active
                    ? "bg-slate-800 text-teal-300 border border-slate-700"
                    : "text-slate-300 hover:bg-slate-800/60 hover:text-white"
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                {item.label}
              </button>
            );
          })}
        </nav>
        <div className="p-4 border-t border-slate-800 text-xs text-slate-400">
          Synthetic Demonstration Dataset (BAL-001). Not for regulatory release.
        </div>
      </aside>

      {/* Main Workspace */}
      <main className="flex-1 flex flex-col min-w-0">
        <header className="bg-white border-b border-slate-200 px-6 py-3 flex items-center justify-between">
          <h1 className="text-base font-semibold text-slate-800">
            {NAV_ITEMS.find((n) => n.id === page)?.label}
          </h1>
          <button
            onClick={refreshAll}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-white border border-slate-300 rounded hover:bg-slate-50 text-slate-700"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </header>

        <div className="p-6 space-y-5 max-w-6xl w-full">
          {error && (
            <div className="p-3 rounded border border-red-200 bg-red-50 text-red-800 text-sm flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}
          {notice && (
            <div className="p-3 rounded border border-teal-200 bg-teal-50 text-teal-900 text-sm flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 shrink-0" />
              <span>{notice}</span>
            </div>
          )}

          {/* A. OVERVIEW DASHBOARD */}
          {page === "dashboard" && (
            <div className="space-y-5">
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                <div className="bg-white p-4 rounded border border-slate-200">
                  <div className="text-xs text-slate-500 uppercase font-medium">Total Instruments</div>
                  <div className="text-2xl font-semibold mt-1">{instruments.length}</div>
                </div>
                <div className="bg-white p-4 rounded border border-slate-200">
                  <div className="text-xs text-slate-500 uppercase font-medium">Total Investigations</div>
                  <div className="text-2xl font-semibold mt-1">{investigations.length}</div>
                </div>
                <div className="bg-white p-4 rounded border border-slate-200">
                  <div className="text-xs text-slate-500 uppercase font-medium">Awaiting Review</div>
                  <div className="text-2xl font-semibold mt-1 text-blue-700">{awaitingReviewCount}</div>
                </div>
                <div className="bg-white p-4 rounded border border-slate-200">
                  <div className="text-xs text-slate-500 uppercase font-medium">
                    Active / Interrupted &bull; Alerts
                  </div>
                  <div className="text-2xl font-semibold mt-1">
                    {activeOrInterruptedCount} <span className="text-sm text-amber-700">/ {totalQualityAlerts} alerts</span>
                  </div>
                </div>
              </div>

              <div className="bg-white rounded border border-slate-200">
                <div className="px-4 py-3 border-b border-slate-200 font-medium text-sm">
                  Recent Investigations
                </div>
                {investigations.length === 0 ? (
                  <div className="p-6 text-sm text-slate-500">
                    No investigations yet. Upload and confirm a certificate to start.
                  </div>
                ) : (
                  <table className="w-full text-sm text-left">
                    <thead className="bg-slate-50 text-xs text-slate-500 uppercase border-b border-slate-200">
                      <tr>
                        <th className="px-4 py-2">ID</th>
                        <th className="px-4 py-2">Instrument</th>
                        <th className="px-4 py-2">Status</th>
                        <th className="px-4 py-2">Current Step</th>
                        <th className="px-4 py-2">Gaps / Alerts</th>
                        <th className="px-4 py-2">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200">
                      {investigations.map((inv) => (
                        <tr key={inv.id} className="hover:bg-slate-50">
                          <td className="px-4 py-2 font-mono text-xs">{inv.id}</td>
                          <td className="px-4 py-2">{inv.instrument_id}</td>
                          <td className="px-4 py-2"><StatusBadge value={inv.status} /></td>
                          <td className="px-4 py-2 font-mono text-xs">{inv.current_step}</td>
                          <td className="px-4 py-2 text-xs">
                            {inv.missing_evidence_count} gaps / {inv.quality_alerts_count} alerts
                          </td>
                          <td className="px-4 py-2">
                            <button
                              onClick={() => {
                                setSelectedInvId(inv.id);
                                setPage("workspace");
                              }}
                              className="text-xs text-teal-700 hover:underline font-medium"
                            >
                              Open Workspace
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            </div>
          )}

          {/* B. INSTRUMENTS */}
          {page === "instruments" && (
            <div className="bg-white rounded border border-slate-200">
              <div className="px-4 py-3 border-b border-slate-200 font-medium text-sm">
                Registered Instruments (Synthetic Demonstration Records)
              </div>
              <table className="w-full text-sm text-left">
                <thead className="bg-slate-50 text-xs text-slate-500 uppercase border-b border-slate-200">
                  <tr>
                    <th className="px-4 py-2">ID</th>
                    <th className="px-4 py-2">Name / Model</th>
                    <th className="px-4 py-2">Serial Number</th>
                    <th className="px-4 py-2">Location</th>
                    <th className="px-4 py-2">Last Passed Calibration</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {instruments.map((inst) => (
                    <tr key={inst.id}>
                      <td className="px-4 py-2 font-mono text-xs">{inst.id}</td>
                      <td className="px-4 py-2">
                        <div className="font-medium">{inst.name}</div>
                        <div className="text-xs text-slate-500">{inst.model}</div>
                      </td>
                      <td className="px-4 py-2 font-mono text-xs">{inst.serial_number}</td>
                      <td className="px-4 py-2">{inst.location}</td>
                      <td className="px-4 py-2 font-mono text-xs">{inst.last_passed_calibration_date}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {/* C. CERTIFICATE MANAGEMENT */}
          {page === "certificates" && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
              <form onSubmit={handleUploadCert} className="bg-white p-4 rounded border border-slate-200 space-y-3">
                <div className="font-medium text-sm">1. Upload Controlled Certificate (JSON or key:value)</div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs text-slate-600 mb-1">Instrument ID</label>
                    <input
                      className="w-full border border-slate-300 rounded px-2.5 py-1.5 text-sm"
                      value={certForm.instrument_id}
                      onChange={(e) => setCertForm({ ...certForm, instrument_id: e.target.value })}
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-slate-600 mb-1">Filename</label>
                    <input
                      className="w-full border border-slate-300 rounded px-2.5 py-1.5 text-sm"
                      value={certForm.filename}
                      onChange={(e) => setCertForm({ ...certForm, filename: e.target.value })}
                    />
                  </div>
                </div>
                <div>
                  <label className="block text-xs text-slate-600 mb-1">Certificate Content</label>
                  <textarea
                    rows={10}
                    className="w-full border border-slate-300 rounded p-2.5 text-xs font-mono"
                    value={certForm.raw_text}
                    onChange={(e) => setCertForm({ ...certForm, raw_text: e.target.value })}
                  />
                </div>
                <button
                  type="submit"
                  className="px-4 py-2 bg-slate-900 text-white text-xs font-medium rounded hover:bg-slate-800"
                >
                  Upload & Extract Fields
                </button>
              </form>

              <div className="bg-white p-4 rounded border border-slate-200 space-y-3">
                <div className="font-medium text-sm">2. Human Confirmation Gate</div>
                {!selectedCert ? (
                  <div className="text-sm text-slate-500">
                    Upload a certificate or select one from the list below to review and confirm.
                  </div>
                ) : (
                  <form onSubmit={handleConfirmCert} className="space-y-3">
                    <div className="text-xs bg-slate-50 p-2 rounded border border-slate-200">
                      <span className="font-mono font-semibold">{selectedCert.id}</span> &mdash;{" "}
                      {selectedCert.confirmed_by_human ? (
                        <span className="text-teal-700 font-medium">Confirmed by Human</span>
                      ) : (
                        <span className="text-amber-700 font-medium">Pending Human Confirmation</span>
                      )}
                    </div>
                    <div className="grid grid-cols-2 gap-2.5 text-xs">
                      <div>
                        <label className="block text-slate-600 mb-1">Value Type</label>
                        <select
                          className="w-full border border-slate-300 rounded px-2 py-1.5"
                          value={confirmForm.value_type}
                          onChange={(e) => setConfirmForm({ ...confirmForm, value_type: e.target.value })}
                        >
                          <option value="error">error (E = Measured - Ref)</option>
                          <option value="correction">correction (C = Ref - Measured)</option>
                        </select>
                      </div>
                      <div>
                        <label className="block text-slate-600 mb-1">Reported Value</label>
                        <input
                          type="number"
                          step="any"
                          className="w-full border border-slate-300 rounded px-2 py-1.5"
                          value={confirmForm.reported_value}
                          onChange={(e) => setConfirmForm({ ...confirmForm, reported_value: e.target.value })}
                        />
                      </div>
                      <div>
                        <label className="block text-slate-600 mb-1">Unit (g or kg)</label>
                        <input
                          className="w-full border border-slate-300 rounded px-2 py-1.5"
                          value={confirmForm.unit}
                          onChange={(e) => setConfirmForm({ ...confirmForm, unit: e.target.value })}
                        />
                      </div>
                      <div>
                        <label className="block text-slate-600 mb-1">Uncertainty Type</label>
                        <select
                          className="w-full border border-slate-300 rounded px-2 py-1.5"
                          value={confirmForm.uncertainty_type}
                          onChange={(e) => setConfirmForm({ ...confirmForm, uncertainty_type: e.target.value })}
                        >
                          <option value="expanded">expanded</option>
                          <option value="standard">standard</option>
                        </select>
                      </div>
                      <div>
                        <label className="block text-slate-600 mb-1">Uncertainty Value</label>
                        <input
                          type="number"
                          step="any"
                          className="w-full border border-slate-300 rounded px-2 py-1.5"
                          value={confirmForm.uncertainty_value}
                          onChange={(e) => setConfirmForm({ ...confirmForm, uncertainty_value: e.target.value })}
                        />
                      </div>
                      <div>
                        <label className="block text-slate-600 mb-1">Coverage Factor (k)</label>
                        <input
                          type="number"
                          step="any"
                          className="w-full border border-slate-300 rounded px-2 py-1.5"
                          value={confirmForm.coverage_factor}
                          onChange={(e) => setConfirmForm({ ...confirmForm, coverage_factor: e.target.value })}
                        />
                      </div>
                    </div>
                    <div>
                      <label className="block text-xs text-slate-600 mb-1">Applicable Conditions</label>
                      <input
                        className="w-full border border-slate-300 rounded px-2 py-1.5 text-xs"
                        value={confirmForm.applicable_conditions}
                        onChange={(e) => setConfirmForm({ ...confirmForm, applicable_conditions: e.target.value })}
                      />
                    </div>
                    <button
                      type="submit"
                      className="px-4 py-2 bg-teal-700 text-white text-xs font-medium rounded hover:bg-teal-800"
                    >
                      Confirm Certificate Values
                    </button>
                  </form>
                )}
              </div>

              <div className="lg:col-span-2 bg-white rounded border border-slate-200">
                <div className="px-4 py-3 border-b border-slate-200 font-medium text-sm">Uploaded Certificates</div>
                <table className="w-full text-sm text-left">
                  <thead className="bg-slate-50 text-xs text-slate-500 uppercase border-b border-slate-200">
                    <tr>
                      <th className="px-4 py-2">ID</th>
                      <th className="px-4 py-2">Instrument</th>
                      <th className="px-4 py-2">Filename</th>
                      <th className="px-4 py-2">Confirmed</th>
                      <th className="px-4 py-2">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200">
                    {certificates.map((c) => (
                      <tr key={c.id}>
                        <td className="px-4 py-2 font-mono text-xs">{c.id}</td>
                        <td className="px-4 py-2">{c.instrument_id}</td>
                        <td className="px-4 py-2 text-xs">{c.filename}</td>
                        <td className="px-4 py-2 text-xs">
                          {c.confirmed_by_human ? (
                            <span className="text-teal-700 font-medium">Yes</span>
                          ) : (
                            <span className="text-amber-700 font-medium">No</span>
                          )}
                        </td>
                        <td className="px-4 py-2">
                          <button
                            onClick={() => setSelectedCert(c)}
                            className="text-xs text-teal-700 hover:underline font-medium"
                          >
                            Inspect / Confirm
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* D. INVESTIGATION MANAGEMENT */}
          {page === "investigations" && (
            <div className="space-y-5">
              <form onSubmit={handleCreateInvestigation} className="bg-white p-4 rounded border border-slate-200 space-y-3">
                <div className="font-medium text-sm">Create New Investigation (Requires Confirmed Certificate)</div>
                <div className="grid grid-cols-1 md:grid-cols-4 gap-3 text-xs">
                  <div>
                    <label className="block text-slate-600 mb-1">Instrument</label>
                    <input
                      className="w-full border border-slate-300 rounded px-2.5 py-1.5"
                      value={invCreate.instrument_id}
                      onChange={(e) => setInvCreate({ ...invCreate, instrument_id: e.target.value })}
                    />
                  </div>
                  <div>
                    <label className="block text-slate-600 mb-1">Confirmed Certificate</label>
                    <select
                      className="w-full border border-slate-300 rounded px-2.5 py-1.5"
                      value={invCreate.certificate_id}
                      onChange={(e) => setInvCreate({ ...invCreate, certificate_id: e.target.value })}
                    >
                      <option value="">-- Select Certificate --</option>
                      {certificates.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.id} ({c.confirmed_by_human ? "Confirmed" : "Unconfirmed"})
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-slate-600 mb-1">Period Start (UTC)</label>
                    <input
                      className="w-full border border-slate-300 rounded px-2.5 py-1.5 font-mono"
                      value={invCreate.period_start}
                      onChange={(e) => setInvCreate({ ...invCreate, period_start: e.target.value })}
                    />
                  </div>
                  <div>
                    <label className="block text-slate-600 mb-1">Period End (UTC)</label>
                    <input
                      className="w-full border border-slate-300 rounded px-2.5 py-1.5 font-mono"
                      value={invCreate.period_end}
                      onChange={(e) => setInvCreate({ ...invCreate, period_end: e.target.value })}
                    />
                  </div>
                </div>
                <button
                  type="submit"
                  className="px-4 py-2 bg-slate-900 text-white text-xs font-medium rounded hover:bg-slate-800"
                >
                  Create Investigation
                </button>
              </form>

              <div className="bg-white rounded border border-slate-200">
                <div className="px-4 py-3 border-b border-slate-200 font-medium text-sm">All Investigations</div>
                <table className="w-full text-sm text-left">
                  <thead className="bg-slate-50 text-xs text-slate-500 uppercase border-b border-slate-200">
                    <tr>
                      <th className="px-4 py-2">ID</th>
                      <th className="px-4 py-2">Status</th>
                      <th className="px-4 py-2">Step</th>
                      <th className="px-4 py-2">Controls</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200">
                    {investigations.map((inv) => (
                      <tr key={inv.id}>
                        <td className="px-4 py-2 font-mono text-xs">{inv.id}</td>
                        <td className="px-4 py-2"><StatusBadge value={inv.status} /></td>
                        <td className="px-4 py-2 font-mono text-xs">{inv.current_step}</td>
                        <td className="px-4 py-2 flex flex-wrap gap-2">
                          <button
                            onClick={() => handleInvAction("run", inv.id)}
                            className="inline-flex items-center gap-1 px-2.5 py-1 text-xs bg-teal-700 text-white rounded hover:bg-teal-800"
                          >
                            <Play className="w-3 h-3" /> Run
                          </button>
                          <button
                            onClick={() => handleInvAction("run", inv.id, 2)}
                            className="inline-flex items-center gap-1 px-2.5 py-1 text-xs bg-amber-600 text-white rounded hover:bg-amber-700"
                          >
                            <PauseCircle className="w-3 h-3" /> Run & Interrupt (2)
                          </button>
                          <button
                            onClick={() => handleInvAction("resume", inv.id)}
                            className="inline-flex items-center gap-1 px-2.5 py-1 text-xs bg-blue-700 text-white rounded hover:bg-blue-800"
                          >
                            <RotateCcw className="w-3 h-3" /> Resume
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* E. INVESTIGATION WORKSPACE */}
          {page === "workspace" && (
            <div className="space-y-5">
              {!invDetail ? (
                <div className="bg-white p-6 rounded border border-slate-200 text-sm text-slate-500">
                  Select or create an investigation to view its workspace.
                </div>
              ) : (
                <>
                  <div className="bg-white p-4 rounded border border-slate-200 flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <div className="text-xs text-slate-500">Investigation</div>
                      <div className="font-mono font-semibold text-base">{invDetail.id}</div>
                    </div>
                    <div className="flex items-center gap-3">
                      <StatusBadge value={invDetail.status} />
                      <span className="font-mono text-xs bg-slate-100 px-2 py-1 rounded">
                        {invDetail.current_step}
                      </span>
                    </div>
                  </div>

                  {/* Quality Alerts & Missing Evidence */}
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <div className="bg-white p-4 rounded border border-slate-200">
                      <div className="font-medium text-sm flex items-center gap-1.5 text-red-800 mb-2">
                        <ShieldAlert className="w-4 h-4" /> Quality Alerts ({invDetail.quality_alerts.length})
                      </div>
                      {invDetail.quality_alerts.length === 0 ? (
                        <div className="text-xs text-slate-500">None recorded.</div>
                      ) : (
                        <ul className="space-y-1.5 text-xs">
                          {invDetail.quality_alerts.map((a, idx) => (
                            <li key={idx} className="p-2 bg-red-50 border border-red-200 rounded text-red-900">
                              <span className="font-semibold">{a.type}</span> ({a.date}): {a.detail}
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                    <div className="bg-white p-4 rounded border border-slate-200">
                      <div className="font-medium text-sm flex items-center gap-1.5 text-amber-800 mb-2">
                        <AlertTriangle className="w-4 h-4" /> Missing Evidence ({invDetail.missing_evidence.length})
                      </div>
                      {invDetail.missing_evidence.length === 0 ? (
                        <div className="text-xs text-slate-500">None recorded.</div>
                      ) : (
                        <ul className="space-y-1.5 text-xs">
                          {invDetail.missing_evidence.map((g, idx) => (
                            <li key={idx} className="p-2 bg-amber-50 border border-amber-200 rounded text-amber-900">
                              <span className="font-semibold">{g.type}</span>: {g.detail}
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  </div>

                  {/* Measurement-Level Verdicts */}
                  <div className="bg-white rounded border border-slate-200">
                    <div className="px-4 py-3 border-b border-slate-200 font-medium text-sm">
                      Measurement-Level Screening Verdicts ({invDetail.assessment_results.length})
                    </div>
                    <table className="w-full text-sm text-left">
                      <thead className="bg-slate-50 text-xs text-slate-500 uppercase border-b border-slate-200">
                        <tr>
                          <th className="px-4 py-2">Measurement</th>
                          <th className="px-4 py-2">Verdict</th>
                          <th className="px-4 py-2">Corrected (g)</th>
                          <th className="px-4 py-2">Interval (g)</th>
                          <th className="px-4 py-2">Reasoning</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-200">
                        {invDetail.assessment_results.map((r) => (
                          <tr key={r.measurement_id}>
                            <td className="px-4 py-2 font-mono text-xs">{r.measurement_id}</td>
                            <td className="px-4 py-2"><StatusBadge value={r.verdict} /></td>
                            <td className="px-4 py-2 font-mono text-xs">{r.corrected_weight_g ?? "N/A"}</td>
                            <td className="px-4 py-2 font-mono text-xs">
                              {r.interval_low_g != null ? `[${r.interval_low_g}, ${r.interval_high_g}]` : "N/A"}
                            </td>
                            <td className="px-4 py-2 text-xs text-slate-700">{r.reasoning}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>

                  {/* Batch Traceability */}
                  {invBatches && (
                    <div className="bg-white rounded border border-slate-200 p-4 space-y-2">
                      <div className="font-medium text-sm">
                        Affected Production Batches ({invBatches.affected_batches.length})
                      </div>
                      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                        {invBatches.affected_batches.map((b) => (
                          <div key={b.batch_id} className="p-3 border border-slate-200 rounded bg-slate-50 text-xs">
                            <div className="font-mono font-semibold">{b.batch_id}</div>
                            <div className="text-slate-600">{b.product_name}</div>
                            <div className="mt-1">Flagged: {b.flagged_measurements.length} / {b.total_measurements}</div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Actual Tool Execution Timeline */}
                  <div className="bg-white rounded border border-slate-200 p-4">
                    <div className="font-medium text-sm mb-2">
                      Persisted Tool Execution Timeline ({invDetail.events.length} events)
                    </div>
                    <div className="space-y-1.5 max-h-64 overflow-y-auto text-xs font-mono">
                      {invDetail.events.map((ev) => (
                        <div key={ev.id} className="p-2 bg-slate-50 border border-slate-200 rounded flex justify-between gap-2">
                          <span>
                            <span className="font-semibold">[{ev.step_name}]</span> {ev.event_type} &mdash;{" "}
                            {JSON.stringify(ev.details)}
                          </span>
                          <span className="text-slate-400 shrink-0">{ev.created_at}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                </>
              )}
            </div>
          )}

          {/* F. REPORT & HUMAN REVIEW */}
          {page === "report" && (
            <div className="space-y-5">
              {!invReport ? (
                <div className="bg-white p-6 rounded border border-slate-200 text-sm text-slate-500">
                  No draft report available yet. Run an investigation to completion first.
                </div>
              ) : (
                <>
                  <div className="bg-amber-50 border border-amber-300 text-amber-900 p-3 rounded text-xs font-medium">
                    AI-ASSISTED DRAFT — NOT A REGULATORY CERTIFICATION OR PRODUCT SAFETY APPROVAL. Human quality-officer review is mandatory.
                  </div>
                  <div className="bg-white p-5 rounded border border-slate-200">
                    <pre className="whitespace-pre-wrap text-xs font-mono text-slate-800">
                      {invReport.content_markdown}
                    </pre>
                  </div>
                  <form onSubmit={handleSubmitReview} className="bg-white p-4 rounded border border-slate-200 space-y-3">
                    <div className="font-medium text-sm">
                      Human Quality-Officer Review (Status: {invReport.human_reviewed ? "Reviewed" : "Pending"})
                    </div>
                    <textarea
                      rows={3}
                      placeholder="Enter quality officer review notes..."
                      className="w-full border border-slate-300 rounded p-2.5 text-sm"
                      value={reviewerNotes}
                      onChange={(e) => setReviewerNotes(e.target.value)}
                    />
                    <button
                      type="submit"
                      className="px-4 py-2 bg-teal-700 text-white text-xs font-medium rounded hover:bg-teal-800"
                    >
                      Record Human Review
                    </button>
                  </form>
                </>
              )}
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
