"""
Admission-type registry — the single source of truth for every admission type
the platform supports.

Adding a new type later (e.g. MBA) is a one-line change here plus a parser; no
other module hardcodes the list. ``score_kind`` tells the engine which metric to
compare against cutoffs (CET percentile vs diploma aggregate %).
"""
from __future__ import annotations

# code -> metadata
ADMISSION_TYPES = {
    "FE_ENGINEERING":  {"label": "First Year Engineering",          "score_kind": "percentile", "active": True,  "order": 1},
    "DSE_ENGINEERING": {"label": "Direct Second Year Engineering",  "score_kind": "diploma_pct", "active": True,  "order": 2},
    "FE_PHARMACY":     {"label": "First Year Pharmacy",             "score_kind": "percentile", "active": True,  "order": 3},
    # Future-ready (architecture only — inactive until data + parser exist):
    "DSE_PHARMACY":    {"label": "Direct Second Year Pharmacy",     "score_kind": "diploma_pct", "active": False, "order": 4},
    "MBA":             {"label": "MBA",                             "score_kind": "percentile", "active": False, "order": 5},
    "MCA":             {"label": "MCA",                             "score_kind": "percentile", "active": False, "order": 6},
}

# Legacy v2 codes -> new namespaced codes (for DB migration + back-compat input).
LEGACY_CODE_MAP = {"FE": "FE_ENGINEERING", "DSE": "DSE_ENGINEERING", "PHARM": "FE_PHARMACY"}

# Accept both new labels and the old short label "Pharmacy".
_LABELS = {meta["label"]: code for code, meta in ADMISSION_TYPES.items()}
_LABELS["Pharmacy"] = "FE_PHARMACY"

DEFAULT_CODE = "FE_ENGINEERING"


def normalize_code(value: str | None) -> str | None:
    """Resolve a code / legacy code / label to a canonical code, or None if unknown."""
    if not value:
        return None
    v = str(value).strip()
    if v in ADMISSION_TYPES:
        return v
    if v in LEGACY_CODE_MAP:
        return LEGACY_CODE_MAP[v]
    if v in _LABELS:
        return _LABELS[v]
    return None


def code_from_input(value: str | None) -> str:
    """Lenient resolver for user/profile input — falls back to the default type."""
    return normalize_code(value) or DEFAULT_CODE


def require_code(value: str | None) -> str:
    """Strict resolver for the data-access layer. Raises on missing/unknown so no
    query can ever run without an explicit, valid admission type (isolation)."""
    code = normalize_code(value)
    if code is None:
        raise ValueError(
            f"Admission type is required and must be valid; got {value!r}. "
            f"Known: {sorted(ADMISSION_TYPES)}"
        )
    return code


def label_of(code: str) -> str:
    c = normalize_code(code)
    return ADMISSION_TYPES[c]["label"] if c else str(code)


def score_kind(code: str) -> str:
    c = normalize_code(code)
    return ADMISSION_TYPES[c]["score_kind"] if c else "percentile"


def active_types() -> list[dict]:
    return [
        {"code": code, **{k: meta[k] for k in ("label", "score_kind", "active", "order")}}
        for code, meta in sorted(ADMISSION_TYPES.items(), key=lambda kv: kv[1]["order"])
        if meta["active"]
    ]
