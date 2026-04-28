const { useState, useEffect, useRef, useCallback } = React;

// ── Helpers ───────────────────────────────────────────────────────────────────

const csv = (v) => v.split(",").map((x) => x.trim()).filter(Boolean);
const fmt = (n) => (typeof n === "number" ? n.toFixed(2) : String(n ?? "—"));
const fmtDate = (iso) => new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });

function phaseBadge(phase) {
  const p = (phase || "").toUpperCase().replace(/\s/g, "");
  if (p.includes("PHASE3") || p.includes("III")) return <span className="badge badge-teal">Phase III</span>;
  if (p.includes("PHASE2") || p.includes("II"))  return <span className="badge badge-blue">Phase II</span>;
  if (p.includes("PHASE1") || p.includes("I"))   return <span className="badge badge-purple">Phase I</span>;
  if (p.includes("PHASE4") || p.includes("IV"))  return <span className="badge badge-amber">Phase IV</span>;
  return phase ? <span className="badge badge-gray">{phase}</span> : null;
}
function statusBadge(s) {
  if (!s) return null;
  const u = s.toUpperCase();
  if (u === "RECRUITING") return <span className="badge badge-green">● Recruiting</span>;
  if (u === "NOT_YET_RECRUITING") return <span className="badge badge-amber">Not Yet Recruiting</span>;
  if (u.includes("ACTIVE")) return <span className="badge badge-blue">Active</span>;
  return <span className="badge badge-gray">{s}</span>;
}

// ── Pipeline progress (real SSE events) ──────────────────────────────────────

const STAGE_LABELS = {
  search:      "Searching ClinicalTrials.gov",
  eligibility: "Assessing eligibility criteria",
  ranking:     "Ranking and scoring trials",
  evidence:    "Retrieving PubMed evidence & abstracts",
  report:      "Generating report",
};
const STAGE_ORDER = ["search", "eligibility", "ranking", "evidence", "report"];

function PipelineProgress({ events, loading }) {
  if (!loading && events.length === 0) return null;

  const doneStages = new Set(events.filter((e) => e.status === "done").map((e) => e.stage));
  const runningStage = events.find((e) => e.status === "running")?.stage;

  return (
    <div className="card">
      <div className="card-title"><div className="section-icon icon-blue">⚙</div>Running pipeline…</div>
      <div className="card-subtitle">Querying live APIs — takes 15–30 s</div>
      <div className="pipeline-steps">
        {STAGE_ORDER.map((stage, i) => {
          const done    = doneStages.has(stage);
          const active  = runningStage === stage;
          const doneEvt = events.find((e) => e.stage === stage && e.status === "done");
          return (
            <div key={stage} className={`pipeline-step ${done ? "done" : active ? "active" : ""}`}>
              <div className="step-dot">
                {done ? "✓" : active ? <div className="spinner" /> : i + 1}
              </div>
              {STAGE_LABELS[stage]}
              {doneEvt && (doneEvt.count !== undefined || doneEvt.matched !== undefined) && (
                <span className="step-meta">
                  {doneEvt.mode === "llm" ? "· LLM ✨" : doneEvt.mode === "heuristic" ? "· heuristic" : ""}
                  {doneEvt.count !== undefined ? ` · ${doneEvt.count} found` : ""}
                  {doneEvt.matched !== undefined ? ` · ${doneEvt.matched} eligible` : ""}
                </span>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

// ── Score bar ─────────────────────────────────────────────────────────────────

function ScoreBar({ label, value, fillClass }) {
  return (
    <div>
      <div className="score-label"><span>{label}</span><span>{fmt(value)}</span></div>
      <div className="score-track">
        <div className={`score-fill ${fillClass}`} style={{ width: `${Math.min(100, (value || 0) * 100)}%` }} />
      </div>
    </div>
  );
}

// ── Feature chart ─────────────────────────────────────────────────────────────

function FeatureChart({ features, shap }) {
  const data = (shap && Object.keys(shap).length > 0) ? shap : features;
  if (!data) return null;
  const max = Math.max(...Object.values(data).map(Math.abs), 0.01);
  return (
    <div className="features-section">
      <div className="features-title">Feature Contributions</div>
      {Object.entries(data).map(([k, v]) => (
        <div key={k} className="feature-row">
          <div className="feature-name">{k.replace(/_/g, " ")}</div>
          <div className="feature-track"><div className="feature-fill" style={{ width: `${Math.min(100, (Math.abs(v) / max) * 100)}%` }} /></div>
          <div className="feature-value">{Number(v).toFixed(2)}</div>
        </div>
      ))}
    </div>
  );
}

// ── Trial card ────────────────────────────────────────────────────────────────

function TrialCard({ item, index, sessionId, feedback, onFeedback, compareSet, onCompare }) {
  const [open, setOpen] = useState(false);
  const { trial, score, confidence, scoring_mode, features, shap_like_explanation, semantic_score } = item;
  const nct = trial.nct_id;
  const isSelected = compareSet.has(nct);
  const fb = feedback[nct];

  const sendFeedback = async (signal) => {
    if (!sessionId) return;
    onFeedback(nct, signal);
    await fetch("/feedback", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId, nct_id: nct, signal }),
    }).catch(() => {});
  };

  return (
    <div className={`trial-card ${isSelected ? "selected" : ""}`}>
      <div className="trial-header">
        <div className="trial-rank">{index + 1}</div>
        <div className="trial-meta">
          <div className="trial-nct">{nct}</div>
          <div className="trial-title">{trial.title}</div>
          <div className="trial-badges">
            {phaseBadge(trial.phase)}{statusBadge(trial.status)}
            <span className="badge badge-gray">{scoring_mode === "xgboost" ? "XGBoost" : "Heuristic"}</span>
            {trial.locations?.[0] && <span className="badge badge-gray">📍 {trial.locations[0]}</span>}
          </div>
        </div>
      </div>

      <div className="scores-row">
        <ScoreBar label="Match Score"    value={score}          fillClass="fill-blue" />
        <ScoreBar label="Confidence"     value={confidence}     fillClass="fill-teal" />
        <ScoreBar label="Semantic Match" value={semantic_score} fillClass="fill-purple" />
      </div>

      <div className="trial-actions">
        <a href={trial.url} target="_blank" rel="noreferrer" className="btn-primary" style={{ fontSize: "0.78rem", padding: "7px 13px" }}>
          ClinicalTrials.gov ↗
        </a>
        <button className="accordion-toggle" onClick={() => setOpen((o) => !o)}>
          {open ? "▲ Hide details" : "▼ Feature breakdown"}
        </button>
        <div style={{ marginLeft: "auto", display: "flex", gap: "6px", alignItems: "center" }}>
          <label className="compare-check">
            <input type="checkbox" checked={isSelected} onChange={() => onCompare(nct)} />
            Compare
          </label>
          <button className={`feedback-btn ${fb === "up" ? "up" : ""}`} onClick={() => sendFeedback("up")} title="Relevant">👍</button>
          <button className={`feedback-btn ${fb === "down" ? "down" : ""}`} onClick={() => sendFeedback("down")} title="Not relevant">👎</button>
        </div>
      </div>

      {open && (
        <>
          <FeatureChart features={features} shap={shap_like_explanation} />
          {item.clinical_reasoning && (
            <div className="reasoning-box">
              <div className="reasoning-label">🧠 LLM Eligibility Reasoning</div>
              {item.clinical_reasoning}
            </div>
          )}
        </>
      )}
    </div>
  );
}

// ── Comparison panel ──────────────────────────────────────────────────────────

function ComparisonPanel({ trials, compareSet }) {
  const selected = trials.filter((t) => compareSet.has(t.trial.nct_id));
  if (selected.length < 2) return null;
  const cols = selected.length;
  return (
    <div className="compare-panel">
      <div className="card-title" style={{ marginBottom: "14px" }}>
        <div className="section-icon icon-purple">⚖️</div>
        Side-by-Side Comparison
      </div>
      <div className="compare-grid" style={{ gridTemplateColumns: `140px repeat(${cols}, 1fr)` }}>
        {/* Header row */}
        <div />
        {selected.map((t) => (
          <div key={t.trial.nct_id} className="compare-col-header">
            {t.trial.nct_id}<br />
            <span style={{ fontSize: "0.72rem", fontWeight: 400, color: "var(--text-muted)" }}>{t.trial.title.slice(0, 60)}…</span>
          </div>
        ))}
        {/* Rows */}
        {[
          ["Score",        (t) => fmt(t.score)],
          ["Confidence",   (t) => fmt(t.confidence)],
          ["Semantic",     (t) => fmt(t.semantic_score)],
          ["Phase",        (t) => t.trial.phase || "—"],
          ["Status",       (t) => t.trial.status || "—"],
          ["Mode",         (t) => t.scoring_mode],
          ["Location",     (t) => t.trial.locations?.[0] || "—"],
        ].map(([label, fn]) => (
          <React.Fragment key={label}>
            <div className="compare-label" style={{ display: "flex", alignItems: "center", borderBottom: "1px solid var(--border)", padding: "7px 0" }}>{label}</div>
            {selected.map((t) => (
              <div key={t.trial.nct_id} style={{ display: "flex", alignItems: "center", borderBottom: "1px solid var(--border)", padding: "7px 0", fontSize: "0.82rem" }}>
                {fn(t)}
              </div>
            ))}
          </React.Fragment>
        ))}
      </div>
    </div>
  );
}

// ── Trial map (Leaflet) ───────────────────────────────────────────────────────

function TrialMap({ trials }) {
  const mapRef = useRef(null);
  const mapObj = useRef(null);

  useEffect(() => {
    if (!mapRef.current || !window.L) return;
    if (mapObj.current) { mapObj.current.remove(); mapObj.current = null; }

    const map = L.map(mapRef.current).setView([38, -97], 4);
    mapObj.current = map;
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "© OpenStreetMap contributors",
    }).addTo(map);

    const colors = ["#0d47a1", "#1565c0", "#0d9488", "#6d28d9", "#b45309"];
    trials.forEach((item, idx) => {
      (item.trial.geo_points || []).forEach((pt) => {
        if (pt.lat == null || pt.lon == null) return;
        L.circleMarker([pt.lat, pt.lon], {
          radius: 9, fillColor: colors[idx % colors.length],
          color: "#fff", weight: 2, opacity: 1, fillOpacity: 0.85,
        })
          .bindPopup(`<b>#${idx + 1}: ${item.trial.nct_id}</b><br/>${pt.label || ""}<br/>Score: ${fmt(item.score)}`)
          .addTo(map);
      });
    });

    const allPts = trials.flatMap((t) => (t.trial.geo_points || []).map((p) => [p.lat, p.lon])).filter(([a, b]) => a != null && b != null);
    if (allPts.length > 0) map.fitBounds(allPts, { padding: [40, 40], maxZoom: 8 });

    return () => { mapObj.current?.remove(); mapObj.current = null; };
  }, [trials]);

  const hasPoints = trials.some((t) => (t.trial.geo_points || []).length > 0);
  if (!hasPoints) return <div className="empty-state"><div className="empty-state-icon">🗺</div><div className="empty-state-text">No location data available for these trials.</div></div>;

  return <div className="map-container"><div ref={mapRef} style={{ height: "420px" }} /></div>;
}

// ── Evidence list ─────────────────────────────────────────────────────────────

function EvidenceList({ evidence }) {
  if (!evidence?.length) return <div className="empty-state"><div className="empty-state-icon">📭</div><div className="empty-state-text">No evidence returned.</div></div>;
  return evidence.map((ev, i) => {
    const dotCls = ev.evidence_quality === "high" ? "dot-high" : ev.evidence_quality === "medium" ? "dot-medium" : "dot-low";
    return (
      <div key={ev.pubmed_id + i} className="evidence-card">
        <div className={`evidence-quality-dot ${dotCls}`} />
        <div>
          <div className="evidence-title">{ev.title}</div>
          {ev.abstract_snippet && ev.abstract_snippet !== "Summary retrieved from PubMed metadata." && (
            <div className="evidence-snippet">{ev.abstract_snippet}</div>
          )}
          <div className="evidence-meta">
            {ev.nct_id} · Quality: <strong>{ev.evidence_quality}</strong> · Relevance: {fmt(ev.relevance_score)} · {ev.query_strategy}
          </div>
          <a href={ev.source_url} target="_blank" rel="noreferrer" className="evidence-link">
            {ev.pubmed_id !== "N/A" ? `PubMed ${ev.pubmed_id} ↗` : "View Registry ↗"}
          </a>
        </div>
      </div>
    );
  });
}

// ── Results section ───────────────────────────────────────────────────────────

function MatchResults({ report, sessionId }) {
  const [resultTab, setResultTab] = useState("trials");
  const [compareSet, setCompareSet] = useState(new Set());
  const [feedback, setFeedback] = useState({});
  const trials = report.top_trials || [];
  const evidence = report.evidence || [];
  const highEvidence = evidence.filter((e) => e.evidence_quality === "high").length;
  const avgScore = trials.length ? (trials.reduce((s, t) => s + t.score, 0) / trials.length).toFixed(2) : "—";

  const toggleCompare = (nct) => {
    setCompareSet((prev) => {
      const next = new Set(prev);
      if (next.has(nct)) next.delete(nct);
      else if (next.size < 3) next.add(nct);
      return next;
    });
  };

  const onFeedback = (nct, signal) => setFeedback((p) => ({ ...p, [nct]: signal }));

  const downloadPdf = () => {
    if (sessionId) window.open(`/pdf/${sessionId}`, "_blank");
  };

  return (
    <>
      {/* Summary */}
      <div className="card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: "10px" }}>
          <div className="card-title"><div className="section-icon icon-teal">📋</div>Match Summary</div>
          {sessionId && (
            <button className="btn-secondary" onClick={downloadPdf}>⬇ Download PDF</button>
          )}
        </div>
        <div className="summary-stats-grid" style={{ marginTop: "12px" }}>
          <div className="summary-stat"><div className="summary-stat-value">{trials.length}</div><div className="summary-stat-label">Trials Matched</div></div>
          <div className="summary-stat"><div className="summary-stat-value">{avgScore}</div><div className="summary-stat-label">Avg Score</div></div>
          <div className="summary-stat"><div className="summary-stat-value">{highEvidence}</div><div className="summary-stat-label">High-Quality Citations</div></div>
          <div className="summary-stat"><div className="summary-stat-value">{evidence.length}</div><div className="summary-stat-label">Total Evidence</div></div>
        </div>
        <div className="summary-text">{report.summary}</div>
      </div>

      {/* Results tabs */}
      <div className="card">
        <div className="card-title" style={{ marginBottom: "16px" }}>
          <div className="section-icon icon-blue">🏥</div>
          Results
          {compareSet.size >= 2 && <span className="tab-count">{compareSet.size} selected</span>}
        </div>
        <div className="result-tabs">
          {[["trials", `Trials (${trials.length})`], ["map", "Map"], ["evidence", `Evidence (${evidence.length})`]].map(([key, label]) => (
            <button key={key} className={`result-tab-btn ${resultTab === key ? "active" : ""}`} onClick={() => setResultTab(key)}>{label}</button>
          ))}
        </div>

        {resultTab === "trials" && (
          <>
            {trials.length === 0 ? (
              <div className="empty-state"><div className="empty-state-icon">🔍</div><div className="empty-state-text">No trials found for this profile.</div></div>
            ) : (
              trials.map((item, i) => {
                const elig = (report.eligibility_summary || []).find((e) => e.nct_id === item.trial.nct_id);
                return (
                  <TrialCard
                    key={item.trial.nct_id + i}
                    item={{ ...item, clinical_reasoning: elig?.clinical_reasoning }}
                    index={i}
                    sessionId={sessionId}
                    feedback={feedback}
                    onFeedback={onFeedback}
                    compareSet={compareSet}
                    onCompare={toggleCompare}
                  />
                );
              })
            )}
            <ComparisonPanel trials={trials} compareSet={compareSet} />
          </>
        )}

        {resultTab === "map" && <TrialMap trials={trials} />}
        {resultTab === "evidence" && <EvidenceList evidence={evidence} />}
      </div>

      <div className="disclaimer">
        For informational purposes only. Not a substitute for clinical judgment. Verify eligibility at{" "}
        <a href="https://clinicaltrials.gov" target="_blank" rel="noreferrer">clinicaltrials.gov</a>.
      </div>
    </>
  );
}

// ── Patient form ──────────────────────────────────────────────────────────────

const DEFAULT_FORM = {
  patient_id: "demo-001", age: "57", diagnosis: "non-small cell lung cancer",
  prior_treatments: "platinum chemotherapy", mutation_profile: "EGFR",
  ecog_status: "1", location: "Texas",
  clinical_notes: "ECOG 1 patient with metastatic NSCLC and EGFR mutation.",
};
const ECOG_LABELS = [
  "0 — Fully active", "1 — Restricted strenuous activity",
  "2 — Ambulatory, self-care only", "3 — Limited self-care", "4 — Completely disabled",
];

function PatientForm({ onComplete, loading, setLoading, onEvents }) {
  const [form, setForm] = useState(DEFAULT_FORM);
  const [error, setError] = useState("");
  const set = (k, v) => setForm((p) => ({ ...p, [k]: v }));

  const submit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    onComplete(null, null);
    onEvents([]);

    const payload = {
      patient_id: form.patient_id, age: Number(form.age),
      diagnosis: form.diagnosis,
      prior_treatments: csv(form.prior_treatments),
      mutation_profile: csv(form.mutation_profile),
      ecog_status: Number(form.ecog_status),
      location: form.location, clinical_notes: form.clinical_notes,
    };

    try {
      const res = await fetch("/jobs", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || `HTTP ${res.status}`);
      const { job_id } = await res.json();

      const es = new EventSource(`/jobs/${job_id}/stream`);
      es.onmessage = (ev) => {
        const data = JSON.parse(ev.data);
        if (data.stage === "complete") {
          onComplete(data.report, data.session_id || null);
          setLoading(false);
          es.close();
        } else if (data.stage === "error") {
          setError(data.error || "Pipeline error");
          setLoading(false);
          es.close();
        } else {
          onEvents((prev) => [...prev, data]);
        }
      };
      es.onerror = () => {
        setError("Connection error — please retry.");
        setLoading(false);
        es.close();
      };
    } catch (err) {
      setError(err.message || "Unexpected error");
      setLoading(false);
    }
  };

  return (
    <div className="card">
      <div className="card-title"><div className="section-icon icon-blue">👤</div>Patient Profile</div>
      <div className="card-subtitle">Enter patient details to search and rank relevant clinical trials</div>
      <form onSubmit={submit}>
        <div className="form-grid">
          <div className="form-group"><label className="form-label">Patient ID</label><input value={form.patient_id} onChange={(e) => set("patient_id", e.target.value)} /></div>
          <div className="form-group"><label className="form-label">Age</label><input type="number" min="0" max="120" value={form.age} onChange={(e) => set("age", e.target.value)} /></div>
          <div className="form-group">
            <label className="form-label">ECOG Performance Status</label>
            <select value={form.ecog_status} onChange={(e) => set("ecog_status", e.target.value)}>
              {ECOG_LABELS.map((l, n) => <option key={n} value={n}>{l}</option>)}
            </select>
          </div>
          <div className="form-group"><label className="form-label">Location</label><input placeholder="State or city" value={form.location} onChange={(e) => set("location", e.target.value)} /></div>
          <div className="form-group full"><label className="form-label">Diagnosis</label><input value={form.diagnosis} onChange={(e) => set("diagnosis", e.target.value)} /></div>
          <div className="form-group full">
            <label className="form-label">Mutation Profile <span style={{ fontWeight: 400, color: "var(--text-muted)" }}>(comma-separated)</span></label>
            <input placeholder="e.g. EGFR, ALK, BRAF, KRAS" value={form.mutation_profile} onChange={(e) => set("mutation_profile", e.target.value)} />
            <div className="form-hint">Common: EGFR · ALK · BRAF · KRAS · ROS1 · PIK3CA · TP53 · BRCA1/2 · MET · RET · NTRK1-3 · HER2 · FGFR1-4 · IDH1/2</div>
          </div>
          <div className="form-group full">
            <label className="form-label">Prior Treatments <span style={{ fontWeight: 400, color: "var(--text-muted)" }}>(comma-separated)</span></label>
            <input placeholder="e.g. platinum chemotherapy, osimertinib" value={form.prior_treatments} onChange={(e) => set("prior_treatments", e.target.value)} />
          </div>
          <div className="form-group full"><label className="form-label">Clinical Notes</label><textarea value={form.clinical_notes} onChange={(e) => set("clinical_notes", e.target.value)} /></div>
        </div>
        {error && <div className="error-card">{error}</div>}
        <div style={{ marginTop: "16px" }}>
          <button type="submit" className="btn-primary" disabled={loading}>
            {loading ? <><div className="spinner" /> Running pipeline…</> : "Find Matching Trials →"}
          </button>
        </div>
      </form>
    </div>
  );
}

// ── History tab ───────────────────────────────────────────────────────────────

function HistoryTab({ onRestore }) {
  const [sessions, setSessions] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetch("/sessions").then((r) => r.json()).then(setSessions).catch(() => setSessions([])).finally(() => setLoading(false));
  }, []);

  const del = async (id) => {
    await fetch(`/sessions/${id}`, { method: "DELETE" }).catch(() => {});
    setSessions((prev) => prev.filter((s) => s.id !== id));
  };

  const restore = async (id) => {
    const data = await fetch(`/sessions/${id}`).then((r) => r.json());
    onRestore(data.report, data.id);
  };

  if (loading) return <div className="card"><div className="empty-state"><div className="spinner" style={{ margin: "0 auto" }} /></div></div>;
  if (sessions.length === 0) return (
    <div className="card"><div className="empty-state"><div className="empty-state-icon">🗂</div><div className="empty-state-text">No sessions yet. Run your first match to see history here.</div></div></div>
  );

  return (
    <div className="card">
      <div className="card-title"><div className="section-icon icon-amber">🗂</div>Session History</div>
      <div className="card-subtitle">{sessions.length} past {sessions.length === 1 ? "session" : "sessions"}</div>
      {sessions.map((s) => (
        <div key={s.id} className="session-card">
          <div className="session-info">
            <div className="session-patient">{s.patient_id}</div>
            <div className="session-diagnosis">{s.diagnosis}</div>
            <div className="session-meta">
              {fmtDate(s.created_at)} · {s.trial_count} trials · {Math.round(s.latency_ms / 1000)}s ·{" "}
              <span className={`badge badge-${s.eligibility_mode === "llm" ? "teal" : "gray"}`} style={{ fontSize: "0.65rem", padding: "1px 7px" }}>
                {s.eligibility_mode === "llm" ? "LLM ✨" : "heuristic"}
              </span>
            </div>
          </div>
          <div className="session-actions">
            <button className="btn-secondary" onClick={() => restore(s.id)}>Restore</button>
            <button className="btn-danger" onClick={() => del(s.id)}>Delete</button>
          </div>
        </div>
      ))}
    </div>
  );
}

// ── Eval tab ──────────────────────────────────────────────────────────────────

function EvalTab() {
  const [metrics, setMetrics] = useState(null);
  const [retraining, setRetraining] = useState(false);

  const load = () => fetch("/eval/metrics").then((r) => r.json()).then(setMetrics).catch(() => {});
  useEffect(() => { load(); }, []);

  const retrain = async () => {
    setRetraining(true);
    await fetch("/eval/retrain", { method: "POST" }).catch(() => {});
    setTimeout(() => { setRetraining(false); load(); }, 2000);
  };

  if (!metrics) return <div className="card"><div className="empty-state"><div className="spinner" style={{ margin: "0 auto" }} /></div></div>;

  const fb = metrics.feedback || {};
  const fbTotal = fb.total || 0;
  const posRatio = fbTotal > 0 ? ((fb.positive / fbTotal) * 100).toFixed(0) : "—";

  return (
    <>
      <div className="card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px" }}>
          <div className="card-title"><div className="section-icon icon-green">📊</div>Evaluation Dashboard</div>
          <button className="btn-secondary" onClick={retrain} disabled={retraining}>
            {retraining ? <><div className="spinner" />Retraining…</> : "🔄 Retrain Ranker"}
          </button>
        </div>
        <div className="eval-grid" style={{ marginTop: "16px" }}>
          <div className="eval-metric"><div className="eval-metric-value">{metrics.total_sessions}</div><div className="eval-metric-label">Total Sessions</div></div>
          <div className="eval-metric"><div className="eval-metric-value">{metrics.avg_latency_ms ? (metrics.avg_latency_ms / 1000).toFixed(1) + "s" : "—"}</div><div className="eval-metric-label">Avg Latency</div></div>
          <div className="eval-metric"><div className="eval-metric-value">{metrics.avg_trials_matched ? metrics.avg_trials_matched.toFixed(1) : "—"}</div><div className="eval-metric-label">Avg Trials/Session</div></div>
          <div className="eval-metric"><div className="eval-metric-value">{metrics.llm_eligibility_sessions}</div><div className="eval-metric-label">LLM Sessions</div></div>
          <div className="eval-metric"><div className="eval-metric-value">{posRatio}{posRatio !== "—" ? "%" : ""}</div><div className="eval-metric-label">Positive Feedback</div></div>
          <div className="eval-metric"><div className="eval-metric-value">{fbTotal}</div><div className="eval-metric-label">Feedback Signals</div></div>
        </div>
      </div>

      {metrics.recent_runs?.length > 0 && (
        <div className="card">
          <div className="card-title"><div className="section-icon icon-blue">🕐</div>Recent Runs</div>
          <table className="runs-table">
            <thead><tr><th>Patient</th><th>Diagnosis</th><th>Trials</th><th>Latency</th><th>Mode</th><th>Date</th></tr></thead>
            <tbody>
              {metrics.recent_runs.map((r, i) => (
                <tr key={i}>
                  <td>{r.patient_id}</td>
                  <td>{r.diagnosis}</td>
                  <td>{r.trial_count}</td>
                  <td>{(r.latency_ms / 1000).toFixed(1)}s</td>
                  <td><span className={`badge badge-${r.eligibility_mode === "llm" ? "teal" : "gray"}`}>{r.eligibility_mode}</span></td>
                  <td>{fmtDate(r.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

// ── Medical Scribe tab ─────────────────────────────────────────────────────────

const SAMPLE_TRANSCRIPT = `Doctor: What brings you in today?

Patient: I've been more short of breath walking up the stairs for about three weeks. I have COPD but this feels worse than my usual.

Doctor: Any fever, chest pain, or leg swelling?

Patient: No fever. No chest pain. My ankles are a bit puffy by evening.

Doctor: What inhalers are you using?

Patient: Albuterol rescue a few times a day, and I was on Symbicort but I ran out two weeks ago and haven't refilled.

Doctor: On exam today your oxygen sat is 92% on room air, lungs have diffuse wheezes, no calf tenderness. We'll get a chest X-ray and BMP today, restart inhaled corticosteroid-LABA, give you oral steroids for five days, and have you follow up in one week or sooner if symptoms worsen.

Patient: Okay, thank you.`;

function ScribeTab() {
  const [transcript, setTranscript] = useState(SAMPLE_TRANSCRIPT);
  const [specialty, setSpecialty] = useState("Pulmonology / Primary Care");
  const [visitType, setVisitType] = useState("Office — COPD exacerbation evaluation");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [note, setNote] = useState(null);
  const [svc, setSvc] = useState(null);
  const [dictating, setDictating] = useState(false);
  const [fileBusy, setFileBusy] = useState(false);
  const fileInputRef = useRef(null);
  const recognitionRef = useRef(null);

  useEffect(() => {
    fetch("/scribe/status")
      .then((r) => r.json())
      .then(setSvc)
      .catch(() => setSvc(null));
  }, []);

  useEffect(() => {
    return () => {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.stop();
        } catch (_) {
          /* ignore */
        }
        recognitionRef.current = null;
      }
    };
  }, []);

  const extractDetailMessage = (data) => {
    const d = data?.detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d)) return d.map((x) => x.msg || JSON.stringify(x)).join("; ");
    return null;
  };

  const onTranscriptFile = async (e) => {
    const f = e.target.files?.[0];
    const input = e.target;
    if (!f) return;
    input.value = "";
    setError("");
    const name = (f.name || "").toLowerCase();
    const ext = name.includes(".") ? name.slice(name.lastIndexOf(".") + 1) : "";

    if (ext === "txt" || f.type === "text/plain") {
      const reader = new FileReader();
      reader.onload = () => setTranscript(String(reader.result || ""));
      reader.readAsText(f);
      return;
    }

    if (ext === "pdf" || ext === "docx") {
      setFileBusy(true);
      try {
        const fd = new FormData();
        fd.append("file", f);
        const res = await fetch("/scribe/extract", { method: "POST", body: fd });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          throw new Error(extractDetailMessage(data) || `HTTP ${res.status}`);
        }
        setTranscript(String(data.text || ""));
      } catch (err) {
        setError(err.message || "Could not extract text from file");
      } finally {
        setFileBusy(false);
      }
      return;
    }

    setError("Unsupported file type. Use .txt, .pdf, or .docx.");
  };

  const loadExampleTranscript = async (staticPath, label) => {
    setError("");
    if (staticPath.endsWith(".txt")) {
      setFileBusy(true);
      try {
        const res = await fetch(staticPath);
        if (!res.ok) throw new Error(`Could not load ${label}`);
        setTranscript(await res.text());
      } catch (err) {
        setError(err.message || "Load failed");
      } finally {
        setFileBusy(false);
      }
      return;
    }
    setFileBusy(true);
    try {
      const res = await fetch(staticPath);
      if (!res.ok) throw new Error(`Could not load ${label}`);
      const blob = await res.blob();
      const fname = staticPath.split("/").pop() || "sample.bin";
      const file = new File([blob], fname, { type: blob.type || "application/octet-stream" });
      const fd = new FormData();
      fd.append("file", file);
      const ex = await fetch("/scribe/extract", { method: "POST", body: fd });
      const data = await ex.json().catch(() => ({}));
      if (!ex.ok) throw new Error(extractDetailMessage(data) || `HTTP ${ex.status}`);
      setTranscript(String(data.text || ""));
    } catch (err) {
      setError(err.message || "Load failed");
    } finally {
      setFileBusy(false);
    }
  };

  const startDictation = () => {
    setError("");
    const SR = typeof window !== "undefined" && (window.SpeechRecognition || window.webkitSpeechRecognition);
    if (!SR) {
      setError("Browser dictation is not supported here. Use Chrome/Edge, upload a .txt/.pdf/.docx file, or paste from your EHR.");
      return;
    }
    try {
      const rec = new SR();
      rec.continuous = true;
      rec.interimResults = false;
      rec.lang = "en-US";
      rec.onresult = (ev) => {
        for (let i = ev.resultIndex; i < ev.results.length; i++) {
          if (!ev.results[i].isFinal) continue;
          const piece = (ev.results[i][0].transcript || "").trim();
          if (!piece) continue;
          setTranscript((prev) => {
            const p = (prev || "").trim();
            return p ? `${p}\n${piece}` : piece;
          });
        }
      };
      rec.onerror = () => setDictating(false);
      rec.onend = () => setDictating(false);
      recognitionRef.current = rec;
      rec.start();
      setDictating(true);
    } catch (_) {
      setError("Could not start microphone. Check browser permissions.");
      setDictating(false);
    }
  };

  const stopDictation = () => {
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch (_) {
        /* ignore */
      }
      recognitionRef.current = null;
    }
    setDictating(false);
  };

  const submit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    setNote(null);
    try {
      const res = await fetch("/scribe/note", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          transcript,
          specialty: specialty.trim() || null,
          visit_type: visitType.trim() || null,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        const d = data.detail;
        const msg =
          typeof d === "string"
            ? d
            : Array.isArray(d)
              ? d.map((x) => x.msg || JSON.stringify(x)).join("; ")
              : `HTTP ${res.status}`;
        throw new Error(msg);
      }
      setNote(data);
    } catch (err) {
      setError(err.message || "Request failed");
    } finally {
      setLoading(false);
    }
  };

  const copyText = (text) => {
    if (text) navigator.clipboard.writeText(text).catch(() => {});
  };

  const field = (label, text) => (
    <div className="scribe-field" key={label}>
      <div className="scribe-field-label">{label}</div>
      <div className="scribe-field-body">{text || "—"}</div>
    </div>
  );

  return (
    <>
      {svc && !svc.scribe_available && (
        <div className="card scribe-disclaimer" style={{ marginBottom: "14px" }}>
          <strong>Server config:</strong> Anthropic key {svc.anthropic_key_present ? "✓" : "✗"} · OpenAI key {svc.openai_key_present ? "✓" : "✗"} · OpenAI SDK {svc.openai_sdk_installed ? "installed" : "missing (pip install openai)"}. Provider: <code>{svc.scribe_llm_provider_env || "auto"}</code>.
          {svc.env_files_checked?.length > 0 && (
            <div className="muted" style={{ marginTop: "8px", fontSize: "0.78rem" }}>
              Loaded env from: {svc.env_files_checked.join(" · ")}
            </div>
          )}
        </div>
      )}
      {svc && svc.scribe_available && (
        <div className="card" style={{ padding: "10px 16px", marginBottom: "14px", fontSize: "0.82rem", color: "var(--text-secondary)" }}>
          Scribe ready ({svc.scribe_llm_provider_env || "auto"}). Anthropic {svc.anthropic_key_present ? "✓" : "—"} · OpenAI {svc.openai_key_present ? "✓" : "—"}
        </div>
      )}
      <div className="card">
        <div className="card-title"><div className="section-icon icon-teal">📝</div>AI Medical Scribe</div>
        <div className="card-subtitle">
          Bring encounter text from <strong>paste</strong> (EHR / Dragon), <strong>upload .txt / .pdf / .docx</strong> (text is extracted on the server), or <strong>browser dictation</strong> (Chrome/Edge). Then generate a <strong>draft</strong> SOAP + ICD-10 suggestions — not for autonomous clinical use.
        </div>
        <form onSubmit={submit}>
          <div className="form-grid" style={{ marginTop: "14px" }}>
            <div className="form-group">
              <label className="form-label">Specialty context (optional)</label>
              <input value={specialty} onChange={(e) => setSpecialty(e.target.value)} placeholder="e.g. Internal Medicine" />
            </div>
            <div className="form-group">
              <label className="form-label">Visit type (optional)</label>
              <input value={visitType} onChange={(e) => setVisitType(e.target.value)} placeholder="e.g. new patient, follow-up" />
            </div>
            <div className="form-group full">
              <label className="form-label">Encounter transcript</label>
              <input
                ref={fileInputRef}
                type="file"
                accept=".txt,.pdf,.docx,text/plain,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                style={{ display: "none" }}
                onChange={onTranscriptFile}
              />
              <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", marginBottom: "8px" }}>
                <button type="button" className="btn-secondary" disabled={fileBusy} onClick={() => fileInputRef.current?.click()}>
                  {fileBusy ? "Reading file…" : "Upload file"}
                </button>
                {!dictating ? (
                  <button type="button" className="btn-secondary" onClick={startDictation}>
                    🎤 Dictate (browser)
                  </button>
                ) : (
                  <button type="button" className="btn-secondary" onClick={stopDictation} style={{ borderColor: "#c53030", color: "#b91c1c" }}>
                    Stop dictation
                  </button>
                )}
                <button type="button" className="btn-secondary" onClick={() => { setTranscript(""); setError(""); }}>
                  Clear
                </button>
                <button type="button" className="btn-secondary" disabled={fileBusy} onClick={() => { setTranscript(SAMPLE_TRANSCRIPT); setError(""); }}>
                  Load sample (dialog)
                </button>
              </div>
              <div className="form-hint" style={{ marginBottom: "8px" }}>
                Demo inputs (same folder as <code>/static/scribe_examples/</code>):{" "}
                <button type="button" className="linkish" disabled={fileBusy} onClick={() => loadExampleTranscript("/static/scribe_examples/01_visit_dialog.txt", "visit dialog")}>
                  01 dialog
                </button>
                {" · "}
                <button type="button" className="linkish" disabled={fileBusy} onClick={() => loadExampleTranscript("/static/scribe_examples/02_chart_summary.txt", "chart summary")}>
                  02 chart .txt
                </button>
                {" · "}
                <button type="button" className="linkish" disabled={fileBusy} onClick={() => loadExampleTranscript("/static/scribe_examples/03_patient_summary.docx", "Word summary")}>
                  03 Word
                </button>
                {" · "}
                <button type="button" className="linkish" disabled={fileBusy} onClick={() => loadExampleTranscript("/static/scribe_examples/04_clinic_note.pdf", "PDF note")}>
                  04 PDF
                </button>
              </div>
              <textarea
                className="scribe-textarea"
                rows={14}
                value={transcript}
                onChange={(e) => setTranscript(e.target.value)}
                placeholder="Paste from EHR, upload .txt/.pdf/.docx, or dictate. Example: Doctor: … Patient: …"
              />
              <div className="form-hint">
                Minimum 30 characters. PDF/DOCX use server-side extraction (<code>POST /scribe/extract</code>). Dictation uses the Web Speech API (works best in Chrome over HTTPS or localhost). For production, pair with{" "}
                <strong>OpenAI Whisper</strong> or a vendor ASR on the server. Keys: <code>ANTHROPIC_API_KEY</code> / <code>OPENAI_API_KEY</code>,{" "}
                <code>SCRIBE_LLM_PROVIDER</code>.
              </div>
            </div>
          </div>
          {error && <div className="error-card" style={{ marginTop: "12px" }}>{error}</div>}
          <div style={{ marginTop: "16px" }}>
            <button type="submit" className="btn-primary" disabled={loading || fileBusy || transcript.trim().length < 30}>
              {loading ? <><div className="spinner" /> Generating note…</> : "Generate clinical note"}
            </button>
          </div>
        </form>
      </div>

      {note && (
        <>
          <div className="card" style={{ padding: "12px 18px", display: "flex", alignItems: "center", gap: "10px", flexWrap: "wrap" }}>
            <span className="badge badge-teal" style={{ fontSize: "0.72rem" }}>
              {note.llm_provider === "openai" ? "OpenAI" : note.llm_provider === "anthropic" ? "Anthropic Claude" : "LLM"}
            </span>
            <span className="muted" style={{ fontSize: "0.8rem" }}>Model used for this draft</span>
          </div>
          <div className="card scribe-disclaimer">
            <strong>Disclaimer:</strong> {note.disclaimer}
          </div>

          <div className="card">
            <div className="card-title"><div className="section-icon icon-blue">📄</div>Structured sections</div>
            <div className="scribe-grid">
              {field("Chief complaint", note.chief_complaint)}
              {field("HPI", note.hpi)}
              {field("ROS (pertinent)", note.ros_relevant)}
              {field("PMH", note.past_medical_history)}
              {field("Medications", note.medications)}
              {field("Allergies", note.allergies)}
              {field("Social history", note.social_history)}
              {field("Family history", note.family_history)}
              {field("Physical exam", note.physical_exam)}
              {field("Assessment", note.assessment)}
              {field("Plan", note.plan)}
            </div>
          </div>

          <div className="card">
            <div className="card-title"><div className="section-icon icon-purple">🏷</div>ICD-10-CM suggestions</div>
            <div className="card-subtitle">AI-suggested codes for billing discussion — not validated for claim submission.</div>
            {(note.icd10_codes || []).length === 0 ? (
              <p className="empty-state-text">No codes returned.</p>
            ) : (
              <table className="runs-table" style={{ marginTop: "12px" }}>
                <thead><tr><th>Code</th><th>Description</th><th>Rationale</th></tr></thead>
                <tbody>
                  {note.icd10_codes.map((row, i) => (
                    <tr key={i}>
                      <td><strong>{row.code}</strong></td>
                      <td>{row.description}</td>
                      <td style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>{row.rationale}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>

          <div className="card">
            <div className="card-title"><div className="section-icon icon-amber">🧠</div>Clinical reasoning (documentation)</div>
            <p style={{ margin: 0, lineHeight: 1.65 }}>{note.clinical_decision_explanation || "—"}</p>
          </div>

          <div className="card">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px" }}>
              <div className="card-title" style={{ margin: 0 }}><div className="section-icon icon-teal">📋</div>SOAP note (copy-ready)</div>
              <button type="button" className="btn-secondary" onClick={() => copyText(note.soap_note)}>Copy SOAP</button>
            </div>
            <pre className="soap-preview">{note.soap_note}</pre>
          </div>
        </>
      )}
    </>
  );
}

// ── App ───────────────────────────────────────────────────────────────────────

function App() {
  const [activeTab, setActiveTab] = useState("match");
  const [loading, setLoading] = useState(false);
  const [report, setReport] = useState(null);
  const [sessionId, setSessionId] = useState(null);
  const [pipelineEvents, setPipelineEvents] = useState([]);
  const resultsRef = useRef(null);

  const handleComplete = (r, sid) => {
    setReport(r);
    setSessionId(sid);
    if (r) setTimeout(() => resultsRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 150);
  };

  const handleRestore = (r, sid) => {
    setReport(r);
    setSessionId(sid);
    setActiveTab("match");
    setTimeout(() => resultsRef.current?.scrollIntoView({ behavior: "smooth" }), 200);
  };

  return (
    <>
      <header className="app-header">
        <div className="header-inner">
          <div className="header-icon">🧬</div>
          <div>
            <div className="header-title">Clinical AI Suite</div>
            <div className="header-subtitle">Trial matching · Medical scribe · LLM + structured clinical documentation</div>
          </div>
          <div className="header-badge">v1.0 · Beta</div>
        </div>
      </header>

      <div className="tab-nav-wrap">
        <div className="tab-nav">
          {[["match", "🔍 Match"], ["scribe", "📝 Scribe"], ["history", "🗂 History"], ["eval", "📊 Evaluation"]].map(([key, label]) => (
            <button key={key} className={`tab-btn ${activeTab === key ? "active" : ""}`} onClick={() => setActiveTab(key)}>{label}</button>
          ))}
        </div>
      </div>

      <main className="main">
        {activeTab === "match" && (
          <>
            <PatientForm onComplete={handleComplete} loading={loading} setLoading={setLoading} onEvents={setPipelineEvents} />
            <PipelineProgress events={pipelineEvents} loading={loading} />
            {report && <div ref={resultsRef}><MatchResults report={report} sessionId={sessionId} /></div>}
          </>
        )}
        {activeTab === "scribe"  && <ScribeTab />}
        {activeTab === "history" && <HistoryTab onRestore={handleRestore} />}
        {activeTab === "eval"    && <EvalTab />}
      </main>
    </>
  );
}

ReactDOM.createRoot(document.getElementById("root")).render(<App />);
