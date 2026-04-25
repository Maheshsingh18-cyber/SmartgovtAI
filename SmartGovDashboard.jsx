import { useState, useEffect, useCallback } from "react";

const API = "http://localhost:8000";

// ── Palette & design tokens ───────────────────────────────────────────────────
const theme = {
  bg:      "#0B0F1A",
  surface: "#111827",
  card:    "#161D2E",
  border:  "#1E2D45",
  accent:  "#00D4FF",
  green:   "#00E5A0",
  red:     "#FF4D6D",
  amber:   "#FFB84D",
  text:    "#E8F0FF",
  muted:   "#5A7498",
};

const css = `
  @import url('https://fonts.googleapis.com/css2?family=Syne:wght@400;600;700;800&family=JetBrains+Mono:wght@400;500&display=swap');

  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { background: ${theme.bg}; color: ${theme.text}; font-family: 'Syne', sans-serif; }

  ::-webkit-scrollbar { width: 6px; }
  ::-webkit-scrollbar-track { background: ${theme.bg}; }
  ::-webkit-scrollbar-thumb { background: ${theme.border}; border-radius: 3px; }

  @keyframes fadeUp {
    from { opacity:0; transform:translateY(16px); }
    to   { opacity:1; transform:translateY(0); }
  }
  @keyframes pulse { 0%,100%{opacity:1} 50%{opacity:.4} }
  @keyframes scanline {
    0%   { background-position: 0 0; }
    100% { background-position: 0 100%; }
  }
  .fade-up { animation: fadeUp .4s ease both; }
  .blink   { animation: pulse 2s infinite; }

  .grid-2 { display:grid; grid-template-columns:1fr 1fr; gap:16px; }
  .grid-3 { display:grid; grid-template-columns:1fr 1fr 1fr; gap:16px; }
  @media(max-width:900px) { .grid-2,.grid-3 { grid-template-columns:1fr; } }
`;

// ── Tiny components ───────────────────────────────────────────────────────────
const Card = ({ children, style = {} }) => (
  <div style={{
    background: theme.card, border: `1px solid ${theme.border}`,
    borderRadius: 12, padding: 20, ...style,
  }}>
    {children}
  </div>
);

const Badge = ({ label, color }) => (
  <span style={{
    background: color + "22", color, border: `1px solid ${color}44`,
    borderRadius: 6, padding: "2px 10px", fontSize: 12,
    fontFamily: "'JetBrains Mono'", fontWeight: 500,
  }}>{label}</span>
);

const priorityColor = p =>
  p === "high" ? theme.red : p === "medium" ? theme.amber : theme.green;

const Dot = ({ color }) => (
  <span style={{
    display: "inline-block", width: 8, height: 8,
    borderRadius: "50%", background: color, marginRight: 6,
  }} />
);

// ── Stat card ─────────────────────────────────────────────────────────────────
const StatCard = ({ label, value, sub, color = theme.accent, delay = 0 }) => (
  <Card style={{ animationDelay: `${delay}ms` }} className="fade-up">
    <p style={{ fontSize: 11, color: theme.muted, letterSpacing: 2, textTransform: "uppercase", marginBottom: 8 }}>
      {label}
    </p>
    <p style={{ fontSize: 38, fontWeight: 800, color, lineHeight: 1 }}>{value}</p>
    {sub && <p style={{ fontSize: 12, color: theme.muted, marginTop: 6 }}>{sub}</p>}
  </Card>
);

// ── Horizontal bar ────────────────────────────────────────────────────────────
const Bar = ({ label, value, max, color }) => (
  <div style={{ marginBottom: 14 }}>
    <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
      <span style={{ fontSize: 13 }}>{label}</span>
      <span style={{ fontSize: 13, fontFamily: "'JetBrains Mono'", color }}>{value}</span>
    </div>
    <div style={{ height: 6, background: theme.border, borderRadius: 3 }}>
      <div style={{
        height: 6, borderRadius: 3, background: color,
        width: `${Math.min(100, (value / max) * 100)}%`,
        transition: "width .8s cubic-bezier(.4,0,.2,1)",
      }} />
    </div>
  </div>
);

// ── Main App ──────────────────────────────────────────────────────────────────
export default function App() {
  const [tab, setTab]             = useState("dashboard");
  const [analytics, setAnalytics] = useState([]);
  const [loading, setLoading]     = useState(false);
  const [error, setError]         = useState(null);

  // classify form
  const [cText, setCText]  = useState("");
  const [cCid, setCCid]    = useState("");
  const [cResult, setCResult] = useState(null);
  const [cLoading, setCLoading] = useState(false);

  // queue form
  const [qLoc, setQLoc]    = useState("");
  const [qCount, setQCount] = useState("");
  const [qResult, setQResult] = useState(null);

  // health
  const [health, setHealth] = useState(null);

  const fetchAnalytics = useCallback(async () => {
    setLoading(true); setError(null);
    try {
      const r = await fetch(`${API}/api/v1/analytics?hours=24`);
      if (!r.ok) throw new Error(await r.text());
      const d = await r.json();
      setAnalytics(d.data || []);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, []);

  const fetchHealth = useCallback(async () => {
    try {
      const r = await fetch(`${API}/health`);
      const d = await r.json();
      setHealth(d);
    } catch {
      setHealth({ status: "unreachable" });
    }
  }, []);

  useEffect(() => { fetchAnalytics(); fetchHealth(); }, []);

  const classify = async () => {
    if (!cText || !cCid) return;
    setCLoading(true); setCResult(null);
    try {
      const r = await fetch(`${API}/api/v1/classify?text=${encodeURIComponent(cText)}&citizen_id=${encodeURIComponent(cCid)}`, { method: "POST" });
      const d = await r.json();
      setCResult(d);
    } catch (e) { setCResult({ error: e.message }); }
    finally { setCLoading(false); }
  };

  const predictQueue = async () => {
    if (!qLoc) return;
    try {
      const r = await fetch(`${API}/api/v1/queue-predict?location_id=${encodeURIComponent(qLoc)}&people_count=${qCount || 50}`, { method: "POST" });
      const d = await r.json();
      setQResult(d);
    } catch (e) { setQResult({ error: e.message }); }
  };

  const totalComplaints = analytics.reduce((s, r) => s + (r.total || 0), 0);
  const totalUrgent     = analytics.reduce((s, r) => s + (r.urgent || 0), 0);
  const maxTotal        = Math.max(...analytics.map(r => r.total || 0), 1);

  const tabStyle = (t) => ({
    padding: "8px 20px", borderRadius: 8, cursor: "pointer", fontWeight: 600,
    fontSize: 14, border: "none",
    background: tab === t ? theme.accent + "22" : "transparent",
    color:      tab === t ? theme.accent : theme.muted,
    borderBottom: tab === t ? `2px solid ${theme.accent}` : "2px solid transparent",
    transition: "all .2s",
  });

  const inputStyle = {
    width: "100%", padding: "10px 14px", borderRadius: 8,
    background: theme.surface, border: `1px solid ${theme.border}`,
    color: theme.text, fontSize: 14, fontFamily: "'Syne', sans-serif",
    outline: "none", marginBottom: 10,
  };

  const btnStyle = (color = theme.accent) => ({
    padding: "10px 24px", borderRadius: 8, border: "none", cursor: "pointer",
    background: color + "22", color, border: `1px solid ${color}44`,
    fontWeight: 700, fontSize: 14, fontFamily: "'Syne'",
    transition: "background .2s",
  });

  return (
    <>
      <style>{css}</style>

      {/* ── Header ── */}
      <div style={{
        background: theme.surface, borderBottom: `1px solid ${theme.border}`,
        padding: "0 32px", display: "flex", alignItems: "center",
        justifyContent: "space-between", height: 60, position: "sticky", top: 0, zIndex: 100,
      }}>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <div style={{
            width: 32, height: 32, borderRadius: 8,
            background: `linear-gradient(135deg, ${theme.accent}, ${theme.green})`,
            display: "flex", alignItems: "center", justifyContent: "center",
            fontSize: 16,
          }}>⚡</div>
          <span style={{ fontWeight: 800, fontSize: 18, letterSpacing: -0.5 }}>SmartGov AI</span>
          <Badge label="v2.0 PRODUCTION" color={theme.green} />
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          {health && (
            <span style={{ fontSize: 12, fontFamily: "'JetBrains Mono'" }}>
              <Dot color={health.status === "ok" ? theme.green : theme.red} />
              API {health.status}
            </span>
          )}
        </div>
      </div>

      {/* ── Nav ── */}
      <div style={{ display: "flex", gap: 4, padding: "16px 32px 0", borderBottom: `1px solid ${theme.border}` }}>
        {["dashboard", "classify", "queue", "docs"].map(t => (
          <button key={t} onClick={() => setTab(t)} style={tabStyle(t)}>
            {t.charAt(0).toUpperCase() + t.slice(1)}
          </button>
        ))}
      </div>

      {/* ── Content ── */}
      <div style={{ padding: 32, maxWidth: 1200, margin: "0 auto" }}>

        {/* DASHBOARD */}
        {tab === "dashboard" && (
          <div className="fade-up">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 24 }}>
              <h2 style={{ fontWeight: 800, fontSize: 22 }}>24-Hour Overview</h2>
              <button onClick={fetchAnalytics} style={btnStyle(theme.accent)}>↻ Refresh</button>
            </div>

            {error && (
              <div style={{ background: theme.red + "22", border: `1px solid ${theme.red}44`, borderRadius: 10, padding: 16, marginBottom: 20, color: theme.red }}>
                ⚠ Could not reach API: {error}. Make sure the backend is running on port 8000.
              </div>
            )}

            <div className="grid-3" style={{ marginBottom: 24 }}>
              <StatCard label="Total Complaints" value={loading ? "…" : totalComplaints} color={theme.accent} delay={0} />
              <StatCard label="Urgent (High)" value={loading ? "…" : totalUrgent} color={theme.red} sub="Require immediate action" delay={80} />
              <StatCard label="Departments" value={loading ? "…" : analytics.length} color={theme.green} sub="Actively routing" delay={160} />
            </div>

            <Card>
              <p style={{ fontWeight: 700, marginBottom: 20 }}>Complaints by Department</p>
              {loading && <p style={{ color: theme.muted }}>Loading…</p>}
              {!loading && analytics.length === 0 && (
                <p style={{ color: theme.muted }}>No data yet. Seed the database and classify some complaints.</p>
              )}
              {analytics.map((row, i) => (
                <Bar key={i}
                  label={row.department}
                  value={row.total}
                  max={maxTotal}
                  color={theme.accent}
                />
              ))}
            </Card>

            {analytics.length > 0 && (
              <div className="grid-2" style={{ marginTop: 16 }}>
                <Card>
                  <p style={{ fontWeight: 700, marginBottom: 16 }}>Urgent by Department</p>
                  {analytics.map((row, i) => (
                    <Bar key={i} label={row.department} value={row.urgent || 0} max={Math.max(...analytics.map(r => r.urgent || 0), 1)} color={theme.red} />
                  ))}
                </Card>
                <Card>
                  <p style={{ fontWeight: 700, marginBottom: 16 }}>Avg Resolution (hours)</p>
                  {analytics.map((row, i) => (
                    <Bar key={i} label={row.department}
                      value={parseFloat(row.avg_resolution_hours || 0).toFixed(1)}
                      max={Math.max(...analytics.map(r => parseFloat(r.avg_resolution_hours || 0)), 1)}
                      color={theme.amber} />
                  ))}
                </Card>
              </div>
            )}
          </div>
        )}

        {/* CLASSIFY */}
        {tab === "classify" && (
          <div className="fade-up" style={{ maxWidth: 640 }}>
            <h2 style={{ fontWeight: 800, fontSize: 22, marginBottom: 6 }}>Classify Complaint</h2>
            <p style={{ color: theme.muted, marginBottom: 24, fontSize: 14 }}>
              BERT + Random Forest model routes to the correct department and assigns priority.
            </p>
            <Card>
              <label style={{ fontSize: 12, color: theme.muted, letterSpacing: 1, textTransform: "uppercase" }}>Citizen ID</label>
              <input style={inputStyle} value={cCid} onChange={e => setCCid(e.target.value)} placeholder="e.g. CIT12345" />
              <label style={{ fontSize: 12, color: theme.muted, letterSpacing: 1, textTransform: "uppercase" }}>Complaint (Hindi or English)</label>
              <textarea style={{ ...inputStyle, height: 100, resize: "vertical" }}
                value={cText} onChange={e => setCText(e.target.value)}
                placeholder="पानी की सप्लाई 3 दिन से बंद है…" />
              <button onClick={classify} disabled={cLoading} style={btnStyle()}>
                {cLoading ? "Classifying…" : "→ Classify"}
              </button>

              {cResult && !cResult.error && (
                <div style={{ marginTop: 20, padding: 16, background: theme.surface, borderRadius: 8, border: `1px solid ${theme.border}` }}>
                  <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginBottom: 12 }}>
                    <Badge label={cResult.department?.toUpperCase()} color={theme.accent} />
                    <Badge label={`PRIORITY: ${cResult.priority?.toUpperCase()}`} color={priorityColor(cResult.priority)} />
                  </div>
                  <p style={{ fontFamily: "'JetBrains Mono'", fontSize: 13, color: theme.muted }}>
                    ID #{cResult.complaint_id} · Urgency {(cResult.urgency_score * 100).toFixed(0)}% · Confidence {(cResult.confidence * 100).toFixed(0)}%
                  </p>
                </div>
              )}
              {cResult?.error && (
                <p style={{ color: theme.red, marginTop: 16, fontSize: 13 }}>Error: {cResult.error}</p>
              )}
            </Card>
          </div>
        )}

        {/* QUEUE */}
        {tab === "queue" && (
          <div className="fade-up" style={{ maxWidth: 540 }}>
            <h2 style={{ fontWeight: 800, fontSize: 22, marginBottom: 6 }}>Queue Predictor</h2>
            <p style={{ color: theme.muted, marginBottom: 24, fontSize: 14 }}>
              Gradient Boosting model estimates wait time based on location, hour, and crowd count.
            </p>
            <Card>
              <label style={{ fontSize: 12, color: theme.muted, letterSpacing: 1, textTransform: "uppercase" }}>Location ID</label>
              <input style={inputStyle} value={qLoc} onChange={e => setQLoc(e.target.value)} placeholder="e.g. LOC_INDORE_01" />
              <label style={{ fontSize: 12, color: theme.muted, letterSpacing: 1, textTransform: "uppercase" }}>Estimated People Count</label>
              <input style={inputStyle} type="number" value={qCount} onChange={e => setQCount(e.target.value)} placeholder="50" />
              <button onClick={predictQueue} style={btnStyle(theme.green)}>→ Predict Wait</button>

              {qResult && !qResult.error && (
                <div style={{ marginTop: 20, padding: 16, background: theme.surface, borderRadius: 8, border: `1px solid ${theme.border}` }}>
                  <div style={{ display: "flex", gap: 10, marginBottom: 12 }}>
                    <Badge label={`CROWD: ${qResult.crowd_level}`}
                      color={qResult.crowd_level === "HIGH" ? theme.red : qResult.crowd_level === "MEDIUM" ? theme.amber : theme.green} />
                  </div>
                  <p style={{ fontSize: 28, fontWeight: 800, color: theme.green }}>{qResult.estimated_wait_time}</p>
                  <p style={{ fontSize: 13, color: theme.muted, marginTop: 6 }}>Best time to visit: {qResult.best_visit_time}</p>
                </div>
              )}
            </Card>
          </div>
        )}

        {/* DOCS */}
        {tab === "docs" && (
          <div className="fade-up" style={{ maxWidth: 720 }}>
            <h2 style={{ fontWeight: 800, fontSize: 22, marginBottom: 6 }}>Setup Guide</h2>
            <p style={{ color: theme.muted, marginBottom: 24, fontSize: 14 }}>Follow these steps to get the full stack running.</p>

            {[
              { step: "1", title: "Start Docker stack", code: "docker-compose up -d" },
              { step: "2", title: "Seed the database", code: "docker exec -it smartgov-backend-1 python seed_data.py --rows 10000" },
              { step: "3", title: "Train models", code: "docker exec -it smartgov-backend-1 python train_models.py" },
              { step: "4", title: "Check API health", code: "curl http://localhost:8000/health" },
            ].map(({ step, title, code }) => (
              <Card key={step} style={{ marginBottom: 12 }}>
                <div style={{ display: "flex", gap: 14, alignItems: "flex-start" }}>
                  <div style={{
                    width: 28, height: 28, borderRadius: "50%", flexShrink: 0,
                    background: theme.accent + "22", color: theme.accent,
                    display: "flex", alignItems: "center", justifyContent: "center",
                    fontWeight: 800, fontSize: 13,
                  }}>{step}</div>
                  <div style={{ flex: 1 }}>
                    <p style={{ fontWeight: 700, marginBottom: 8 }}>{title}</p>
                    <pre style={{
                      background: theme.bg, border: `1px solid ${theme.border}`,
                      borderRadius: 6, padding: "10px 14px",
                      fontFamily: "'JetBrains Mono'", fontSize: 13, color: theme.green,
                      overflowX: "auto", whiteSpace: "pre-wrap",
                    }}>{code}</pre>
                  </div>
                </div>
              </Card>
            ))}

            <Card style={{ marginTop: 8 }}>
              <p style={{ fontWeight: 700, marginBottom: 12 }}>Key Fixes in v2</p>
              {[
                ["Analytics endpoint", "Fixed undefined cursor bug; rows returned as proper JSON array"],
                ["DB connection pooling", "ThreadedConnectionPool (2–20 conns); auto commit/rollback via context manager"],
                ["Async OCR", "EasyOCR runs in thread pool via BackgroundTasks; API returns immediately"],
                ["Training data", "10 diverse templates × 5 departments with augmentation to 1000+ per class"],
                ["Queue model", "Upgraded to GradientBoostingRegressor with realistic synthetic data"],
                ["Docker startup", "seed_data.py runs as Python, not psql -f"],
                ["CORS", "Locked to ALLOWED_ORIGINS env var; no wildcard in production"],
                ["Missing indexes", "Added idx_complaints_created and idx_queue_recorded_at"],
              ].map(([fix, desc]) => (
                <div key={fix} style={{ display: "flex", gap: 10, marginBottom: 10, fontSize: 14 }}>
                  <span style={{ color: theme.green, flexShrink: 0 }}>✓</span>
                  <div><strong>{fix}</strong> — <span style={{ color: theme.muted }}>{desc}</span></div>
                </div>
              ))}
            </Card>
          </div>
        )}
      </div>
    </>
  );
}
