"use client";
import { useState } from "react";
import { CheckCircle2, KeyRound, X } from "lucide-react";
import { api } from "@/lib/api";
import { useToast } from "./Toast";

/** Shown when the page is opened via a password-reset link (?reset=<token>). */
export function ResetPasswordModal({ token, onClose }: { token: string; onClose: () => void }) {
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const push = useToast((s) => s.push);

  const submit = async () => {
    if (password.length < 6) { push("error", "Password must be at least 6 characters."); return; }
    if (password !== confirm) { push("error", "Passwords do not match."); return; }
    setBusy(true);
    try {
      await api.resetPassword(token, password);
      setDone(true);
    } catch (e: any) {
      push("error", e.message ?? "Reset failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onClick={onClose}>
      <div className="card w-full max-w-sm animate-fade-in" onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-semibold">{done ? "Password updated" : "Choose a new password"}</h2>
          <button onClick={onClose} className="text-slate-400 hover:text-slate-600"><X size={18} /></button>
        </div>

        {done ? (
          <div className="space-y-4">
            <div className="flex items-start gap-3 rounded-lg bg-green-50 p-3 text-sm text-green-800 dark:bg-green-900/30 dark:text-green-100">
              <CheckCircle2 size={18} className="mt-0.5 shrink-0" />
              <p>Your password has been changed and all previous sessions were signed out. Sign in with your new password.</p>
            </div>
            <button className="btn-primary w-full justify-center" onClick={onClose}>Sign in</button>
          </div>
        ) : (
          <>
            <div className="space-y-3">
              <div><label className="label">New password <span className="text-slate-400">(min 6 chars)</span></label>
                <input className="input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="••••••••" /></div>
              <div><label className="label">Confirm password</label>
                <input className="input" type="password" value={confirm} onChange={(e) => setConfirm(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && submit()} placeholder="••••••••" /></div>
            </div>
            <button className="btn-primary mt-5 w-full" disabled={busy} onClick={submit}>
              <KeyRound size={16} />{busy ? "Please wait…" : "Update password"}
            </button>
          </>
        )}
      </div>
    </div>
  );
}
