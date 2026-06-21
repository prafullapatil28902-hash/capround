"use client";
import { useState } from "react";
import { KeyRound, LogIn, MailCheck, UserPlus, X } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/authStore";
import { useStore, DEFAULT_PROFILE } from "@/lib/store";
import { useToast } from "./Toast";

type Mode = "login" | "register" | "forgot";
interface Notice { title: string; body: string; devLink?: string | null; devLabel?: string }

export function AuthModal({ onClose }: { onClose: () => void }) {
  const [mode, setMode] = useState<Mode>("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Notice | null>(null);
  const setAuth = useAuth((s) => s.setAuth);
  const setProfile = useStore((s) => s.setProfile);
  const push = useToast((s) => s.push);

  const submit = async () => {
    if (mode === "forgot") return submitForgot();
    if (!email || !password) { push("error", "Email and password are required."); return; }
    setBusy(true);
    try {
      if (mode === "register") {
        const r = await api.register(email, password, name);
        setAuth(r.token, r.user);
        setNotice({
          title: "Account created — you're signed in",
          body: `We sent a verification link to ${email}. Verify your email to unlock Premium upgrades.`,
          devLink: r.dev_verify_link, devLabel: "Open verification link",
        });
      } else {
        const r = await api.login(email, password);
        setAuth(r.token, r.user);
        if (r.profile) {
          setProfile({ ...DEFAULT_PROFILE, ...r.profile });
          push("success", `Welcome back, ${r.user.name || r.user.email}! Your profile was restored.`);
        } else {
          push("success", "Signed in.");
        }
        onClose();
      }
    } catch (e: any) {
      push("error", e.message ?? "Authentication failed");
    } finally {
      setBusy(false);
    }
  };

  const submitForgot = async () => {
    if (!email) { push("error", "Enter your account email."); return; }
    setBusy(true);
    try {
      const r = await api.requestPasswordReset(email);
      setNotice({
        title: "Check your email",
        body: r.message || "If an account exists for that email, a reset link has been sent.",
        devLink: r.dev_reset_link, devLabel: "Open reset link",
      });
    } catch (e: any) {
      push("error", e.message ?? "Request failed");
    } finally {
      setBusy(false);
    }
  };

  const title = notice ? notice.title
    : mode === "login" ? "Sign In" : mode === "register" ? "Create Account" : "Reset Password";

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onClick={onClose}>
      <div className="card w-full max-w-sm animate-fade-in" onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-semibold">{title}</h2>
          <button onClick={onClose} className="text-slate-400 hover:text-slate-600"><X size={18} /></button>
        </div>

        {notice ? (
          <div className="space-y-4">
            <div className="flex items-start gap-3 rounded-lg bg-green-50 p-3 text-sm text-green-800 dark:bg-green-900/30 dark:text-green-100">
              <MailCheck size={18} className="mt-0.5 shrink-0" />
              <p>{notice.body}</p>
            </div>
            {notice.devLink && (
              <div className="rounded-lg border border-dashed p-3 text-xs" style={{ borderColor: "var(--border)" }}>
                <p className="mb-2 font-medium" style={{ color: "var(--muted)" }}>
                  Dev mode (no email server): use this link directly.
                </p>
                <a href={notice.devLink} className="btn-primary w-full justify-center !py-1.5 text-xs">
                  {notice.devLabel}
                </a>
              </div>
            )}
            <button className="btn-ghost w-full justify-center" onClick={onClose}>Done</button>
          </div>
        ) : (
          <>
            {mode !== "forgot" && (
              <div className="mb-4 flex rounded-lg border p-1 text-sm" style={{ borderColor: "var(--border)" }}>
                {(["login", "register"] as const).map((m) => (
                  <button key={m} onClick={() => setMode(m)}
                    className={`flex-1 rounded-md py-1.5 font-medium ${mode === m ? "bg-brand-600 text-white" : ""}`}>
                    {m === "login" ? "Sign In" : "Register"}
                  </button>
                ))}
              </div>
            )}

            <div className="space-y-3">
              {mode === "register" && (
                <div><label className="label">Name</label>
                  <input className="input" value={name} onChange={(e) => setName(e.target.value)} placeholder="Your name" /></div>
              )}
              <div><label className="label">Email</label>
                <input className="input" type="email" value={email} onChange={(e) => setEmail(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && submit()} placeholder="you@example.com" /></div>
              {mode !== "forgot" && (
                <div><label className="label">Password {mode === "register" && <span className="text-slate-400">(min 6 chars)</span>}</label>
                  <input className="input" type="password" value={password} onChange={(e) => setPassword(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && submit()} placeholder="••••••••" /></div>
              )}
            </div>

            <button className="btn-primary mt-5 w-full" disabled={busy} onClick={submit}>
              {mode === "login" ? <LogIn size={16} /> : mode === "register" ? <UserPlus size={16} /> : <KeyRound size={16} />}
              {busy ? "Please wait…" : mode === "login" ? "Sign In" : mode === "register" ? "Create Account" : "Send reset link"}
            </button>

            <div className="mt-3 text-center text-xs" style={{ color: "var(--muted)" }}>
              {mode === "login" && (
                <button className="hover:text-brand-600" onClick={() => setMode("forgot")}>Forgot your password?</button>
              )}
              {mode === "forgot" && (
                <button className="hover:text-brand-600" onClick={() => setMode("login")}>← Back to sign in</button>
              )}
              {mode === "register" && <span>Your password is hashed (PBKDF2) and never stored in plain text.</span>}
            </div>
          </>
        )}
      </div>
    </div>
  );
}
