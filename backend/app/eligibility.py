"""
MODULE 7 — DSE (Direct Second Year Engineering) eligibility engine.

Encodes the Maharashtra DTE DSE eligibility rules:
  * Minimum diploma aggregate: 45% for OPEN/General, 40% for reserved/backward
    categories (SC/ST/VJ/NT/OBC/SBC/EWS) — as per the published CAP rule book.
  * Home-university preference applies to Maharashtra-domicile candidates.

Returns a status of "Eligible" / "Possibly Eligible" / "Not Eligible" plus a
human-readable reason and the rules that were checked.
"""
from __future__ import annotations

RESERVED = {"OBC", "EWS", "SC", "ST", "VJ", "NT-A", "NT-B", "NT-C", "NT-D", "SBC"}


def dse_min_percentage(category: str) -> float:
    return 40.0 if category.upper() in RESERVED else 45.0


def check_dse_eligibility(profile) -> dict:
    """profile is a StudentProfile-like object."""
    checks = []
    diploma = profile.diploma_percentage
    category = (profile.category or "OPEN").upper()
    min_req = dse_min_percentage(category)

    if diploma is None:
        return {
            "status": "Not Eligible",
            "reason": "Diploma percentage is required for Direct Second Year admission.",
            "min_required": min_req,
            "checks": [{"rule": "Diploma percentage provided", "passed": False}],
        }

    # rule 1: minimum aggregate
    pass_min = diploma >= min_req
    checks.append({
        "rule": f"Minimum diploma aggregate ≥ {min_req}% ({'reserved' if category in RESERVED else 'open'} category)",
        "passed": pass_min,
        "detail": f"You have {diploma}%",
    })

    # rule 2: borderline band (within 1% of the cutoff → possibly eligible on revaluation/relaxation)
    borderline = (not pass_min) and (min_req - diploma <= 1.0)

    # rule 3: candidate type / home university note (informational)
    checks.append({
        "rule": "Maharashtra domicile / home-university benefit",
        "passed": profile.candidate_type == "Maharashtra",
        "detail": profile.home_university or "—",
    })

    if pass_min:
        status = "Eligible"
        reason = (f"Diploma aggregate {diploma}% meets the {min_req}% minimum for "
                  f"{category}. You are eligible to participate in DSE CAP.")
    elif borderline:
        status = "Possibly Eligible"
        reason = (f"Diploma aggregate {diploma}% is just below the {min_req}% minimum. "
                  f"Eligibility may apply after rounding/category benefits — verify with DTE.")
    else:
        status = "Not Eligible"
        reason = (f"Diploma aggregate {diploma}% is below the required {min_req}% "
                  f"for {category} category DSE admission.")

    return {"status": status, "reason": reason, "min_required": min_req, "checks": checks}


def eligibility_for(profile) -> dict | None:
    """Diploma-based (DSE-style) admission types have a formal eligibility gate."""
    from .admission_types import score_kind
    if score_kind(profile.adm_code) == "diploma_pct":
        return check_dse_eligibility(profile)
    return None
