"use client";
import { useEffect, useState } from "react";
import { Bug, RefreshCw } from "lucide-react";
import { api } from "@/lib/api";

export function DebugPanel() {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(false);

  const load = () => { setLoading(true); api.debug().then(setData).finally(() => setLoading(false)); };
  useEffect(() => { load(); }, []);

  return (
    <div className="space-y-5 animate-fade-in">
      <div className="card flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Bug className="text-brand-600" size={20} />
          <h2 className="text-lg font-semibold">Admin Debug Panel</h2>
        </div>
        <button className="btn-ghost" onClick={load}><RefreshCw size={15} className={loading ? "animate-spin" : ""} /> Refresh</button>
      </div>

      {!data ? <div className="card h-32 animate-pulse" /> : (
        <>
          <div className="grid gap-3 md:grid-cols-4">
            <Stat label="Institutes" value={data.database.institutes} />
            <Stat label="Branches" value={data.database.branches} />
            <Stat label="Cutoff Records" value={data.database.cutoffs} />
            <Stat label="Uptime (s)" value={data.uptime_seconds} />
          </div>

          <div className="grid gap-5 md:grid-cols-2">
            <div className="card">
              <h3 className="mb-2 font-semibold">Records by Admission Type</h3>
              {Object.entries(data.database.by_admission_type).map(([k, v]: any) => (
                <Row key={k} k={k} v={v} />
              ))}
            </div>
            <div className="card">
              <h3 className="mb-2 font-semibold">Records by Round</h3>
              {Object.entries(data.database.by_round).map(([k, v]: any) => (
                <Row key={k} k={`Round ${k}`} v={v} />
              ))}
            </div>
          </div>

          <div className="card">
            <h3 className="mb-2 font-semibold">Last Ingestion Job</h3>
            {!data.last_job ? <p className="text-sm" style={{ color: "var(--muted)" }}>No ingestion run yet.</p> : (
              <>
                <div className="mb-2 flex flex-wrap gap-4 text-sm">
                  <span>Status: <b>{data.last_job.status}</b></span>
                  <span>Stage: <b>{data.last_job.stage}</b></span>
                  <span>Progress: <b>{data.last_job.percent}%</b></span>
                  {data.last_job.result && <>
                    <span>Added: <b>{data.last_job.result.records_added}</b></span>
                    <span>Updated: <b>{data.last_job.result.records_updated}</b></span>
                    <span>Skipped: <b>{data.last_job.result.duplicates_skipped}</b></span>
                    <span>Time: <b>{data.last_job.result.processing_seconds}s</b></span>
                  </>}
                </div>
                {data.last_job.result?.file_reports?.length > 0 && (
                  <div className="mb-3 overflow-x-auto rounded-lg border" style={{ borderColor: "var(--border)" }}>
                    <table className="w-full text-xs">
                      <thead className="bg-slate-50 dark:bg-slate-800/60">
                        <tr>{["File", "Detected Type", "Admission", "Records", "Status"].map((h) => <th key={h} className="px-3 py-1.5 text-left font-semibold">{h}</th>)}</tr>
                      </thead>
                      <tbody>
                        {data.last_job.result.file_reports.map((f: any, i: number) => (
                          <tr key={i} className="border-t" style={{ borderColor: "var(--border)" }}>
                            <td className="px-3 py-1.5">{f.name}</td><td className="px-3 py-1.5">{f.file_type}</td>
                            <td className="px-3 py-1.5">{f.admission_type}</td><td className="px-3 py-1.5">{f.records}</td>
                            <td className="px-3 py-1.5">{f.status}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
                <pre className="max-h-60 overflow-auto rounded-lg bg-slate-900 p-3 text-xs text-green-300">
                  {(data.last_job.logs ?? []).join("\n") || "no logs"}
                </pre>
              </>
            )}
          </div>
        </>
      )}
    </div>
  );
}

function Stat({ label, value }: { label: string; value: number }) {
  return <div className="card !p-3"><div className="text-2xl font-bold text-brand-600">{Number(value).toLocaleString()}</div><div className="text-xs" style={{ color: "var(--muted)" }}>{label}</div></div>;
}
function Row({ k, v }: { k: string; v: number }) {
  return <div className="flex justify-between border-b py-1 text-sm last:border-0" style={{ borderColor: "var(--border)" }}><span style={{ color: "var(--muted)" }}>{k}</span><span className="font-semibold">{Number(v).toLocaleString()}</span></div>;
}
