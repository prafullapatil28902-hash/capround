"use client";
import { useCallback, useRef, useState } from "react";
import {
  Database, FileSpreadsheet, FileText, RefreshCw, Trash2, UploadCloud, X,
} from "lucide-react";
import { api } from "@/lib/api";
import { useToast } from "./Toast";
import { ADMISSION_TYPES } from "@/lib/constants";
import type { FileReport, IngestJob, Stats } from "@/lib/types";

interface QueuedFile { file: File; }

const STAGE_STEPS = ["Parsing file", "Extracting tables", "Building database", "Completed"];

export function Uploader({ stats, onRefresh }: { stats: Stats | null; onRefresh: () => void }) {
  const [drag, setDrag] = useState(false);
  const [queue, setQueue] = useState<QueuedFile[]>([]);
  const [year, setYear] = useState("2024");
  const [round, setRound] = useState("1");
  const [admission, setAdmission] = useState("Direct Second Year Engineering");
  const [job, setJob] = useState<IngestJob | null>(null);
  const [busy, setBusy] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const push = useToast((s) => s.push);

  const addFiles = useCallback((files: FileList | null) => {
    if (!files) return;
    const incoming = Array.from(files).map((file) => ({ file }));
    setQueue((q) => {
      const names = new Set(q.map((x) => x.file.name + x.file.size));
      return [...q, ...incoming.filter((x) => !names.has(x.file.name + x.file.size))];
    });
  }, []);

  const removeAt = (i: number) => setQueue((q) => q.filter((_, idx) => idx !== i));
  const clearAll = () => { setQueue([]); setJob(null); };

  const poll = useCallback(async (jobId: string) => {
    for (;;) {
      const j = await api.ingestStatus(jobId);
      setJob(j);
      if (j.status === "done" || j.status === "error" || j.status === "not_found") return j;
      await new Promise((r) => setTimeout(r, 400));
    }
  }, []);

  const startUpload = async () => {
    if (queue.length === 0) { push("info", "Add at least one file first."); return; }
    setBusy(true); setJob(null);
    try {
      const { job_id } = await api.ingestStart(queue.map((q) => q.file), year, round, admission);
      const final = await poll(job_id);
      if (final.status === "done" && final.result) {
        const r = final.result;
        push("success", `Ingested ${r.records_added} records from ${queue.length} file(s) in ${r.processing_seconds}s.`);
        onRefresh();
      } else {
        push("error", final.error ?? "Ingestion failed.");
      }
    } catch (e: any) {
      push("error", e.message ?? "Upload failed");
    } finally {
      setBusy(false);
    }
  };

  const reports: FileReport[] = job?.result?.file_reports ?? [];
  const reportFor = (name: string, size: number) =>
    reports.find((r) => r.name === name);

  return (
    <div className="grid gap-5 md:grid-cols-3">
      <div className="card md:col-span-2 animate-fade-in">
        <div className="mb-3 flex items-center gap-2">
          <UploadCloud className="text-brand-600" size={20} />
          <h2 className="text-lg font-semibold">Admin Data Ingestion</h2>
        </div>
        <p className="mb-4 text-sm" style={{ color: "var(--muted)" }}>
          Upload unlimited CAP files together — Round 1/2/3, institute-wise cutoffs, seat matrix,
          previous-year cutoffs. PDF, XLSX & CSV (mixed). File type & admission type are auto-detected.
        </p>

        <div className="mb-4 grid grid-cols-3 gap-3">
          <div>
            <label className="label">Default Admission Type</label>
            <select className="input" value={admission} onChange={(e) => setAdmission(e.target.value)}>
              {ADMISSION_TYPES.map((a) => <option key={a}>{a}</option>)}
            </select>
          </div>
          <div>
            <label className="label">Default Year</label>
            <input className="input" value={year} onChange={(e) => setYear(e.target.value)} />
          </div>
          <div>
            <label className="label">Default Round</label>
            <select className="input" value={round} onChange={(e) => setRound(e.target.value)}>
              <option value="1">Round 1</option><option value="2">Round 2</option><option value="3">Round 3</option>
            </select>
          </div>
        </div>

        <div
          onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => { e.preventDefault(); setDrag(false); addFiles(e.dataTransfer.files); }}
          onClick={() => inputRef.current?.click()}
          className={`flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed p-8 text-center transition ${
            drag ? "border-brand-500 bg-brand-50/50" : "border-slate-300 dark:border-slate-700"
          }`}
        >
          <UploadCloud size={32} className={drag ? "text-brand-600" : "text-slate-400"} />
          <p className="mt-2 font-medium">Drag files here or click to browse</p>
          <p className="text-xs text-slate-400">PDF • XLSX • CSV — unlimited, mixed</p>
          <input ref={inputRef} type="file" className="hidden" multiple accept=".pdf,.xlsx,.xls,.csv"
            onChange={(e) => { addFiles(e.target.files); e.target.value = ""; }} />
        </div>

        {/* queued / uploaded file list */}
        {queue.length > 0 && (
          <div className="mt-4">
            <div className="mb-2 flex items-center justify-between">
              <span className="text-sm font-medium">{queue.length} file(s)</span>
              <button className="text-xs text-red-600 hover:underline" onClick={clearAll}>
                <Trash2 size={12} className="mr-1 inline" />Clear All
              </button>
            </div>
            <div className="space-y-2">
              {queue.map((q, i) => {
                const rep = reportFor(q.file.name, q.file.size);
                return (
                  <div key={q.file.name + i} className="flex items-center gap-3 rounded-lg border px-3 py-2 text-sm"
                    style={{ borderColor: "var(--border)" }}>
                    {q.file.name.endsWith(".pdf")
                      ? <FileText size={16} className="text-red-500 shrink-0" />
                      : <FileSpreadsheet size={16} className="text-green-600 shrink-0" />}
                    <div className="min-w-0 flex-1">
                      <div className="truncate font-medium">{q.file.name}</div>
                      <div className="text-xs" style={{ color: "var(--muted)" }}>
                        {(q.file.size / 1024).toFixed(1)} KB
                        {rep && <> · <span className="text-brand-600">{rep.file_type}</span> · {rep.admission_type} · {rep.records} records</>}
                      </div>
                    </div>
                    {rep
                      ? <StatusChip status={rep.status} />
                      : <span className="chip bg-slate-100 text-slate-500 dark:bg-slate-700 dark:text-slate-300">queued</span>}
                    <button onClick={() => removeAt(i)} className="text-slate-400 hover:text-red-500"><X size={14} /></button>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* progress */}
        {busy && job && (
          <div className="mt-4 animate-fade-in">
            <div className="mb-1 flex justify-between text-xs" style={{ color: "var(--muted)" }}>
              <span>{job.stage}…</span><span>{job.percent}%</span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700">
              <div className="h-2 rounded-full bg-brand-600 transition-all" style={{ width: `${job.percent}%` }} />
            </div>
            <div className="mt-2 flex gap-1 text-[10px]" style={{ color: "var(--muted)" }}>
              {STAGE_STEPS.map((s) => (
                <span key={s} className={`rounded px-1.5 py-0.5 ${job.stage === s ? "bg-brand-600 text-white" : "bg-slate-100 dark:bg-slate-800"}`}>{s}</span>
              ))}
            </div>
          </div>
        )}

        <div className="mt-4 flex gap-2">
          <button className="btn-primary flex-1" disabled={busy || queue.length === 0} onClick={startUpload}>
            {busy ? <><RefreshCw size={15} className="animate-spin" /> Processing…</> : <>Build Master Database</>}
          </button>
        </div>

        {job?.result && job.result.warnings.length > 0 && (
          <ul className="mt-3 list-disc rounded-lg bg-amber-50 px-5 py-3 text-xs text-amber-700 dark:bg-amber-900/30 dark:text-amber-100">
            {job.result.warnings.map((w, i) => <li key={i}>{w}</li>)}
          </ul>
        )}
      </div>

      <div className="card animate-fade-in">
        <div className="mb-3 flex items-center gap-2">
          <Database className="text-brand-600" size={20} />
          <h2 className="text-lg font-semibold">Master Database</h2>
        </div>
        <div className="space-y-3">
          <Stat label="Institutes" value={stats?.institutes ?? 0} />
          <Stat label="Branches" value={stats?.branches ?? 0} />
          <Stat label="Cutoff Records" value={stats?.cutoffs ?? 0} />
        </div>
        {stats?.admission_types && Object.keys(stats.admission_types).length > 0 && (
          <div className="mt-3 space-y-1">
            <div className="label">By Admission Type</div>
            {Object.entries(stats.admission_types).map(([k, v]) => (
              <div key={k} className="flex justify-between text-xs">
                <span style={{ color: "var(--muted)" }}>{k}</span><span className="font-semibold">{v.toLocaleString()}</span>
              </div>
            ))}
          </div>
        )}
        <p className="mt-3 text-xs" style={{ color: "var(--muted)" }}>Years: {stats?.years?.join(", ") || "—"}</p>
        <button className="btn-ghost mt-4 w-full text-red-600"
          onClick={async () => { if (confirm("Clear all cutoff data?")) { await api.clearData(); onRefresh(); push("info", "Database cleared."); } }}>
          <Trash2 size={15} /> Clear Database
        </button>
      </div>
    </div>
  );
}

function StatusChip({ status }: { status: string }) {
  const map: Record<string, string> = {
    done: "bg-green-100 text-green-700",
    warning: "bg-amber-100 text-amber-700",
    error: "bg-red-100 text-red-700",
  };
  return <span className={`chip ${map[status] ?? "bg-slate-100 text-slate-500"}`}>{status}</span>;
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-lg border p-3" style={{ borderColor: "var(--border)" }}>
      <div className="text-2xl font-bold text-brand-600">{value.toLocaleString()}</div>
      <div className="text-xs" style={{ color: "var(--muted)" }}>{label}</div>
    </div>
  );
}
