"""Pydantic request/response schemas (V2)."""
from __future__ import annotations

from typing import List, Optional
from pydantic import BaseModel, Field

from .admission_types import (ADMISSION_TYPES, code_from_input, label_of,
                              score_kind)

# Back-compat exports (now sourced from the registry).
ADMISSION_TYPE_MAP = {meta["label"]: code for code, meta in ADMISSION_TYPES.items()}
ADMISSION_TYPE_MAP["Pharmacy"] = "FE_PHARMACY"
ADMISSION_TYPE_LABELS = {code: meta["label"] for code, meta in ADMISSION_TYPES.items()}


def admission_code(label_or_code: str) -> str:
    """Resolve a label/legacy-code/code to a canonical code (lenient input path)."""
    return code_from_input(label_or_code)


class RegisterRequest(BaseModel):
    email: str
    password: str = Field(..., min_length=6)
    name: Optional[str] = None


class LoginRequest(BaseModel):
    email: str
    password: str


class VerifyEmailRequest(BaseModel):
    token: str


class PasswordResetRequest(BaseModel):
    email: str


class PasswordResetConfirm(BaseModel):
    token: str
    new_password: str = Field(..., min_length=6)


class ApprovePaymentRequest(BaseModel):
    premium_days: Optional[int] = None
    note: Optional[str] = None


class RejectPaymentRequest(BaseModel):
    reason: str = Field(..., min_length=1)


class StudentProfile(BaseModel):
    # identity / contact
    candidate_name: str = "Candidate"
    mobile: Optional[str] = None
    email: Optional[str] = None
    application_id: Optional[str] = None

    # core admission inputs
    admission_type: str = "First Year Engineering"
    percentile: float = Field(0, ge=0, le=100)   # CET percentile (used for FE/PHARM/MBA/MCA)
    cet_score: Optional[float] = None
    gender: str = "All"
    category: str = "OPEN"
    sub_category: Optional[str] = None           # PWD / Defence / TFWS / Orphan (display)
    candidate_type: str = "Maharashtra"
    home_university: Optional[str] = None
    region: Optional[str] = None
    admission_route: str = "MHT CET"             # FE Engineering: MHT CET | All India

    # special-seat eligibility flags (control which seat types are shown)
    minority: bool = False
    tfws: bool = False
    defence: bool = False
    ews: bool = False
    pwd: bool = False

    # DSE / diploma details
    diploma_percentage: Optional[float] = Field(None, ge=0, le=100)
    diploma_college: Optional[str] = None
    diploma_board: Optional[str] = None          # MSBTE / Autonomous / Other
    diploma_branch: Optional[str] = None
    diploma_year: Optional[str] = None           # year of passing

    # preferences
    preferred_degree: str = "B.Tech"
    preferred_branches: List[str] = []
    preferred_locations: List[str] = []
    college_type: str = "Any"
    budget: Optional[float] = None
    hostel_required: bool = False
    priority: str = "Balanced"
    academic_year: Optional[str] = None

    @property
    def adm_code(self) -> str:
        return admission_code(self.admission_type)

    @property
    def score(self) -> float:
        """The metric compared against cutoffs, decided by the registry's
        score_kind: diploma aggregate % for DSE-type, CET percentile otherwise."""
        if score_kind(self.adm_code) == "diploma_pct":
            return float(self.diploma_percentage or 0)
        return float(self.percentile or 0)
