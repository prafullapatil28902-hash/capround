"""
MODULE 4 / 5 / 6 / 7 — Admission engine, option-form optimizer, trend analysis
and the next-round prediction engine.

All scoring logic lives here so the API and report generators share one source
of truth.
"""
from __future__ import annotations

from typing import Dict, List

from .data_access import fetch_cutoff_rows, latest_year
from .database import db
from .eligibility import eligibility_for


# ---------------------------------------------------------------------------
# Classification + probability (MODULE 4)
# ---------------------------------------------------------------------------
def classify_gap(gap: float) -> str:
    if gap >= 5:
        return "Very Safe"
    if gap >= 2:
        return "Safe"
    if gap >= 0:
        return "Moderate"
    if gap >= -2:
        return "Risky"
    return "Dream"


# ---------------------------------------------------------------------------
# Safe / Moderate / Dream classification (transparent, gap-based)
# ---------------------------------------------------------------------------
# gap = candidate_score - latest_cutoff (for the matched seat)
#   Safe     : gap >= +2.0   (comfortably above the cutoff)
#   Moderate : -2.0 <= gap < +2.0   (borderline — around the cutoff)
#   Dream    : gap < -2.0    (below the cutoff — aspirational)
BAND_THRESHOLDS = {"safe_min": 2.0, "moderate_min": -2.0}
BAND_ORDER = {"Dream": 0, "Moderate": 1, "Safe": 2}


def classify_band(gap: float) -> str:
    if gap >= BAND_THRESHOLDS["safe_min"]:
        return "Safe"
    if gap >= BAND_THRESHOLDS["moderate_min"]:
        return "Moderate"
    return "Dream"


def band_reason(score: float, cutoff: float, gap: float, band: str) -> str:
    rel = "above" if gap >= 0 else "below"
    rule = {"Safe": "gap ≥ +2", "Moderate": "−2 ≤ gap < +2", "Dream": "gap < −2"}[band]
    return (f"Your {score:g} is {abs(gap):.2f} {rel} the latest cutoff {cutoff:g} "
            f"(gap {gap:+.2f}) → {band} ({rule})")


def probability_for_gap(gap: float) -> int:
    if gap > 5:
        return 95
    if gap >= 2:
        return 80
    if gap >= 0:
        return 60
    if gap >= -2:
        return 35
    return 10


# Order used for ranking the option form (MODULE 5): Dream first, then down to Very Safe
CHANCE_ORDER = {"Dream": 0, "Risky": 1, "Moderate": 2, "Safe": 3, "Very Safe": 4}


# ---------------------------------------------------------------------------
# MODULE 6 / 7 — trend + prediction across rounds
# ---------------------------------------------------------------------------
def _round_series(rows: List[dict]) -> Dict[str, float]:
    """Map round -> cutoff for a (college, branch, category, hu_ohu) group."""
    return {r["round"]: r["cutoff_percentile"] for r in rows}


def analyze_trend(series: Dict[str, float]) -> dict:
    """Compare R1 -> R2 -> R3, return movement, % and trend label."""
    rounds = sorted(series.keys())
    if len(rounds) < 2:
        return {"movement": 0.0, "movement_pct": 0.0, "trend": "Stable"}
    first, last = series[rounds[0]], series[rounds[-1]]
    movement = round(last - first, 3)
    movement_pct = round((movement / first * 100) if first else 0.0, 2)
    if movement > 0.3:
        trend = "Increasing"
    elif movement < -0.3:
        trend = "Decreasing"
    else:
        trend = "Stable"
    return {"movement": movement, "movement_pct": movement_pct, "trend": trend}


def predict_next_round(series: Dict[str, float]) -> dict:
    """
    Predict the next round cutoff using a weighted blend of:
      - latest observed cutoff
      - inter-round movement (linear extrapolation)
      - mean of available rounds (regularises noise)
    """
    rounds = sorted(series.keys())
    values = [series[r] for r in rounds]
    current = values[-1]
    if len(values) == 1:
        expected = current
    else:
        # average step between consecutive rounds (cutoffs usually drift down)
        steps = [values[i + 1] - values[i] for i in range(len(values) - 1)]
        avg_step = sum(steps) / len(steps)
        mean_val = sum(values) / len(values)
        linear = current + avg_step
        expected = round(0.6 * linear + 0.4 * mean_val, 3)
    expected = max(0.0, min(100.0, expected))
    band = 1.5
    return {
        "current": round(current, 3),
        "expected": round(expected, 3),
        "low": round(max(0.0, expected - band), 3),
        "high": round(min(100.0, expected + band), 3),
    }


# ---------------------------------------------------------------------------
# Core matcher (MODULE 4) — runs the student profile against the cutoff DB
# ---------------------------------------------------------------------------
BRANCH_SYNONYMS = {
    "ai": ["artificial intelligence", "ai", "a.i"],
    "aiml": ["artificial intelligence and machine learning", "ai & ml", "aiml", "ai and ml"],
    "aids": ["artificial intelligence and data science", "ai&ds", "ai and data science", "aids"],
    "cse": ["computer science", "computer engineering", "computer science and engineering"],
    "entc": ["electronics and telecommunication", "e&tc", "entc"],
}


def _hu_ohu_for(profile) -> List[str]:
    """Which cutoff buckets apply to this candidate."""
    if profile.candidate_type in ("All India",):
        return ["AI", "OHU", "SL"]
    if profile.candidate_type in ("NRI", "OCI", "PIO"):
        return ["AI", "OHU", "SL", "HU"]
    # FE Engineering: the Admission Route decides the seat pool.
    if profile.adm_code == "FE_ENGINEERING":
        if getattr(profile, "admission_route", "MHT CET") == "All India":
            return ["AI", "SL"]          # All-India quota (+ state-level fallback)
        return ["HU", "OHU", "SL"]       # MHT CET (Maharashtra)
    # Maharashtra home candidate sees HU (their own university) + State Level + OHU
    return ["HU", "OHU", "SL"]


def _sub_category_ok(profile, sub) -> bool:
    """A general candidate sees only general seats; PWD/Defence/TFWS seats appear
    only when the candidate ticked the matching flag. (Keeps DSE unchanged — its
    rows have no sub_category.)"""
    s = (sub or "").strip()
    if not s:
        return True
    base = s.split("-")[0].strip().lower()   # 'PWD-R' -> 'pwd', 'Defence-R' -> 'defence'
    if base == "pwd":
        return bool(profile.pwd)
    if base == "defence":
        return bool(profile.defence)
    if base == "tfws":
        return bool(profile.tfws)
    return False                             # Orphan / other special seats hidden by default


def run_analysis(profile) -> dict:
    adm = profile.adm_code
    eligibility = eligibility_for(profile)
    with db() as conn:
        # ★ All cutoff reads go through the isolation layer (data_access), which
        #   requires a valid admission_type — no cross-type data can be returned.
        year = profile.academic_year or latest_year(conn, adm)
        if not year:
            return {"matches": [], "summary": _empty_summary(), "option_form": [],
                    "trends": [], "academic_year": None, "eligibility": eligibility,
                    "admission_type": profile.admission_type, "rounds_available": []}

        hu_buckets = _hu_ohu_for(profile)
        rows = fetch_cutoff_rows(conn, adm, year, profile.category)

    # Apply gender + hu/ohu eligibility filters
    def gender_ok(g):
        return g in ("All", profile.gender) or profile.gender == "All"

    rows = [r for r in rows if r["hu_ohu"] in hu_buckets and gender_ok(r["gender"])
            and _sub_category_ok(profile, r.get("sub_category"))]

    # Optional profile filters
    if profile.preferred_degree and profile.preferred_degree != "Any":
        rows = [r for r in rows if (r["degree"] or "B.Tech") == profile.preferred_degree]
    rows = _filter_branches(rows, profile.preferred_branches)
    rows = _filter_locations(rows, profile.preferred_locations)
    if profile.college_type and profile.college_type != "Any":
        rows = [r for r in rows if (r["college_type"] or "") == profile.college_type]

    # Group by (college, branch, hu_ohu) first to build per-bucket round series,
    # then collapse each (college, branch) to the single bucket giving the
    # candidate the best (lowest) latest cutoff — that is the seat they can
    # realistically claim. Avoids showing HU/OHU/SL as 3 noisy duplicate rows.
    bucket_groups: Dict[tuple, List[dict]] = {}
    for r in rows:
        key = (r["college_id"], r["branch_id"], r["hu_ohu"])
        bucket_groups.setdefault(key, []).append(r)

    best_groups: Dict[tuple, List[dict]] = {}
    for (cid, bid, _hu), grp in bucket_groups.items():
        latest = grp[0]["cutoff_percentile"]
        if grp:
            series_tmp = _round_series(grp)
            latest = series_tmp[sorted(series_tmp.keys())[-1]]
        cb = (cid, bid)
        prev = best_groups.get(cb)
        if prev is None:
            best_groups[cb] = grp
        else:
            prev_series = _round_series(prev)
            prev_latest = prev_series[sorted(prev_series.keys())[-1]]
            if latest < prev_latest:
                best_groups[cb] = grp

    matches = []
    trends = []
    for key, grp in best_groups.items():
        series = _round_series(grp)
        # "latest cutoff" = highest round number available
        latest_round = sorted(series.keys())[-1]
        latest_cutoff = series[latest_round]
        gap = round(profile.score - latest_cutoff, 3)
        chance = classify_gap(gap)
        band = classify_band(gap)
        prob = probability_for_gap(gap)
        trend = analyze_trend(series)
        pred = predict_next_round(series)
        sample = grp[0]
        # historical cutoffs — ACTUAL stored rounds only (no prediction here)
        history = {r: round(series[r], 3) for r in sorted(series.keys())}

        rec_score = _recommendation_score(profile, sample, prob, gap)
        confidence = _confidence(series, prob)

        matches.append({
            "college": sample["college_name"],
            "college_code": sample["college_code"],
            "branch": sample["branch_name"],
            "city": sample["normalized_city"] or sample["raw_city"],
            "raw_city": sample["raw_city"],
            "college_type": sample["college_type"],
            "latest_cutoff": round(latest_cutoff, 3),
            "student_percentile": round(profile.score, 3),
            "gap": gap,
            "chance": chance,
            "band": band,
            "band_reason": band_reason(profile.score, round(latest_cutoff, 3), gap, band),
            "history": history,                       # {round: actual cutoff}
            "rounds_available": sorted(series.keys()),
            "probability": prob,
            "recommendation_score": rec_score,
            "confidence": confidence,
            "predicted_next_round": pred["expected"],
            "trend": trend["trend"],
            "round": latest_round,
            "category": profile.category,
            "hu_ohu": sample["hu_ohu"],
        })

        if len(series) >= 2:
            trends.append({
                "college": sample["college_name"],
                "branch": sample["branch_name"],
                "rounds": series,
                **trend,
                "prediction": pred,
            })

    # Rank: recommendation score desc, then probability desc
    matches.sort(key=lambda m: (m["recommendation_score"], m["probability"]), reverse=True)
    for i, m in enumerate(matches, 1):
        m["rank"] = i

    summary = _build_summary(matches)
    option_form = _build_option_form(matches)
    all_rounds = sorted({r for m in matches for r in m["rounds_available"]})
    return {"matches": matches, "summary": summary, "option_form": option_form,
            "trends": trends, "academic_year": year, "eligibility": eligibility,
            "admission_type": profile.admission_type, "rounds_available": all_rounds}


# ---------------------------------------------------------------------------
# Scoring helpers
# ---------------------------------------------------------------------------
PREMIUM_BRANCHES = {
    "computer engineering", "computer science", "information technology",
    "artificial intelligence", "ai", "aiml", "ai&ds", "data science",
    "computer science and engineering",
}


def _recommendation_score(profile, sample, prob: float, gap: float) -> float:
    """
    Blend admission probability with desirability. Weighting depends on the
    candidate's stated priority (MODULE 3 radio: Best College / Best Branch / Balanced).
    """
    branch = (sample["branch_name"] or "").lower()
    ctype = (sample["college_type"] or "").lower()

    college_quality = 0.0
    if "government" in ctype:
        college_quality += 30
    if sample["autonomous"]:
        college_quality += 15
    naac = (sample["naac_grade"] or "").upper()
    college_quality += {"A++": 25, "A+": 20, "A": 15, "B++": 8}.get(naac, 5)

    branch_quality = 25 if any(p in branch for p in PREMIUM_BRANCHES) else 10

    if profile.priority == "Best College":
        w_prob, w_college, w_branch = 0.35, 0.50, 0.15
    elif profile.priority == "Best Branch":
        w_prob, w_college, w_branch = 0.35, 0.15, 0.50
    else:  # Balanced
        w_prob, w_college, w_branch = 0.50, 0.30, 0.20

    score = (w_prob * prob) + (w_college * college_quality) + (w_branch * branch_quality * 2)
    # small bonus for comfortable but not wasteful gaps (sweet spot 1–6)
    if 1 <= gap <= 6:
        score += 5
    return round(score, 2)


def _confidence(series: Dict[str, float], prob: float) -> int:
    """More observed rounds + extreme probabilities => higher confidence."""
    base = 50 + len(series) * 12
    base += abs(prob - 50) * 0.4
    return int(max(40, min(99, base)))


# ---------------------------------------------------------------------------
# Filtering helpers
# ---------------------------------------------------------------------------
def _norm(s: str) -> str:
    return "".join(ch for ch in (s or "").lower() if ch.isalnum() or ch == " ").strip()


def _filter_branches(rows, preferred):
    if not preferred:
        return rows
    wanted = [_norm(p) for p in preferred]
    out = []
    for r in rows:
        bn = _norm(r["branch_name"])
        if any(w in bn or bn in w for w in wanted):
            out.append(r)
    return out


def _filter_locations(rows, locations):
    if not locations or any(l.lower() == "any" for l in locations):
        return rows
    wanted = [l.lower() for l in locations]
    # match on the normalized city so "Pune" includes Pimpri/Talegaon/etc.
    return [r for r in rows if (r["normalized_city"] or r["raw_city"] or "").lower() in wanted]


# ---------------------------------------------------------------------------
# Summary + option form (MODULE 8 cards, MODULE 5)
# ---------------------------------------------------------------------------
def _empty_summary():
    return {"total": 0, "Very Safe": 0, "Safe": 0, "Moderate": 0, "Risky": 0,
            "Dream": 0, "top_college": None, "lowest_cutoff_college": None,
            "branch_distribution": {}, "city_distribution": {},
            "chance_distribution": {},
            "bands": {"Safe": 0, "Moderate": 0, "Dream": 0},
            "band_logic": {
                "Safe": "gap ≥ +2  (score comfortably above the latest cutoff)",
                "Moderate": "−2 ≤ gap < +2  (around the cutoff)",
                "Dream": "gap < −2  (below the cutoff — aspirational)",
                "note": "gap = your score − latest actual cutoff for that seat",
            }}


def _build_summary(matches):
    s = _empty_summary()
    s["total"] = len(matches)
    for m in matches:
        s[m["chance"]] = s.get(m["chance"], 0) + 1
        s["bands"][m["band"]] = s["bands"].get(m["band"], 0) + 1
        s["branch_distribution"][m["branch"]] = s["branch_distribution"].get(m["branch"], 0) + 1
        if m["city"]:
            s["city_distribution"][m["city"]] = s["city_distribution"].get(m["city"], 0) + 1
    s["chance_distribution"] = {k: s.get(k, 0) for k in
                                ["Very Safe", "Safe", "Moderate", "Risky", "Dream"]}
    if matches:
        s["top_college"] = {"college": matches[0]["college"], "branch": matches[0]["branch"],
                            "probability": matches[0]["probability"]}
        lowest = min(matches, key=lambda m: m["latest_cutoff"])
        s["lowest_cutoff_college"] = {"college": lowest["college"], "branch": lowest["branch"],
                                      "cutoff": lowest["latest_cutoff"]}
    return s


def _build_option_form(matches):
    """
    MODULE 5 — generate the CAP option list. Mix some Dream picks first (low
    risk to list them high), then Moderate, then Safe / Very Safe as anchors.
    Within each tier keep the best recommendation scores.
    """
    by_chance: Dict[str, List[dict]] = {}
    for m in matches:
        by_chance.setdefault(m["chance"], []).append(m)
    for v in by_chance.values():
        v.sort(key=lambda m: m["recommendation_score"], reverse=True)

    ordered = []
    for tier in ["Dream", "Moderate", "Safe", "Very Safe", "Risky"]:
        ordered.extend(by_chance.get(tier, []))

    form = []
    for i, m in enumerate(ordered[:60], 1):
        form.append({
            "preference": i,
            "college_code": m["college_code"],
            "college": m["college"],
            "branch": m["branch"],
            "chance": m["chance"],
            "probability": m["probability"],
            "latest_cutoff": m["latest_cutoff"],
        })
    return form
