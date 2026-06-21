import { create } from "zustand";
import type { AnalyzeResponse, StudentProfile } from "./types";

export const DEFAULT_PROFILE: StudentProfile = {
  candidate_name: "",
  mobile: null,
  email: null,
  application_id: null,
  admission_type: "Direct Second Year Engineering",
  percentile: 0,
  cet_score: null,
  gender: "All",
  category: "OPEN",
  sub_category: "None",
  candidate_type: "Maharashtra",
  home_university: null,
  region: "Any",
  admission_route: "MHT CET",
  minority: false,
  tfws: false,
  defence: false,
  ews: false,
  pwd: false,
  diploma_percentage: 75,
  diploma_college: null,
  diploma_board: "MSBTE",
  diploma_branch: null,
  diploma_year: "2024",
  preferred_degree: "B.Tech",
  preferred_branches: [],
  preferred_locations: [],
  college_type: "Any",
  budget: null,
  hostel_required: false,
  priority: "Balanced",
  academic_year: null,
};

interface AppState {
  profile: StudentProfile;
  result: AnalyzeResponse | null;
  loading: boolean;
  tab: "ingest" | "profile" | "dashboard" | "results" | "admin" | "debug";
  setProfile: (p: Partial<StudentProfile>) => void;
  setResult: (r: AnalyzeResponse | null) => void;
  setLoading: (b: boolean) => void;
  setTab: (t: AppState["tab"]) => void;
}

export const useStore = create<AppState>((set) => ({
  profile: DEFAULT_PROFILE,
  result: null,
  loading: false,
  tab: "ingest",
  setProfile: (p) => set((s) => ({ profile: { ...s.profile, ...p } })),
  setResult: (r) => set({ result: r }),
  setLoading: (b) => set({ loading: b }),
  setTab: (t) => set({ tab: t }),
}));
