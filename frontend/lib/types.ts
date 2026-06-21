export interface StudentProfile {
  candidate_name: string;
  mobile?: string | null;
  email?: string | null;
  application_id?: string | null;
  admission_type: string;
  percentile: number;
  cet_score?: number | null;
  gender: string;
  category: string;
  sub_category?: string | null;
  candidate_type: string;
  home_university?: string | null;
  region?: string | null;
  admission_route: string;
  minority: boolean;
  tfws: boolean;
  defence: boolean;
  ews: boolean;
  pwd: boolean;
  diploma_percentage?: number | null;
  diploma_college?: string | null;
  diploma_board?: string | null;
  diploma_branch?: string | null;
  diploma_year?: string | null;
  preferred_degree: string;
  preferred_branches: string[];
  preferred_locations: string[];
  college_type: string;
  budget?: number | null;
  hostel_required: boolean;
  priority: string;
  academic_year?: string | null;
}

export interface EligibilityCheck {
  rule: string;
  passed: boolean;
  detail?: string;
}

export interface Eligibility {
  status: "Eligible" | "Possibly Eligible" | "Not Eligible";
  reason: string;
  min_required: number;
  checks: EligibilityCheck[];
}

export interface FileReport {
  name: string;
  size: number;
  status: "done" | "warning" | "error";
  records: number;
  file_type: string;
  admission_type: string;
  logs: string[];
}

export interface IngestJob {
  id: string;
  status: "queued" | "running" | "done" | "error" | "not_found";
  stage: string;
  percent: number;
  logs: string[];
  result: (IngestionSummary & { file_reports: FileReport[]; processing_seconds: number }) | null;
  error: string | null;
}

export interface CollegeMatch {
  rank: number;
  college: string;
  college_code: string;
  branch: string;
  city: string | null;
  raw_city?: string | null;
  college_type: string | null;
  latest_cutoff: number;
  student_percentile: number;
  gap: number;
  chance: "Very Safe" | "Safe" | "Moderate" | "Risky" | "Dream";
  band: "Safe" | "Moderate" | "Dream";
  band_reason: string;
  history: Record<string, number>;     // {round: actual cutoff}
  rounds_available: string[];
  probability: number;
  recommendation_score: number;
  confidence: number;
  predicted_next_round: number;
  trend: string;
  round: string;
  category: string;
  hu_ohu: string;
}

export interface Summary {
  total: number;
  "Very Safe": number;
  Safe: number;
  Moderate: number;
  Risky: number;
  Dream: number;
  top_college: { college: string; branch: string; probability: number } | null;
  lowest_cutoff_college: { college: string; branch: string; cutoff: number } | null;
  branch_distribution: Record<string, number>;
  city_distribution: Record<string, number>;
  chance_distribution: Record<string, number>;
  bands: { Safe: number; Moderate: number; Dream: number };
  band_logic: Record<string, string>;
}

export interface TrendRow {
  college: string;
  branch: string;
  rounds: Record<string, number>;
  movement: number;
  movement_pct: number;
  trend: string;
  prediction: { current: number; expected: number; low: number; high: number };
}

export interface AnalyzeResponse {
  profile: StudentProfile;
  matches: CollegeMatch[];
  summary: Summary;
  option_form: any[];
  trends: TrendRow[];
  academic_year: string;
  eligibility: Eligibility | null;
  admission_type: string;
  rounds_available: string[];
  plan?: string;
  limited?: boolean;
  total_matches?: number;
  returned_matches?: number;
  locked_features?: string[];
}

export interface Stats {
  institutes: number;
  branches: number;
  cutoffs: number;
  years: string[];
  branch_list: string[];
  city_list: string[];
  location_aliases: Record<string, string[]>;
  admission_types: Record<string, number>;
}

export interface IngestionSummary {
  files: string[];
  records_added: number;
  records_updated: number;
  duplicates_skipped: number;
  institutes: number;
  branches: number;
  warnings: string[];
}
