"""
MODULE 11 — Professional PDF report.

Sections: Student Profile, Admission Type, Score/Percentile, Category Details,
Safe / Moderate / Dream colleges, Historical Cutoffs, and the report generation
date. All values come from actual stored data (run_analysis result) — no
AI-generated recommendations, no fabricated cutoffs.
"""
from __future__ import annotations

import io
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

BAND_COLORS = {
    "Safe": colors.HexColor("#16A34A"),
    "Moderate": colors.HexColor("#CA8A04"),
    "Dream": colors.HexColor("#DC2626"),
}
SECTION_CAP = 40   # rows per band section (full list lives in the Excel export)
HISTORY_CAP = 30


def _trim(s, n):
    s = str(s or "")
    return s if len(s) <= n else s[: n - 1] + "…"


def _is_dse(profile) -> bool:
    return "Direct Second Year" in (profile.get("admission_type") or "")


def build_pdf(profile: dict, result: dict) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=16 * mm, bottomMargin=14 * mm,
                            leftMargin=14 * mm, rightMargin=14 * mm)
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=styles["Title"], textColor=colors.HexColor("#1F2937"), fontSize=18)
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], textColor=colors.HexColor("#2563EB"), spaceBefore=8)
    small = ParagraphStyle("small", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#6B7280"))
    story = []

    gen = datetime.now().strftime("%d %b %Y, %I:%M %p")
    matches = result["matches"]
    s = result["summary"]
    rounds = result.get("rounds_available", [])

    # ---- Header ----
    story.append(Paragraph("CAP Admission Intelligence Report", h1))
    story.append(Paragraph(f"Report generated: <b>{gen}</b> &nbsp;|&nbsp; "
                           f"Academic Year: <b>{result.get('academic_year', '')}</b> &nbsp;|&nbsp; "
                           f"Data: actual CAP cutoffs only (no fabricated values)", small))
    story.append(Spacer(1, 8))

    # ---- Student Profile + Category Details ----
    story.append(Paragraph("Student Profile", h2))
    score_label = "Diploma Aggregate %" if _is_dse(profile) else "CET Percentile"
    score_val = profile.get("diploma_percentage") if _is_dse(profile) else profile.get("percentile")
    specials = ", ".join([n for n, k in [("PWD", "pwd"), ("Defence", "defence"), ("TFWS", "tfws"),
                                          ("EWS", "ews"), ("Minority", "minority")] if profile.get(k)]) or "None"
    prof_rows = [
        ["Candidate Name", profile.get("candidate_name") or "—", "Admission Type", profile.get("admission_type")],
        [score_label, str(score_val), "Academic Year", result.get("academic_year", "")],
        ["Category", profile.get("category"), "Sub Category", profile.get("sub_category") or "None"],
        ["Special Seats", specials, "Admission Route", profile.get("admission_route") or "—"],
        ["Home University", _trim(profile.get("home_university") or "—", 30), "Region", profile.get("region") or "—"],
        ["Candidate Type", profile.get("candidate_type") or "—", "Gender", profile.get("gender") or "All"],
    ]
    if result.get("eligibility"):
        prof_rows.append(["DSE Eligibility", result["eligibility"]["status"],
                          "Mobile / Email", _trim((profile.get("mobile") or "") + " " + (profile.get("email") or ""), 30) or "—"])
    pt = Table(prof_rows, colWidths=[34 * mm, 56 * mm, 34 * mm, 58 * mm])
    pt.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E5E7EB")),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F3F4F6")),
        ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#F3F4F6")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(pt)
    story.append(Spacer(1, 10))

    # ---- Classification summary (Safe / Moderate / Dream) ----
    bands = s.get("bands", {})
    bsum = [["Matched", "Safe", "Moderate", "Dream"],
            [s["total"], bands.get("Safe", 0), bands.get("Moderate", 0), bands.get("Dream", 0)]]
    bt = Table(bsum, colWidths=[44 * mm] * 4)
    bt.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F2937")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("FONTSIZE", (0, 0), (-1, 0), 9), ("FONTSIZE", (0, 1), (-1, 1), 14),
        ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D1D5DB")),
        ("TEXTCOLOR", (1, 1), (1, 1), BAND_COLORS["Safe"]),
        ("TEXTCOLOR", (2, 1), (2, 1), BAND_COLORS["Moderate"]),
        ("TEXTCOLOR", (3, 1), (3, 1), BAND_COLORS["Dream"]),
        ("TOPPADDING", (0, 1), (-1, 1), 6), ("BOTTOMPADDING", (0, 1), (-1, 1), 6),
    ]))
    story.append(bt)
    story.append(Paragraph("Classification rule: gap = your score − latest actual cutoff. "
                           "Safe gap ≥ +2 · Moderate −2 to +2 · Dream &lt; −2.", small))
    story.append(Spacer(1, 6))

    # ---- Safe / Moderate / Dream sections ----
    by_band = {"Safe": [], "Moderate": [], "Dream": []}
    for m in matches:
        by_band.get(m["band"], by_band["Dream"]).append(m)
    for band in ["Safe", "Moderate", "Dream"]:
        rows = sorted(by_band[band], key=lambda m: m["recommendation_score"], reverse=True)
        story.append(Paragraph(f"{band} Colleges ({len(rows)})", h2))
        if not rows:
            story.append(Paragraph("None in this band.", small)); continue
        data = [["#", "College", "Branch", "City", "Cutoff", "Gap", "Prob %"]]
        for i, m in enumerate(rows[:SECTION_CAP], 1):
            data.append([i, _trim(m["college"], 34), _trim(m["branch"], 24), _trim(m.get("city") or "", 12),
                         m["latest_cutoff"], f'{m["gap"]:+.2f}', m["probability"]])
        t = Table(data, colWidths=[8 * mm, 54 * mm, 40 * mm, 22 * mm, 16 * mm, 14 * mm, 14 * mm], repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), BAND_COLORS[band]),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTSIZE", (0, 0), (-1, -1), 7.5),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E5E7EB")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F9FAFB")]),
        ]))
        story.append(t)
        if len(rows) > SECTION_CAP:
            story.append(Paragraph(f"… showing top {SECTION_CAP} of {len(rows)} (full list in Excel export).", small))
        story.append(Spacer(1, 6))

    # ---- Historical Cutoffs ----
    story.append(Paragraph(f"Historical Cutoffs — actual stored CAP rounds ({', '.join(rounds) or '—'})", h2))
    hhead = ["College", "Branch", "Cat"] + [f"R{r}" for r in rounds]
    hdata = [hhead]
    for m in matches[:HISTORY_CAP]:
        row = [_trim(m["college"], 30), _trim(m["branch"], 22), m["category"]]
        row += [(f'{m["history"][r]:.2f}' if m.get("history", {}).get(r) is not None else "—") for r in rounds]
        hdata.append(row)
    base_w = 56 + 40 + 12
    rw = max(10, (176 - base_w) / max(1, len(rounds)))
    htbl = Table(hdata, colWidths=[56 * mm, 40 * mm, 12 * mm] + [rw * mm] * len(rounds), repeatRows=1)
    htbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F2937")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E5E7EB")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F9FAFB")]),
    ]))
    story.append(htbl)
    story.append(Spacer(1, 4))
    story.append(Paragraph(f"Showing top {min(HISTORY_CAP, len(matches))} matched colleges. "
                           "Historical values are actual ingested cutoffs — not predictions.", small))

    doc.build(story)
    return buf.getvalue()
