export const ADMISSION_TYPES = [
  "First Year Engineering",
  "Direct Second Year Engineering",
  "First Year Pharmacy",
];
// admission types with no dataset loaded yet (selectable but placeholder)
export const PLACEHOLDER_ADMISSION_TYPES = ["First Year Pharmacy"];
export const ADMISSION_ROUTES = ["MHT CET", "All India"];
export const SUB_CATEGORIES = ["None", "PWD", "Defence", "TFWS", "Orphan", "EWS", "Minority"];
export const REGIONS = [
  "Any", "Pune", "Mumbai", "Nagpur", "Amravati", "Aurangabad", "Nanded",
  "Jalgaon", "Kolhapur", "Solapur", "Raigad", "Gadchiroli",
];
export const DIPLOMA_BOARDS = ["MSBTE", "Autonomous", "Other State Board", "Other"];
export const PASSING_YEARS = ["2025", "2024", "2023", "2022", "2021", "2020", "Earlier"];

export const CATEGORIES = ["OPEN", "OBC", "EWS", "SC", "ST", "VJ", "NT-A", "NT-B", "NT-C", "NT-D", "SBC"];
export const CANDIDATE_TYPES = ["Maharashtra", "All India", "NRI", "OCI", "PIO"];
export const HOME_UNIVERSITIES = ["SPPU", "MU", "DBATU", "SGBAU", "RTMNU", "BAMU", "NMU", "SRTMU"];
export const DEGREES = ["B.Tech", "B.E.", "B.Pharm", "MBA", "MCA"];
export const COLLEGE_TYPES = ["Any", "Government", "Government Aided", "Autonomous", "Private"];
export const GENDERS = ["All", "Male", "Female"];
export const PRIORITIES = ["Balanced", "Best College", "Best Branch"];

export const BRANCHES = [
  "Computer Engineering", "Information Technology", "Artificial Intelligence",
  "Artificial Intelligence and Data Science", "Artificial Intelligence and Machine Learning",
  "Cyber Security", "Data Science", "Mechanical Engineering", "Civil Engineering",
  "Electronics and Telecommunication", "Electrical Engineering", "Electronics",
  "Chemical Engineering", "Robotics", "Mechatronics", "IoT", "Automobile",
];

export const LOCATIONS = [
  "Pune", "Mumbai", "Navi Mumbai", "Thane", "Nagpur", "Nashik",
  "Aurangabad", "Kolhapur", "Jalgaon", "Ahmednagar", "Sangli", "Satara", "Karad", "Any",
];

export const BAND_META: Record<string, { color: string; bg: string; dot: string }> = {
  Safe: { color: "#15803d", bg: "#bbf7d0", dot: "#22c55e" },
  Moderate: { color: "#a16207", bg: "#fef08a", dot: "#eab308" },
  Dream: { color: "#b91c1c", bg: "#fecaca", dot: "#ef4444" },
};

export const CHANCE_META: Record<string, { color: string; bg: string; dot: string }> = {
  "Very Safe": { color: "#15803d", bg: "#bbf7d0", dot: "#22c55e" },
  Safe: { color: "#4d7c0f", bg: "#d9f99d", dot: "#84cc16" },
  Moderate: { color: "#a16207", bg: "#fef08a", dot: "#eab308" },
  Risky: { color: "#c2410c", bg: "#fed7aa", dot: "#f97316" },
  Dream: { color: "#b91c1c", bg: "#fecaca", dot: "#ef4444" },
};
