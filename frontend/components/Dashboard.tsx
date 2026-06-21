"use client";
import {
  Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { Award, FileDown, GraduationCap, History, Lock, Trophy } from "lucide-react";
import { api } from "@/lib/api";
import { useStore } from "@/lib/store";
import { useToast } from "./Toast";
import { BAND_META, CHANCE_META } from "@/lib/constants";
import type { AnalyzeResponse } from "@/lib/types";

const upsell = "Premium feature — upgrade from the top bar to unlock.";

const CHANCE_ORDER = ["Very Safe", "Safe", "Moderate", "Risky", "Dream"];
const BAND_ORDER = ["Safe", "Moderate", "Dream"] as const;

export function Dashboard({ data }: { data: AnalyzeResponse }) {
  const { profile } = useStore();
  const push = useToast((st) => st.push);
  const s = data.summary;
  const locked = data.locked_features ?? [];
  const can = (f: string) => !locked.includes(f);
  const download = (kind: "excel" | "pdf") => {
    if (!can(`${kind}_export`)) { push("info", `${kind.toUpperCase()} export is Premium — upgrade to download.`); return; }
    api.download(kind, profile).catch((e) => push("error", e.message ?? "Download failed"));
  };

  const chanceData = CHANCE_ORDER.map((c) => ({ name: c, value: (s as any)[c] ?? 0 }));
  const branchData = topN(s.branch_distribution, 8);
  const cityData = topN(s.city_distribution, 8);
  const probData = data.matches.slice(0, 12).map((m) => ({
    name: `${m.college_code}`, prob: m.probability, college: m.college,
  }));
  const trendData = buildTrend(data);

  const elig = data.eligibility;
  const eligCls = elig ? ({
    "Eligible": "border-green-300 bg-green-50 text-green-800 dark:bg-green-900/30 dark:text-green-100",
    "Possibly Eligible": "border-amber-300 bg-amber-50 text-amber-800 dark:bg-amber-900/30 dark:text-amber-100",
    "Not Eligible": "border-red-300 bg-red-50 text-red-800 dark:bg-red-900/30 dark:text-red-100",
  }[elig.status]) : "";

  return (
    <div className="space-y-5 animate-fade-in">
      {data.limited && (
        <div className="flex flex-wrap items-center gap-2 rounded-lg border border-amber-300 bg-amber-50 px-4 py-2.5 text-sm text-amber-800 dark:bg-amber-900/30 dark:text-amber-100">
          <Lock size={15} />
          <span><b>Free plan:</b> showing top {data.returned_matches} of {data.total_matches} matches.
          Upgrade to Premium for the full list, historical cutoffs and PDF/Excel exports.</span>
        </div>
      )}
      {elig && (
        <div className={`rounded-lg border px-4 py-2.5 text-sm ${eligCls}`}>
          <b>{data.admission_type} — DSE Eligibility: {elig.status}.</b> {elig.reason}
        </div>
      )}
      {/* Safe / Moderate / Dream — primary classification */}
      <div>
        <div className="mb-2 flex items-center justify-between">
          <h3 className="text-sm font-semibold" style={{ color: "var(--muted)" }}>
            Classification — {data.admission_type} ({s.total} matched · rounds {(data.rounds_available ?? []).join(", ") || "—"})
          </h3>
        </div>
        <div className="grid grid-cols-3 gap-3">
          {BAND_ORDER.map((b) => (
            <div key={b} className="card !p-4" style={{ borderTop: `3px solid ${BAND_META[b].dot}` }}>
              <div className="flex items-center justify-between">
                <span className="font-medium">{b}</span>
                <span className="h-2.5 w-2.5 rounded-full" style={{ background: BAND_META[b].dot }} />
              </div>
              <div className="mt-1 text-3xl font-bold" style={{ color: BAND_META[b].color }}>
                {s.bands?.[b] ?? 0}
              </div>
              <div className="text-[11px]" style={{ color: "var(--muted)" }}>{s.band_logic?.[b]}</div>
            </div>
          ))}
        </div>
        <p className="mt-1.5 text-[11px]" style={{ color: "var(--muted)" }}>
          Transparent rule: {s.band_logic?.note}. No AI guessing — classification is purely the gap vs the latest actual cutoff.
        </p>
      </div>

      {/* detailed 5-band cards */}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-6">
        <Card label="Matched" value={s.total} icon={<GraduationCap size={18} />} accent="#2563eb" />
        {CHANCE_ORDER.map((c) => (
          <Card key={c} label={c} value={(s as any)[c] ?? 0}
            accent={CHANCE_META[c].dot} icon={<span className="text-lg">●</span>} />
        ))}
      </div>

      <div className="grid gap-3 md:grid-cols-2">
        {s.top_college && (
          <Highlight icon={<Trophy size={18} className="text-amber-500" />} title="Highest Ranked Eligible">
            {s.top_college.college} — {s.top_college.branch} · {s.top_college.probability}% chance
          </Highlight>
        )}
        {s.lowest_cutoff_college && (
          <Highlight icon={<Award size={18} className="text-brand-600" />} title="Lowest Cutoff Match">
            {s.lowest_cutoff_college.college} — {s.lowest_cutoff_college.branch} · cutoff {s.lowest_cutoff_college.cutoff}
          </Highlight>
        )}
      </div>

      {/* downloads */}
      <div className="card flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="font-semibold">Download Report</h3>
          <p className="text-xs" style={{ color: "var(--muted)" }}>9-sheet Excel workbook or a formatted PDF.</p>
        </div>
        <div className="flex gap-2">
          <button className={can("excel_export") ? "btn-primary" : "btn-ghost opacity-60"}
            title={can("excel_export") ? "" : upsell} onClick={() => download("excel")}>
            {can("excel_export") ? <FileDown size={16} /> : <Lock size={14} />} Excel
          </button>
          <button className={can("pdf_export") ? "btn-primary" : "btn-ghost opacity-60"}
            title={can("pdf_export") ? "" : upsell} onClick={() => download("pdf")}>
            {can("pdf_export") ? <FileDown size={16} /> : <Lock size={14} />} PDF
          </button>
        </div>
      </div>

      {/* Historical Cutoffs — actual stored rounds only (Premium) */}
      <HistoricalCutoffs data={data} locked={!can("historical_cutoffs")} />

      <div className="grid gap-5 lg:grid-cols-2">
        <ChartCard title="Admission Chance Distribution">
          <ResponsiveContainer width="100%" height={260}>
            <PieChart>
              <Pie data={chanceData} dataKey="value" nameKey="name" innerRadius={55} outerRadius={90} paddingAngle={2}>
                {chanceData.map((d) => <Cell key={d.name} fill={CHANCE_META[d.name].dot} />)}
              </Pie>
              <Tooltip /><Legend />
            </PieChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="Top Admission Probabilities">
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={probData}>
              <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
              <XAxis dataKey="name" fontSize={11} /><YAxis domain={[0, 100]} fontSize={11} />
              <Tooltip formatter={(v: any, _n, p: any) => [`${v}%`, p.payload.college]} />
              <Bar dataKey="prob" radius={[6, 6, 0, 0]}>
                {probData.map((d, i) => (
                  <Cell key={i} fill={d.prob >= 80 ? "#22c55e" : d.prob >= 60 ? "#84cc16" : d.prob >= 35 ? "#eab308" : "#f87171"} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="Branch Distribution">
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={branchData} layout="vertical">
              <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
              <XAxis type="number" fontSize={11} /><YAxis type="category" dataKey="name" width={120} fontSize={10} />
              <Tooltip /><Bar dataKey="value" fill="#2563eb" radius={[0, 6, 6, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="City Distribution">
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={cityData}>
              <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
              <XAxis dataKey="name" fontSize={11} /><YAxis fontSize={11} />
              <Tooltip /><Bar dataKey="value" fill="#7c3aed" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>

        {trendData.length > 0 && (
          <ChartCard title="Cutoff Trend — Top Picks (R1 → R2 → R3)" wide>
            <ResponsiveContainer width="100%" height={300}>
              <LineChart data={trendData}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                <XAxis dataKey="round" fontSize={12} /><YAxis domain={["auto", "auto"]} fontSize={11} />
                <Tooltip /><Legend />
                {trendSeries(data).map((key, i) => (
                  <Line key={key} type="monotone" dataKey={key} stroke={LINE_COLORS[i % LINE_COLORS.length]}
                    strokeWidth={2} dot={{ r: 3 }} />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </ChartCard>
        )}
      </div>
    </div>
  );
}

const LINE_COLORS = ["#2563eb", "#16a34a", "#d97706", "#dc2626", "#7c3aed", "#0891b2"];

function trendSeries(data: AnalyzeResponse): string[] {
  return data.trends.slice(0, 5).map((t) => `${shortName(t.college)} ${abbr(t.branch)}`);
}

function buildTrend(data: AnalyzeResponse) {
  const top = data.trends.slice(0, 5);
  if (top.length === 0) return [];
  const rounds = Array.from(new Set(top.flatMap((t) => Object.keys(t.rounds)))).sort();
  return rounds.map((r) => {
    const row: any = { round: `Round ${r}` };
    top.forEach((t) => { row[`${shortName(t.college)} ${abbr(t.branch)}`] = t.rounds[r]; });
    return row;
  });
}

function shortName(s: string) { return s.split("(")[0].trim().slice(0, 16); }
function abbr(b: string) { return b.split(" ").map((w) => w[0]).join("").slice(0, 4); }
function topN(obj: Record<string, number>, n: number) {
  return Object.entries(obj).sort((a, b) => b[1] - a[1]).slice(0, n).map(([name, value]) => ({ name, value }));
}

function HistoricalCutoffs({ data, locked }: { data: AnalyzeResponse; locked?: boolean }) {
  const rounds = data.rounds_available ?? [];
  const rows = data.matches.slice(0, 25); // top matches
  if (locked) {
    return (
      <div className="card">
        <div className="mb-1 flex items-center gap-2">
          <History size={18} className="text-brand-600" />
          <h3 className="font-semibold">Historical Cutoffs</h3>
          <span className="chip bg-amber-100 text-amber-700"><Lock size={11} className="mr-1 inline" />Premium</span>
        </div>
        <div className="grid place-items-center gap-2 rounded-lg border border-dashed py-10 text-center"
          style={{ borderColor: "var(--border)" }}>
          <Lock size={26} className="text-slate-400" />
          <p className="font-medium">Round-by-round cutoff history is a Premium feature</p>
          <p className="text-sm" style={{ color: "var(--muted)" }}>
            Upgrade to see every CAP round ({rounds.join(", ") || "—"}) for each matched college.
          </p>
        </div>
      </div>
    );
  }
  return (
    <div className="card">
      <div className="mb-1 flex items-center gap-2">
        <History size={18} className="text-brand-600" />
        <h3 className="font-semibold">Historical Cutoffs</h3>
      </div>
      <p className="mb-3 text-xs" style={{ color: "var(--muted)" }}>
        Actual stored cutoffs per CAP round for {data.admission_type} (rounds {rounds.join(", ") || "—"}).
        No predictions or fabricated trends — only ingested data.
      </p>
      <div className="overflow-x-auto rounded-lg border" style={{ borderColor: "var(--border)" }}>
        <table className="w-full text-sm">
          <thead className="bg-slate-50 dark:bg-slate-800/60">
            <tr>
              {["College", "Branch", "Category", ...rounds.map((r) => `CAP Round ${r}`)].map((h) => (
                <th key={h} className="px-3 py-2 text-left font-semibold whitespace-nowrap">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((m, i) => (
              <tr key={i} className="border-t" style={{ borderColor: "var(--border)" }}>
                <td className="px-3 py-1.5 whitespace-nowrap">{m.college}</td>
                <td className="px-3 py-1.5 whitespace-nowrap">{m.branch}</td>
                <td className="px-3 py-1.5">{m.category}</td>
                {rounds.map((r) => (
                  <td key={r} className="px-3 py-1.5 tabular-nums">
                    {m.history?.[r] != null ? m.history[r].toFixed(2) : <span className="text-slate-400">—</span>}
                  </td>
                ))}
              </tr>
            ))}
            {rows.length === 0 && (
              <tr><td colSpan={3 + rounds.length} className="px-3 py-8 text-center text-slate-400">No data</td></tr>
            )}
          </tbody>
        </table>
      </div>
      <p className="mt-2 text-[11px]" style={{ color: "var(--muted)" }}>Showing top {rows.length} matched colleges. Full history for all matches is in the Results tab and Excel export.</p>
    </div>
  );
}

function Card({ label, value, accent, icon }: { label: string; value: number; accent: string; icon: React.ReactNode }) {
  return (
    <div className="card !p-3">
      <div className="flex items-center justify-between">
        <span className="text-xs" style={{ color: "var(--muted)" }}>{label}</span>
        <span style={{ color: accent }}>{icon}</span>
      </div>
      <div className="mt-1 text-2xl font-bold" style={{ color: accent }}>{value}</div>
    </div>
  );
}

function Highlight({ icon, title, children }: { icon: React.ReactNode; title: string; children: React.ReactNode }) {
  return (
    <div className="card flex items-start gap-3">
      <div className="mt-0.5">{icon}</div>
      <div>
        <div className="text-xs" style={{ color: "var(--muted)" }}>{title}</div>
        <div className="font-medium">{children}</div>
      </div>
    </div>
  );
}

function ChartCard({ title, children, wide }: { title: string; children: React.ReactNode; wide?: boolean }) {
  return (
    <div className={`card ${wide ? "lg:col-span-2" : ""}`}>
      <h3 className="mb-3 font-semibold">{title}</h3>
      {children}
    </div>
  );
}
