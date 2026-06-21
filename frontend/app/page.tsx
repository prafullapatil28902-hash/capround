"use client";
import { useEffect, useState } from "react";
import { Bug, Database, LayoutDashboard, Moon, ShieldCheck, Sun, Table2, UserCog } from "lucide-react";
import { api } from "@/lib/api";
import { useStore } from "@/lib/store";
import { Uploader } from "@/components/Uploader";
import { StudentForm } from "@/components/StudentForm";
import { Dashboard } from "@/components/Dashboard";
import { ResultsTable } from "@/components/ResultsTable";
import { AdminPanel } from "@/components/AdminPanel";
import { DebugPanel } from "@/components/DebugPanel";
import { ToastHost } from "@/components/Toast";
import { AuthModal } from "@/components/AuthModal";
import { ResetPasswordModal } from "@/components/ResetPasswordModal";
import { PremiumModal } from "@/components/PremiumModal";
import { useAuth, getToken } from "@/lib/authStore";
import { DEFAULT_PROFILE } from "@/lib/store";
import { useToast } from "@/components/Toast";
import { Crown, LogOut, MailWarning, UserCircle } from "lucide-react";
import type { Stats } from "@/lib/types";

const TABS = [
  { id: "ingest", label: "Data Ingestion", icon: Database },
  { id: "profile", label: "Student Profile", icon: UserCog },
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { id: "results", label: "Results", icon: Table2 },
  { id: "admin", label: "Admin", icon: ShieldCheck },
  { id: "debug", label: "Debug", icon: Bug },
] as const;

export default function Page() {
  const { tab, setTab, result, setProfile } = useStore();
  const { token, user, setUser, clear } = useAuth();
  const [stats, setStats] = useState<Stats | null>(null);
  const [dark, setDark] = useState(false);
  const [online, setOnline] = useState<boolean | null>(null);
  const [showAuth, setShowAuth] = useState(false);
  const [resetToken, setResetToken] = useState<string | null>(null);
  const [showPremium, setShowPremium] = useState(false);
  const push = useToast((s) => s.push);

  const refresh = () =>
    api.stats().then((s) => { setStats(s); setOnline(true); }).catch(() => setOnline(false));

  useEffect(() => { refresh(); }, []);
  useEffect(() => { setDark(document.documentElement.classList.contains("dark")); }, []);

  // Handle token-bearing links: /?verify=<token> (email verification) and
  // /?reset=<token> (password reset). Runs once on load, then strips the param.
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const verify = params.get("verify");
    const reset = params.get("reset");
    if (!verify && !reset) return;
    const clean = () => window.history.replaceState({}, "", window.location.pathname);
    if (verify) {
      api.verifyEmail(verify)
        .then(() => {
          push("success", "Email verified — Premium upgrades are now unlocked.");
          if (getToken()) api.me().then((r) => setUser(r.user)).catch(() => {});
        })
        .catch((e) => push("error", e.message ?? "Verification failed"))
        .finally(clean);
    }
    if (reset) { setResetToken(reset); clean(); }
  }, []);

  // restore session on load — resume where the user left off
  useEffect(() => {
    if (!token) return;
    api.me().then((r) => {
      setUser(r.user);
      if (r.profile) setProfile({ ...DEFAULT_PROFILE, ...r.profile });
    }).catch(() => clear());
  }, [token]);

  const doLogout = async () => { await api.logout(); clear(); };
  const doResend = async () => {
    try {
      const r = await api.resendVerification();
      if (r.status === "already_verified") { push("info", "Your email is already verified."); return; }
      if (r.dev_verify_link) { window.location.href = r.dev_verify_link; return; }
      push("success", "Verification email sent — check your inbox.");
    } catch (e: any) { push("error", e.message ?? "Could not resend"); }
  };
  const refreshUser = async () => { try { const r = await api.me(); setUser(r.user); } catch {} };
  const doDowngrade = async () => {
    try { await api.downgradePlan(); const r = await api.me(); setUser(r.user); push("info", "Switched to Free plan."); }
    catch (e: any) { push("error", e.message ?? "Failed"); }
  };
  const isPremium = user?.plan === "premium";

  const toggleTheme = () => {
    const root = document.documentElement;
    const next = !root.classList.contains("dark");
    root.classList.toggle("dark", next);
    localStorage.setItem("theme", next ? "dark" : "light");
    setDark(next);
  };

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-30 border-b backdrop-blur"
        style={{ borderColor: "var(--border)", background: "color-mix(in srgb, var(--bg) 85%, transparent)" }}>
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3">
          <div className="flex items-center gap-3">
            <div className="grid h-9 w-9 place-items-center rounded-lg bg-brand-600 font-bold text-white">CAP</div>
            <div>
              <h1 className="text-base font-bold leading-tight">CAP Admission Intelligence Platform</h1>
              <p className="text-xs" style={{ color: "var(--muted)" }}>
                Maharashtra cutoff analytics & college recommendation engine
              </p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <span className={`chip ${online ? "bg-green-100 text-green-700" : "bg-red-100 text-red-700"}`}>
              {online === null ? "…" : online ? "API Online" : "API Offline"}
            </span>
            {user ? (
              <div className="flex items-center gap-2">
                <span className={`chip ${isPremium ? "bg-amber-100 text-amber-700" : "bg-slate-100 text-slate-600"}`}>
                  {isPremium ? <><Crown size={11} className="mr-1 inline" />Premium</> : "Free"}
                </span>
                {isPremium
                  ? <button className="btn-ghost !py-1.5 text-xs" onClick={doDowngrade}>Switch to Free</button>
                  : <button className="btn-primary !py-1.5" onClick={() => setShowPremium(true)}><Crown size={14} /> Upgrade</button>}
                <span className="hidden items-center gap-1.5 text-sm font-medium md:flex">
                  <UserCircle size={16} className="text-brand-600" />{user.name || user.email}
                </span>
                <button className="btn-ghost" onClick={doLogout}><LogOut size={15} /> Logout</button>
              </div>
            ) : (
              <button className="btn-primary !py-1.5" onClick={() => setShowAuth(true)}>
                <UserCircle size={16} /> Sign In
              </button>
            )}
            <button className="btn-ghost !px-2.5" onClick={toggleTheme}>
              {dark ? <Sun size={16} /> : <Moon size={16} />}
            </button>
          </div>
        </div>
        <nav className="mx-auto flex max-w-7xl gap-1 px-4">
          {TABS.map(({ id, label, icon: Icon }) => {
            const active = tab === id;
            const disabled = (id === "dashboard" || id === "results") && !result;
            return (
              <button key={id} disabled={disabled} onClick={() => setTab(id as any)}
                className={`flex items-center gap-2 border-b-2 px-3 py-2.5 text-sm font-medium transition disabled:opacity-40 ${
                  active ? "border-brand-600 text-brand-600" : "border-transparent hover:text-brand-600"
                }`}>
                <Icon size={15} /> {label}
              </button>
            );
          })}
        </nav>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-6">
        {online === false && (
          <div className="mb-5 rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-800 dark:bg-amber-900/30 dark:text-amber-100">
            Cannot reach the backend API. Start it with{" "}
            <code className="font-mono">uvicorn main:app --reload</code> in <code>backend/</code>.
          </div>
        )}
        {user && user.email_verified === false && (
          <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-800 dark:bg-amber-900/30 dark:text-amber-100">
            <span className="flex items-center gap-2">
              <MailWarning size={16} />
              Your email isn't verified yet. Verify it to unlock Premium upgrades.
            </span>
            <button className="btn-ghost !py-1 text-xs" onClick={doResend}>Resend verification</button>
          </div>
        )}
        {tab === "ingest" && <Uploader stats={stats} onRefresh={refresh} />}
        {tab === "profile" && <StudentForm stats={stats} />}
        {tab === "dashboard" && (result ? <Dashboard data={result} /> : <Empty />)}
        {tab === "results" && (result ? <ResultsTable rows={result.matches} /> : <Empty />)}
        {tab === "admin" && <AdminPanel />}
        {tab === "debug" && <DebugPanel />}
      </main>
      {showAuth && <AuthModal onClose={() => setShowAuth(false)} />}
      {resetToken && <ResetPasswordModal token={resetToken} onClose={() => setResetToken(null)} />}
      {showPremium && <PremiumModal onClose={() => { setShowPremium(false); refreshUser(); }} onActivated={refreshUser} />}
      <ToastHost />
    </div>
  );
}

function Empty() {
  return (
    <div className="card grid place-items-center py-20 text-center">
      <p className="text-lg font-medium">No analysis yet</p>
      <p className="text-sm" style={{ color: "var(--muted)" }}>
        Fill in the Student Profile and click Analyze to generate recommendations.
      </p>
    </div>
  );
}
