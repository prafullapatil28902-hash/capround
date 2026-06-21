"use client";
import { useEffect, useState } from "react";
import { CheckCircle2, GraduationCap, HelpCircle, Sparkles, XCircle } from "lucide-react";
import { Save } from "lucide-react";
import { api } from "@/lib/api";
import { useStore } from "@/lib/store";
import { useAuth } from "@/lib/authStore";
import { useToast } from "./Toast";
import { MultiSelect } from "./MultiSelect";
import {
  ADMISSION_ROUTES, ADMISSION_TYPES, BRANCHES, CANDIDATE_TYPES, CATEGORIES,
  COLLEGE_TYPES, DEGREES, DIPLOMA_BOARDS, GENDERS, HOME_UNIVERSITIES, LOCATIONS,
  PASSING_YEARS, PLACEHOLDER_ADMISSION_TYPES, PRIORITIES, REGIONS, SUB_CATEGORIES,
} from "@/lib/constants";
import type { Eligibility, Stats } from "@/lib/types";

export function StudentForm({ stats }: { stats: Stats | null }) {
  const { profile, setProfile, setResult, setLoading, setTab, loading } = useStore();
  const [elig, setElig] = useState<Eligibility | null>(null);
  const [saving, setSaving] = useState(false);
  const user = useAuth((s) => s.user);
  const push = useToast((s) => s.push);

  const saveProfile = async () => {
    if (!user) { push("info", "Sign in to save your profile and resume later."); return; }
    setSaving(true);
    try {
      await api.saveProfile(profile);
      push("success", "Profile saved to your account.");
    } catch (e: any) {
      push("error", e.message ?? "Save failed");
    } finally {
      setSaving(false);
    }
  };
  const isDSE = profile.admission_type === "Direct Second Year Engineering";
  const isFE = profile.admission_type === "First Year Engineering";
  const isPlaceholder = PLACEHOLDER_ADMISSION_TYPES.includes(profile.admission_type);

  const branchOptions = stats?.branch_list?.length ? stats.branch_list : BRANCHES;
  const locationOptions = stats?.city_list?.length ? [...stats.city_list, "Any"] : LOCATIONS;

  // live DSE eligibility
  useEffect(() => {
    if (!isDSE) { setElig(null); return; }
    const t = setTimeout(() => {
      api.eligibility(profile).then((r) => setElig(r.eligibility)).catch(() => {});
    }, 300);
    return () => clearTimeout(t);
  }, [isDSE, profile.diploma_percentage, profile.category, profile.candidate_type]);

  const submit = async () => {
    if (isPlaceholder) {
      push("info", `${profile.admission_type} dataset is not loaded yet — coming soon.`); return;
    }
    if (isDSE && !profile.diploma_percentage) { push("error", "Enter diploma percentage for DSE."); return; }
    if (!isDSE && !profile.percentile) { push("error", "Enter your CET percentile."); return; }
    if (isDSE && elig?.status === "Not Eligible") {
      push("info", "You're marked Not Eligible — showing matches anyway for reference.");
    }
    setLoading(true);
    try {
      const res = await api.analyze(profile);
      setResult(res);
      push("success", `Found ${res.matches.length} matching options.`);
      setTab("dashboard");
    } catch (e: any) {
      push("error", e.message ?? "Analysis failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-5">
      {/* admission type selector */}
      <div className="card animate-fade-in">
        <div className="mb-3 flex items-center gap-2">
          <GraduationCap className="text-brand-600" size={20} />
          <h2 className="text-lg font-semibold">Admission Type</h2>
        </div>
        <div className="flex flex-wrap gap-2">
          {ADMISSION_TYPES.map((a) => {
            const ph = PLACEHOLDER_ADMISSION_TYPES.includes(a);
            return (
              <button key={a} onClick={() => setProfile({ admission_type: a })}
                className={`btn ${profile.admission_type === a ? "bg-brand-600 text-white" : "btn-ghost"}`}>
                {a}{ph && <span className="ml-1 rounded bg-amber-100 px-1.5 text-[10px] font-semibold text-amber-700">soon</span>}
              </button>
            );
          })}
        </div>
        {/* Admission Route — FE Engineering only */}
        {isFE && (
          <div className="mt-4">
            <label className="label">Admission Route</label>
            <div className="flex flex-wrap gap-2">
              {ADMISSION_ROUTES.map((r) => (
                <button key={r} onClick={() => setProfile({ admission_route: r })}
                  className={`btn ${profile.admission_route === r ? "bg-brand-600 text-white" : "btn-ghost"}`}>{r}</button>
              ))}
            </div>
            <p className="mt-2 text-xs" style={{ color: "var(--muted)" }}>
              <b>MHT CET</b> → Maharashtra (Home/Other/State) seats · <b>All India</b> → All-India quota seats.
            </p>
          </div>
        )}
        {isDSE && (
          <p className="mt-3 text-xs" style={{ color: "var(--muted)" }}>
            DSE matches use your <b>diploma aggregate %</b> against Direct Second Year cutoffs.
          </p>
        )}
        {isPlaceholder && (
          <div className="mt-3 rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-800 dark:bg-amber-900/30 dark:text-amber-100">
            <b>{profile.admission_type}</b> is a placeholder — its cutoff dataset hasn’t been
            ingested yet. The profile form is shown for preview; predictions are disabled.
          </div>
        )}
      </div>

      <div className="card animate-fade-in">
        <div className="mb-4 flex items-center gap-2">
          <Sparkles className="text-brand-600" size={20} />
          <h2 className="text-lg font-semibold">Student Profile</h2>
        </div>

        {/* identity / contact */}
        <SectionTitle>Candidate Details</SectionTitle>
        <div className="grid gap-4 md:grid-cols-3">
          <Field label="Candidate Name">
            <input className="input" value={profile.candidate_name} onChange={(e) => setProfile({ candidate_name: e.target.value })} placeholder="Full name" />
          </Field>
          <Field label="Mobile Number">
            <input className="input" value={profile.mobile ?? ""} onChange={(e) => setProfile({ mobile: e.target.value || null })} placeholder="10-digit" />
          </Field>
          <Field label="Email">
            <input className="input" value={profile.email ?? ""} onChange={(e) => setProfile({ email: e.target.value || null })} placeholder="you@example.com" />
          </Field>
          <Field label="Application ID (optional)">
            <input className="input" value={profile.application_id ?? ""} onChange={(e) => setProfile({ application_id: e.target.value || null })} />
          </Field>
          <Field label="Gender"><Select value={profile.gender} options={GENDERS} onChange={(v) => setProfile({ gender: v })} /></Field>
          <Field label="Category"><Select value={profile.category} options={CATEGORIES} onChange={(v) => setProfile({ category: v })} /></Field>
          <Field label="Sub Category"><Select value={profile.sub_category ?? "None"} options={SUB_CATEGORIES} onChange={(v) => setProfile({ sub_category: v })} /></Field>
          <Field label="Candidate Type"><Select value={profile.candidate_type} options={CANDIDATE_TYPES} onChange={(v) => setProfile({ candidate_type: v })} /></Field>
          <Field label="Home University"><Select value={profile.home_university ?? ""} options={["", ...HOME_UNIVERSITIES]} onChange={(v) => setProfile({ home_university: v || null })} /></Field>
          <Field label="Region"><Select value={profile.region ?? "Any"} options={REGIONS} onChange={(v) => setProfile({ region: v })} /></Field>
        </div>

        {/* special-seat eligibility flags */}
        <div className="mt-4">
          <label className="label">Special Seat Eligibility (controls which seats you see)</label>
          <div className="flex flex-wrap gap-4 rounded-lg border px-4 py-3" style={{ borderColor: "var(--border)" }}>
            {([["pwd", "PWD"], ["defence", "Defence"], ["tfws", "TFWS"], ["ews", "EWS"], ["minority", "Minority"]] as const).map(([k, label]) => (
              <label key={k} className="flex cursor-pointer items-center gap-2 text-sm">
                <input type="checkbox" checked={(profile as any)[k]} onChange={(e) => setProfile({ [k]: e.target.checked } as any)} />
                <span>{label}</span>
              </label>
            ))}
          </div>
          <p className="mt-1.5 text-xs" style={{ color: "var(--muted)" }}>
            Tick PWD / Defence / TFWS to include those reserved seats; otherwise only general seats are shown.
          </p>
        </div>

        {/* scores */}
        <SectionTitle>{isDSE ? "Diploma Details (DSE)" : "Entrance Score"}</SectionTitle>
        {isDSE ? (
          <div className="grid gap-4 md:grid-cols-3">
            <Field label="Diploma Percentage * (e.g. 73.56)">
              <input type="number" step="0.01" className="input" value={profile.diploma_percentage ?? ""}
                onChange={(e) => setProfile({ diploma_percentage: e.target.value ? parseFloat(e.target.value) : null })} />
            </Field>
            <Field label="Diploma Branch">
              <input className="input" value={profile.diploma_branch ?? ""} onChange={(e) => setProfile({ diploma_branch: e.target.value || null })} placeholder="Computer Engineering" />
            </Field>
            <Field label="Diploma Board / University">
              <Select value={profile.diploma_board ?? ""} options={DIPLOMA_BOARDS} onChange={(v) => setProfile({ diploma_board: v })} />
            </Field>
            <Field label="Diploma College">
              <input className="input" value={profile.diploma_college ?? ""} onChange={(e) => setProfile({ diploma_college: e.target.value || null })} />
            </Field>
            <Field label="Year of Passing">
              <Select value={profile.diploma_year ?? ""} options={PASSING_YEARS} onChange={(v) => setProfile({ diploma_year: v })} />
            </Field>
            <Field label="CET Percentile (optional)">
              <input type="number" step="0.01" className="input" value={profile.percentile || ""} onChange={(e) => setProfile({ percentile: parseFloat(e.target.value) || 0 })} />
            </Field>
          </div>
        ) : (
          <div className="grid gap-4 md:grid-cols-3">
            <Field label="CET Percentile *">
              <input type="number" step="0.01" className="input" value={profile.percentile || ""} onChange={(e) => setProfile({ percentile: parseFloat(e.target.value) || 0 })} />
            </Field>
            <Field label="CET Score">
              <input type="number" className="input" value={profile.cet_score ?? ""} onChange={(e) => setProfile({ cet_score: e.target.value ? parseFloat(e.target.value) : null })} />
            </Field>
            <Field label="Preferred Degree"><Select value={profile.preferred_degree} options={DEGREES} onChange={(v) => setProfile({ preferred_degree: v })} /></Field>
          </div>
        )}

        {/* live eligibility */}
        {isDSE && elig && <EligibilityBanner elig={elig} />}

        {/* preferences */}
        <SectionTitle>Preferences</SectionTitle>
        <div className="grid gap-4 md:grid-cols-3">
          <Field label="Preferred Branches" full>
            <MultiSelect options={branchOptions} value={profile.preferred_branches} onChange={(v) => setProfile({ preferred_branches: v })} placeholder="Any branch" />
          </Field>
          <Field label="Preferred Locations" full>
            <MultiSelect options={locationOptions} value={profile.preferred_locations}
              onChange={(v) => setProfile({ preferred_locations: v })}
              placeholder="Any location — search e.g. PCMC, Pimpri, Vashi"
              aliasMap={stats?.location_aliases} />
          </Field>
          <Field label="College Type"><Select value={profile.college_type} options={COLLEGE_TYPES} onChange={(v) => setProfile({ college_type: v })} /></Field>
          <Field label="Budget (₹ / year)">
            <input type="number" className="input" value={profile.budget ?? ""} onChange={(e) => setProfile({ budget: e.target.value ? parseFloat(e.target.value) : null })} />
          </Field>
          <Field label="Academic Year"><Select value={profile.academic_year ?? ""} options={["", ...(stats?.years ?? [])]} onChange={(v) => setProfile({ academic_year: v || null })} /></Field>
          <Field label="Hostel Required">
            <label className="input flex cursor-pointer items-center gap-2">
              <input type="checkbox" checked={profile.hostel_required} onChange={(e) => setProfile({ hostel_required: e.target.checked })} />
              <span>{profile.hostel_required ? "Yes" : "No"}</span>
            </label>
          </Field>
        </div>

        <div className="mt-5">
          <label className="label">Optimization Priority</label>
          <div className="flex flex-wrap gap-2">
            {PRIORITIES.map((p) => (
              <button key={p} onClick={() => setProfile({ priority: p })}
                className={`btn ${profile.priority === p ? "bg-brand-600 text-white" : "btn-ghost"}`}>{p}</button>
            ))}
          </div>
        </div>

        <div className="mt-6 flex gap-2">
          <button className="btn-primary flex-1" disabled={loading || isPlaceholder} onClick={submit}>
            {loading ? "Analyzing…" : isPlaceholder ? "Dataset coming soon" : "Analyze & Generate Recommendations"}
          </button>
          <button className="btn-ghost" disabled={saving} onClick={saveProfile} title="Save profile to your account">
            <Save size={15} /> {saving ? "Saving…" : "Save Profile"}
          </button>
        </div>
      </div>
    </div>
  );
}

function EligibilityBanner({ elig }: { elig: Eligibility }) {
  const meta = {
    "Eligible": { cls: "border-green-300 bg-green-50 text-green-800 dark:bg-green-900/30 dark:text-green-100", Icon: CheckCircle2 },
    "Possibly Eligible": { cls: "border-amber-300 bg-amber-50 text-amber-800 dark:bg-amber-900/30 dark:text-amber-100", Icon: HelpCircle },
    "Not Eligible": { cls: "border-red-300 bg-red-50 text-red-800 dark:bg-red-900/30 dark:text-red-100", Icon: XCircle },
  }[elig.status];
  const Icon = meta.Icon;
  return (
    <div className={`mt-4 animate-fade-in rounded-lg border px-4 py-3 ${meta.cls}`}>
      <div className="flex items-center gap-2 font-semibold"><Icon size={18} /> DSE Eligibility: {elig.status}</div>
      <p className="mt-1 text-sm">{elig.reason}</p>
      <ul className="mt-2 space-y-0.5 text-xs">
        {elig.checks.map((c, i) => (
          <li key={i} className="flex items-center gap-1.5">
            {c.passed ? <CheckCircle2 size={12} /> : <XCircle size={12} />}
            <span>{c.rule}{c.detail ? ` — ${c.detail}` : ""}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function SectionTitle({ children }: { children: React.ReactNode }) {
  return <h3 className="mb-3 mt-6 border-b pb-1 text-sm font-semibold first:mt-0" style={{ borderColor: "var(--border)", color: "var(--muted)" }}>{children}</h3>;
}
function Field({ label, children, full }: { label: string; children: React.ReactNode; full?: boolean }) {
  return <div className={full ? "md:col-span-3" : ""}><label className="label">{label}</label>{children}</div>;
}
function Select({ value, options, onChange }: { value: string; options: string[]; onChange: (v: string) => void }) {
  return <select className="input" value={value} onChange={(e) => onChange(e.target.value)}>{options.map((o) => <option key={o} value={o}>{o || "— Any —"}</option>)}</select>;
}
