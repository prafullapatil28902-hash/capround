"use client";
import { useEffect, useState } from "react";
import {
  AlertTriangle, Check, CheckCircle2, Database, FileStack, HeartPulse, Image as ImageIcon,
  IndianRupee, RefreshCw, Table2, X, XCircle,
} from "lucide-react";
import { api } from "@/lib/api";
import { useToast } from "./Toast";

export function AdminPanel() {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [rebuilding, setRebuilding] = useState(false);
  const push = useToast((s) => s.push);

  const load = () => { setLoading(true); api.adminOverview().then(setData).catch((e) => push("error", e.message)).finally(() => setLoading(false)); };
  useEffect(() => { load(); }, []);

  const rebuild = async () => {
    if (!confirm("Rebuild derived data? Re-normalizes locations + runs integrity checks (non-destructive).")) return;
    setRebuilding(true);
    try {
      const r = await api.adminRebuild();
      push("success", `Rebuild done — ${r.locations_renormalized} locations re-normalized, integrity: ${r.integrity}.`);
      load();
    } catch (e: any) { push("error", e.message ?? "Rebuild failed"); }
    finally { setRebuilding(false); }
  };

  if (!data) return <div className="card h-40 animate-pulse" />;
  const st = data.statistics;

  return (
    <div className="space-y-5 animate-fade-in">
      {/* header + actions */}
      <div className="card flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Database className="text-brand-600" size={20} />
          <h2 className="text-lg font-semibold">Admin · Dataset Management</h2>
        </div>
        <div className="flex gap-2">
          <button className="btn-ghost" onClick={load}><RefreshCw size={15} className={loading ? "animate-spin" : ""} /> Refresh</button>
          <button className="btn-primary" disabled={rebuilding} onClick={rebuild}>
            <RefreshCw size={15} className={rebuilding ? "animate-spin" : ""} /> {rebuilding ? "Rebuilding…" : "Rebuild Dataset"}
          </button>
        </div>
      </div>

      {/* manual payment review queue */}
      <PaymentsSection />

      {/* statistics */}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <Stat label="Cutoff Records" value={st.cutoffs} />
        <Stat label="Institutes" value={st.institutes} />
        <Stat label="Branches" value={st.branches} />
        <Stat label="Admission Types" value={st.admission_types} />
        <Stat label="Academic Years" value={st.academic_years.length} sub={st.academic_years.join(", ")} />
      </div>

      {/* dataset dashboard */}
      <Section icon={<Table2 size={18} />} title="Datasets">
        <Tbl head={["Admission Type", "Academic Year", "CAP Round", "Rows", "Colleges", "Branches", "Source Files", "Upload Date"]}>
          {data.datasets.map((d: any, i: number) => (
            <tr key={i} className="border-t" style={{ borderColor: "var(--border)" }}>
              <Td>{d.admission_label}</Td><Td>{d.academic_year}</Td><Td>CAP Round {d.round}</Td>
              <Td><b>{d.rows.toLocaleString()}</b></Td><Td>{d.colleges}</Td><Td>{d.branches}</Td>
              <Td>{d.source_files.length ? d.source_files.join(", ") : <span className="text-slate-400">—</span>}</Td>
              <Td>{d.upload_date ? d.upload_date.slice(0, 16) : <span className="text-slate-400">—</span>}</Td>
            </tr>
          ))}
        </Tbl>
        <div className="mt-2 text-xs" style={{ color: "var(--muted)" }}>
          By admission type: {Object.entries(st.by_admission_type).map(([k, v]: any) => `${k}: ${v.toLocaleString()}`).join(" · ")}
        </div>
      </Section>

      {/* health checks */}
      <Section icon={<HeartPulse size={18} />} title="Dataset Health Checks">
        <div className="grid gap-2 md:grid-cols-2">
          {data.health.map((h: any, i: number) => (
            <div key={i} className="flex items-start gap-2 rounded-lg border px-3 py-2 text-sm" style={{ borderColor: "var(--border)" }}>
              {h.status === "ok" ? <CheckCircle2 size={16} className="mt-0.5 text-green-600" />
                : h.status === "warn" ? <AlertTriangle size={16} className="mt-0.5 text-amber-500" />
                : <XCircle size={16} className="mt-0.5 text-red-600" />}
              <div><div className="font-medium">{h.name}</div><div className="text-xs" style={{ color: "var(--muted)" }}>{h.detail}</div></div>
            </div>
          ))}
        </div>
      </Section>

      {/* ingestion history */}
      <Section icon={<FileStack size={18} />} title="Ingestion History">
        {data.ingestion_history.length === 0 ? <Empty>No ingestion records yet.</Empty> : (
          <Tbl head={["File", "Admission Type", "Year", "Rounds", "Added", "Skipped", "Flagged", "Status", "Uploaded"]}>
            {data.ingestion_history.map((f: any, i: number) => (
              <tr key={i} className="border-t" style={{ borderColor: "var(--border)" }}>
                <Td>{f.filename}</Td><Td>{f.admission_type}</Td><Td>{f.academic_year}</Td>
                <Td>{(f.detected_rounds_list || []).join(", ")}</Td>
                <Td>{f.rows_added}</Td><Td>{f.rows_skipped}</Td><Td>{f.rows_flagged}</Td>
                <Td><span className="chip bg-green-100 text-green-700">{f.status}</span></Td>
                <Td>{(f.uploaded_at || "").slice(0, 16)}</Td>
              </tr>
            ))}
          </Tbl>
        )}
      </Section>

      {/* review queue */}
      <Section icon={<AlertTriangle size={18} />} title={`Review Queue (${data.review.count})`}>
        {data.review.count === 0 ? (
          <Empty>No rows awaiting manual review — all ingested rows were unambiguous.</Empty>
        ) : (
          <Tbl head={["#", "Source File", "Reason", "Status", "Created"]}>
            {data.review.rows.map((r: any) => (
              <tr key={r.id} className="border-t" style={{ borderColor: "var(--border)" }}>
                <Td>{r.id}</Td><Td>{r.source_file_id}</Td><Td>{r.reason}</Td><Td>{r.status}</Td><Td>{(r.created_at || "").slice(0, 16)}</Td>
              </tr>
            ))}
          </Tbl>
        )}
      </Section>
    </div>
  );
}

function PaymentsSection() {
  const [data, setData] = useState<any>(null);
  const [days, setDays] = useState<Record<number, string>>({});
  const [busy, setBusy] = useState<number | null>(null);
  const push = useToast((s) => s.push);

  const load = () => api.adminPayments().then(setData).catch((e) => push("error", e.message));
  useEffect(() => { load(); }, []);

  const approve = async (p: any) => {
    setBusy(p.id);
    try {
      const d = parseInt(days[p.id] || "", 10);
      const r = await api.approvePayment(p.id, Number.isFinite(d) ? d : undefined);
      push("success", `Approved — ${p.user_email} is Premium until ${(r.plan?.plan_expires_at || "").slice(0, 10)}.`);
      load();
    } catch (e: any) { push("error", e.message ?? "Approve failed"); }
    finally { setBusy(null); }
  };

  const reject = async (p: any) => {
    const reason = window.prompt(`Reject payment from ${p.user_email}?\nReason (shown to the user):`, "");
    if (reason === null) return;
    if (!reason.trim()) { push("error", "A reason is required to reject."); return; }
    setBusy(p.id);
    try {
      await api.rejectPayment(p.id, reason.trim());
      push("info", "Payment rejected.");
      load();
    } catch (e: any) { push("error", e.message ?? "Reject failed"); }
    finally { setBusy(null); }
  };

  const viewShot = async (id: number) => {
    try { window.open(await api.paymentScreenshotUrl(id), "_blank"); }
    catch { push("error", "No screenshot attached."); }
  };

  if (!data) return <div className="card h-24 animate-pulse" />;
  const c = data.counts || {};
  const rows = data.requests || [];

  return (
    <Section icon={<IndianRupee size={18} />}
      title={`Payment Review Queue — ${c.pending || 0} pending · ${c.approved || 0} approved · ${c.rejected || 0} rejected`}>
      {rows.length === 0 ? (
        <Empty>No payment submissions yet.</Empty>
      ) : (
        <Tbl head={["#", "User", "Amount", "UTR", "Screenshot", "Status", "Submitted", "Action"]}>
          {rows.map((p: any) => (
            <tr key={p.id} className="border-t align-top" style={{ borderColor: "var(--border)" }}>
              <Td>{p.id}</Td>
              <Td><div className="font-medium">{p.user_name || "—"}</div><div className="text-xs" style={{ color: "var(--muted)" }}>{p.user_email}</div></Td>
              <Td>₹{p.amount}</Td>
              <Td><span className="font-mono text-xs">{p.utr}</span></Td>
              <Td>{p.screenshot_path
                ? <button className="inline-flex items-center gap-1 text-brand-600 hover:underline" onClick={() => viewShot(p.id)}><ImageIcon size={13} /> View</button>
                : <span className="text-slate-400">—</span>}</Td>
              <Td><StatusChip status={p.status} /></Td>
              <Td>{(p.created_at || "").slice(0, 16)}</Td>
              <Td>
                {p.status === "pending" ? (
                  <div className="flex items-center gap-1.5">
                    <input value={days[p.id] ?? "30"} onChange={(e) => setDays({ ...days, [p.id]: e.target.value })}
                      className="input !w-14 !py-1 text-center text-xs" title="Premium days" />
                    <button disabled={busy === p.id} className="btn-primary !py-1 !px-2 text-xs" onClick={() => approve(p)}><Check size={13} /> Approve</button>
                    <button disabled={busy === p.id} className="btn-ghost !py-1 !px-2 text-xs" onClick={() => reject(p)}><X size={13} /> Reject</button>
                  </div>
                ) : (
                  <span className="text-xs" style={{ color: "var(--muted)" }}>
                    {p.status === "approved" ? `+${p.premium_days}d` : (p.review_note || "")}
                  </span>
                )}
              </Td>
            </tr>
          ))}
        </Tbl>
      )}
    </Section>
  );
}

function StatusChip({ status }: { status: string }) {
  const map: Record<string, string> = {
    pending: "bg-amber-100 text-amber-700", approved: "bg-green-100 text-green-700",
    rejected: "bg-red-100 text-red-700",
  };
  return <span className={`chip ${map[status] || "bg-slate-100 text-slate-600"}`}>{status}</span>;
}

function Stat({ label, value, sub }: { label: string; value: number; sub?: string }) {
  return (
    <div className="card !p-3">
      <div className="text-2xl font-bold text-brand-600">{Number(value).toLocaleString()}</div>
      <div className="text-xs" style={{ color: "var(--muted)" }}>{label}</div>
      {sub && <div className="mt-0.5 text-[11px]" style={{ color: "var(--muted)" }}>{sub}</div>}
    </div>
  );
}
function Section({ icon, title, children }: { icon: React.ReactNode; title: string; children: React.ReactNode }) {
  return (
    <div className="card">
      <div className="mb-3 flex items-center gap-2"><span className="text-brand-600">{icon}</span><h3 className="font-semibold">{title}</h3></div>
      {children}
    </div>
  );
}
function Tbl({ head, children }: { head: string[]; children: React.ReactNode }) {
  return (
    <div className="overflow-x-auto rounded-lg border" style={{ borderColor: "var(--border)" }}>
      <table className="w-full text-sm">
        <thead className="bg-slate-50 dark:bg-slate-800/60">
          <tr>{head.map((h) => <th key={h} className="px-3 py-2 text-left font-semibold whitespace-nowrap">{h}</th>)}</tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}
function Td({ children }: { children: React.ReactNode }) {
  return <td className="px-3 py-1.5 whitespace-nowrap">{children}</td>;
}
function Empty({ children }: { children: React.ReactNode }) {
  return <div className="rounded-lg border border-dashed px-4 py-6 text-center text-sm text-slate-400" style={{ borderColor: "var(--border)" }}>{children}</div>;
}
