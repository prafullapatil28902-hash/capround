"use client";
import { useEffect, useRef, useState } from "react";
import { BadgeCheck, Clock, Copy, Crown, Upload, X, XCircle } from "lucide-react";
import { api } from "@/lib/api";
import { useToast } from "./Toast";

/** Premium upgrade page — manual Google Pay / UPI payment + UTR submission. */
export function PremiumModal({ onClose, onActivated }: { onClose: () => void; onActivated?: () => void }) {
  const [info, setInfo] = useState<any>(null);
  const [utr, setUtr] = useState("");
  const [note, setNote] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const push = useToast((s) => s.push);

  const load = () => api.paymentInfo().then(setInfo).catch((e) => push("error", e.message));
  useEffect(() => { load(); }, []);

  const latest = info?.latest_request;
  const pending = latest && latest.status === "pending";
  const rejected = latest && latest.status === "rejected";

  const submit = async () => {
    if (!utr.trim()) { push("error", "Enter the UTR / transaction reference number."); return; }
    setBusy(true);
    try {
      await api.submitPayment(utr.trim(), note.trim(), file);
      push("success", "Payment submitted — an admin will verify it shortly.");
      setUtr(""); setNote(""); setFile(null);
      await load();
    } catch (e: any) { push("error", e.message ?? "Submission failed"); }
    finally { setBusy(false); }
  };

  const copyUpi = () => {
    navigator.clipboard?.writeText(info.upi_id);
    push("info", "UPI ID copied.");
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onClick={onClose}>
      <div className="card max-h-[90vh] w-full max-w-lg overflow-y-auto animate-fade-in" onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-center justify-between">
          <h2 className="flex items-center gap-2 text-lg font-semibold">
            <Crown size={18} className="text-amber-500" /> Upgrade to Premium
          </h2>
          <button onClick={onClose} className="text-slate-400 hover:text-slate-600"><X size={18} /></button>
        </div>

        {!info ? (
          <div className="h-48 animate-pulse rounded-lg bg-slate-100 dark:bg-slate-800" />
        ) : pending ? (
          <StatusPanel icon={<Clock className="text-amber-500" size={20} />} tone="amber"
            title="Payment under review"
            body={`We received your payment (UTR ${latest.utr}). An admin will verify it and activate Premium for ${latest.premium_days} days — usually within a few hours.`} />
        ) : (
          <>
            {rejected && (
              <StatusPanel icon={<XCircle className="text-red-500" size={20} />} tone="red"
                title="Previous submission was rejected"
                body={latest.review_note || "Please re-check the UTR and screenshot, then submit again."} />
            )}

            {/* what you get */}
            <div className="mb-4 rounded-lg border p-3 text-sm" style={{ borderColor: "var(--border)" }}>
              <div className="mb-1 flex items-baseline justify-between">
                <span className="font-semibold">Premium</span>
                <span className="text-xl font-bold text-brand-600">₹{info.amount}<span className="text-xs font-normal text-slate-400"> / {info.premium_days} days</span></span>
              </div>
              <ul className="grid gap-1 text-xs" style={{ color: "var(--muted)" }}>
                <li className="flex items-center gap-1.5"><BadgeCheck size={13} className="text-green-600" /> All college matches (no top-10 limit)</li>
                <li className="flex items-center gap-1.5"><BadgeCheck size={13} className="text-green-600" /> Historical cutoffs by round</li>
                <li className="flex items-center gap-1.5"><BadgeCheck size={13} className="text-green-600" /> PDF & Excel report exports</li>
              </ul>
            </div>

            {/* QR + UPI details */}
            <div className="mb-4 flex flex-col items-center gap-3 rounded-lg border p-4 sm:flex-row sm:items-center" style={{ borderColor: "var(--border)" }}>
              <img src={info.qr_url} alt="Google Pay UPI QR" width={150} height={150}
                className="rounded-lg border bg-white p-1" style={{ borderColor: "var(--border)" }} />
              <div className="text-center text-sm sm:text-left">
                <p className="text-xs" style={{ color: "var(--muted)" }}>Scan with Google Pay / any UPI app</p>
                <p className="mt-1 font-medium">{info.payee_name}</p>
                <button onClick={copyUpi} className="mt-1 inline-flex items-center gap-1.5 rounded-md bg-slate-100 px-2 py-1 font-mono text-xs hover:bg-slate-200 dark:bg-slate-800">
                  {info.upi_id} <Copy size={12} />
                </button>
                <p className="mt-1 text-base font-bold text-brand-600">Pay ₹{info.amount}</p>
              </div>
            </div>

            {/* instructions */}
            <ol className="mb-4 list-decimal space-y-1 rounded-lg bg-slate-50 p-3 pl-7 text-xs dark:bg-slate-800/50" style={{ color: "var(--muted)" }}>
              {info.instructions.map((s: string, i: number) => <li key={i}>{s}</li>)}
            </ol>

            {/* submission form */}
            <div className="space-y-3">
              <div><label className="label">UTR / Transaction reference *</label>
                <input className="input" value={utr} onChange={(e) => setUtr(e.target.value)} placeholder="e.g. 412345678901" /></div>
              <div><label className="label">Note <span className="text-slate-400">(optional)</span></label>
                <input className="input" value={note} onChange={(e) => setNote(e.target.value)} placeholder="Anything we should know" /></div>
              <div>
                <label className="label">Payment screenshot <span className="text-slate-400">(optional, PNG/JPG)</span></label>
                <input ref={fileRef} type="file" accept="image/png,image/jpeg,image/webp" className="hidden"
                  onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
                <button type="button" onClick={() => fileRef.current?.click()}
                  className="flex w-full items-center gap-2 rounded-lg border border-dashed px-3 py-2 text-sm hover:bg-slate-50 dark:hover:bg-slate-800" style={{ borderColor: "var(--border)" }}>
                  <Upload size={15} /> {file ? file.name : "Attach screenshot"}
                </button>
              </div>
            </div>

            <button className="btn-primary mt-5 w-full justify-center" disabled={busy} onClick={submit}>
              {busy ? "Submitting…" : "I've paid — submit for review"}
            </button>
            <p className="mt-2 text-center text-[11px]" style={{ color: "var(--muted)" }}>
              Payments are verified manually. Premium activates after an admin approves your submission.
            </p>
          </>
        )}

        {(pending || rejected) && (
          <button className="btn-ghost mt-4 w-full justify-center" onClick={onClose}>Close</button>
        )}
      </div>
    </div>
  );
}

function StatusPanel({ icon, title, body, tone }: { icon: React.ReactNode; title: string; body: string; tone: "amber" | "red" }) {
  const cls = tone === "amber"
    ? "bg-amber-50 text-amber-800 dark:bg-amber-900/30 dark:text-amber-100"
    : "bg-red-50 text-red-800 dark:bg-red-900/30 dark:text-red-100";
  return (
    <div className={`mb-4 flex items-start gap-3 rounded-lg p-3 text-sm ${cls}`}>
      {icon}
      <div><div className="font-semibold">{title}</div><div className="text-xs">{body}</div></div>
    </div>
  );
}
