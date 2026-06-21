import type { AnalyzeResponse, Eligibility, IngestJob, IngestionSummary, Stats, StudentProfile } from "./types";
import { getToken } from "./authStore";

const BASE = ""; // same-origin; next.config rewrites /api/* to the FastAPI backend

function authHeaders(): Record<string, string> {
  const t = getToken();
  return t ? { Authorization: `Bearer ${t}` } : {};
}

async function jsonPost<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`${path} failed: ${res.status}`);
  return res.json();
}

export const api = {
  async stats(): Promise<Stats> {
    const res = await fetch(`${BASE}/api/stats`);
    if (!res.ok) throw new Error("stats failed");
    return res.json();
  },

  async ingestStart(files: File[], year: string, round: string, admissionType: string): Promise<{ job_id: string }> {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    fd.append("default_year", year);
    fd.append("default_round", round);
    fd.append("admission_type", admissionType);
    const res = await fetch(`${BASE}/api/ingest/start`, { method: "POST", headers: authHeaders(), body: fd });
    if (!res.ok) throw new Error(`ingest failed: ${res.status}`);
    return res.json();
  },

  async ingestStatus(jobId: string): Promise<IngestJob> {
    const res = await fetch(`${BASE}/api/ingest/status/${jobId}`, { headers: authHeaders() });
    if (!res.ok) throw new Error(`status failed: ${res.status}`);
    return res.json();
  },

  analyze(profile: StudentProfile): Promise<AnalyzeResponse> {
    return jsonPost<AnalyzeResponse>("/api/analyze", profile);
  },

  eligibility(profile: StudentProfile): Promise<{ eligibility: Eligibility | null }> {
    return jsonPost("/api/eligibility", profile);
  },

  async debug(): Promise<any> {
    const res = await fetch(`${BASE}/api/debug`, { headers: authHeaders() });
    if (!res.ok) throw new Error("debug failed");
    return res.json();
  },

  async adminOverview(): Promise<any> {
    const res = await fetch(`${BASE}/api/admin/overview`, { headers: authHeaders() });
    if (!res.ok) throw new Error("admin overview failed");
    return res.json();
  },

  async adminRebuild(): Promise<any> {
    const res = await fetch(`${BASE}/api/admin/rebuild`, { method: "POST", headers: authHeaders() });
    if (!res.ok) throw new Error("rebuild failed");
    return res.json();
  },

  // ---- auth ----
  async register(email: string, password: string, name: string): Promise<any> {
    const res = await fetch(`${BASE}/api/auth/register`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password, name }),
    });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || "Registration failed");
    return res.json();
  },
  async login(email: string, password: string): Promise<any> {
    const res = await fetch(`${BASE}/api/auth/login`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || "Login failed");
    return res.json();
  },
  async logout(): Promise<void> {
    await fetch(`${BASE}/api/auth/logout`, { method: "POST", headers: authHeaders() });
  },

  // ---- email verification + password recovery ----
  async verifyEmail(token: string): Promise<any> {
    const res = await fetch(`${BASE}/api/auth/verify-email`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token }),
    });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || "Verification failed");
    return res.json();
  },
  async resendVerification(): Promise<any> {
    const res = await fetch(`${BASE}/api/auth/resend-verification`, {
      method: "POST", headers: authHeaders(),
    });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || "Could not resend");
    return res.json();
  },
  async requestPasswordReset(email: string): Promise<any> {
    const res = await fetch(`${BASE}/api/auth/request-password-reset`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email }),
    });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || "Request failed");
    return res.json();
  },
  async resetPassword(token: string, newPassword: string): Promise<any> {
    const res = await fetch(`${BASE}/api/auth/reset-password`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token, new_password: newPassword }),
    });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || "Reset failed");
    return res.json();
  },
  async me(): Promise<any> {
    const res = await fetch(`${BASE}/api/auth/me`, { headers: authHeaders() });
    if (!res.ok) throw new Error("not authenticated");
    return res.json();
  },
  async planStatus(): Promise<any> {
    const res = await fetch(`${BASE}/api/plan`, { headers: authHeaders() });
    if (!res.ok) throw new Error("plan status failed");
    return res.json();
  },
  async upgradePlan(): Promise<any> {
    const res = await fetch(`${BASE}/api/plan/upgrade`, { method: "POST", headers: authHeaders() });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || "Upgrade failed");
    return res.json();
  },
  async downgradePlan(): Promise<any> {
    const res = await fetch(`${BASE}/api/plan/downgrade`, { method: "POST", headers: authHeaders() });
    if (!res.ok) throw new Error("downgrade failed");
    return res.json();
  },

  // ---- manual payment workflow (Google Pay / UPI) ----
  async paymentInfo(): Promise<any> {
    const res = await fetch(`${BASE}/api/payment/info`, { headers: authHeaders() });
    if (!res.ok) throw new Error("Could not load payment info");
    return res.json();
  },
  async submitPayment(utr: string, note: string, file: File | null): Promise<any> {
    const fd = new FormData();
    fd.append("utr", utr);
    fd.append("note", note);
    if (file) fd.append("screenshot", file);
    const res = await fetch(`${BASE}/api/payment/submit`, { method: "POST", headers: authHeaders(), body: fd });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || "Submission failed");
    return res.json();
  },
  async adminPayments(status?: string): Promise<any> {
    const q = status ? `?status=${status}` : "";
    const res = await fetch(`${BASE}/api/admin/payments${q}`, { headers: authHeaders() });
    if (!res.ok) throw new Error("Could not load payments");
    return res.json();
  },
  async paymentScreenshotUrl(id: number): Promise<string> {
    const res = await fetch(`${BASE}/api/admin/payments/${id}/screenshot`, { headers: authHeaders() });
    if (!res.ok) throw new Error("No screenshot");
    return URL.createObjectURL(await res.blob());
  },
  async approvePayment(id: number, premiumDays?: number, note?: string): Promise<any> {
    const res = await fetch(`${BASE}/api/admin/payments/${id}/approve`, {
      method: "POST", headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify({ premium_days: premiumDays ?? null, note: note ?? null }),
    });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || "Approve failed");
    return res.json();
  },
  async rejectPayment(id: number, reason: string): Promise<any> {
    const res = await fetch(`${BASE}/api/admin/payments/${id}/reject`, {
      method: "POST", headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify({ reason }),
    });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || "Reject failed");
    return res.json();
  },

  async saveProfile(profile: StudentProfile): Promise<any> {
    const res = await fetch(`${BASE}/api/profile/save`, {
      method: "POST", headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify(profile),
    });
    if (!res.ok) throw new Error("save failed");
    return res.json();
  },

  async download(kind: "excel" | "pdf", profile: StudentProfile): Promise<void> {
    const res = await fetch(`${BASE}/api/report/${kind}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify(profile),
    });
    if (!res.ok) throw new Error(`report failed: ${res.status}`);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = kind === "excel" ? "CAP_Admission_Report.xlsx" : "CAP_Admission_Report.pdf";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },

  async clearData(): Promise<void> {
    await fetch(`${BASE}/api/data`, { method: "DELETE", headers: authHeaders() });
  },
};
