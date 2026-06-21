"""
MODULE 10 — Professional Excel report generator.

Produces CAP_Admission_Report.xlsx with the 9 prescribed sheets, conditional
formatting, frozen headers, auto column widths and colour-coded probability.
"""
from __future__ import annotations

import io
from datetime import datetime
from typing import List

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

HEADER_FILL = PatternFill("solid", fgColor="1F2937")
HEADER_FONT = Font(bold=True, color="FFFFFF", size=11)
TITLE_FONT = Font(bold=True, size=16, color="1F2937")
SUB_FONT = Font(italic=True, size=10, color="6B7280")
THIN = Side(style="thin", color="D1D5DB")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

CHANCE_FILL = {
    "Very Safe": PatternFill("solid", fgColor="BBF7D0"),
    "Safe": PatternFill("solid", fgColor="D9F99D"),
    "Moderate": PatternFill("solid", fgColor="FEF08A"),
    "Risky": PatternFill("solid", fgColor="FED7AA"),
    "Dream": PatternFill("solid", fgColor="FECACA"),
}

RESULT_HEADERS = ["Rank", "College", "Code", "Branch", "City", "Latest Cutoff",
                  "Your %ile", "Gap", "Chance", "Probability %", "Rec. Score",
                  "Confidence %", "Predicted Next", "Trend"]


def _style_header(ws, row=1, ncols=14):
    for c in range(1, ncols + 1):
        cell = ws.cell(row=row, column=c)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER
    # use a coordinate string (not ws.cell) so we don't materialise a blank row
    ws.freeze_panes = f"A{row + 1}"


def _autofit(ws):
    for col in ws.columns:
        length = 10
        letter = None
        for cell in col:
            if cell.value is not None:
                letter = cell.column_letter
                length = max(length, len(str(cell.value)) + 2)
        if letter:
            ws.column_dimensions[letter].width = min(length, 48)


BAND_FILL = {
    "Safe": PatternFill("solid", fgColor="BBF7D0"),
    "Moderate": PatternFill("solid", fgColor="FEF08A"),
    "Dream": PatternFill("solid", fgColor="FECACA"),
}


def _write_match_sheet(ws, matches: List[dict], rounds: List[str]):
    base = ["Rank", "College", "Code", "Branch", "City", "Band", "Gap",
            "Latest Cutoff", "Your Score", "Chance", "Probability %",
            "Rec. Score", "Confidence %", "Predicted Next (est.)", "Trend"]
    headers = base + [f"CAP R{r} Cutoff" for r in rounds]
    band_col = base.index("Band") + 1
    prob_col = base.index("Probability %") + 1
    ws.append(headers)
    _style_header(ws, ncols=len(headers))
    for m in matches:
        hist = m.get("history", {})
        ws.append([
            m["rank"], m["college"], m["college_code"], m["branch"], m.get("city", ""),
            m["band"], m["gap"], m["latest_cutoff"], m["student_percentile"], m["chance"],
            m["probability"], m["recommendation_score"], m["confidence"],
            m["predicted_next_round"], m["trend"],
        ] + [hist.get(r, "") for r in rounds])
        r = ws.max_row
        bf = BAND_FILL.get(m["band"])
        if bf:
            ws.cell(row=r, column=band_col).fill = bf
            ws.cell(row=r, column=band_col).font = Font(bold=True)
        pcell = ws.cell(row=r, column=prob_col)
        pcell.fill = PatternFill("solid", fgColor=_prob_color(m["probability"]))
        pcell.font = Font(bold=True)
        for c in range(1, len(headers) + 1):
            ws.cell(row=r, column=c).border = BORDER
    _autofit(ws)


def _prob_color(p: int) -> str:
    if p >= 80:
        return "22C55E"
    if p >= 60:
        return "84CC16"
    if p >= 35:
        return "FACC15"
    return "F87171"


def _write_profile_sheet(ws, profile: dict, result: dict):
    ws["A1"] = "Student Profile"
    ws["A1"].font = TITLE_FONT
    elig = result.get("eligibility")
    fields = [
        ("Candidate Name", profile.get("candidate_name")),
        ("Mobile", profile.get("mobile")),
        ("Email", profile.get("email")),
        ("Application ID", profile.get("application_id")),
        ("Admission Type", profile.get("admission_type")),
        ("CET Percentile", profile.get("percentile")),
        ("Diploma Percentage", profile.get("diploma_percentage")),
        ("Diploma Branch", profile.get("diploma_branch")),
        ("Diploma Board", profile.get("diploma_board")),
        ("Diploma College", profile.get("diploma_college")),
        ("Year of Passing", profile.get("diploma_year")),
        ("Category", profile.get("category")),
        ("Sub Category", profile.get("sub_category")),
        ("Gender", profile.get("gender")),
        ("Admission Route", profile.get("admission_route")),
        ("Special Seats", ", ".join(
            [n for n, k in [("PWD", "pwd"), ("Defence", "defence"), ("TFWS", "tfws"),
                            ("EWS", "ews"), ("Minority", "minority")] if profile.get(k)]) or "None"),
        ("Candidate Type", profile.get("candidate_type")),
        ("Home University", profile.get("home_university")),
        ("Region", profile.get("region")),
        ("Preferred Degree", profile.get("preferred_degree")),
        ("Preferred Branches", ", ".join(profile.get("preferred_branches") or []) or "Any"),
        ("Preferred Locations", ", ".join(profile.get("preferred_locations") or []) or "Any"),
        ("College Type", profile.get("college_type")),
        ("Budget", profile.get("budget")),
        ("Hostel Required", "Yes" if profile.get("hostel_required") else "No"),
        ("Priority", profile.get("priority")),
        ("Academic Year", result.get("academic_year")),
        ("Report Generated", datetime.now().strftime("%d %b %Y, %I:%M %p")),
    ]
    if elig:
        fields.append(("DSE Eligibility", f"{elig['status']} — {elig['reason']}"))
    ws.cell(row=3, column=1, value="Field").fill = HEADER_FILL
    ws.cell(row=3, column=1).font = HEADER_FONT
    ws.cell(row=3, column=2, value="Value").fill = HEADER_FILL
    ws.cell(row=3, column=2).font = HEADER_FONT
    for i, (k, v) in enumerate(fields, start=4):
        ws.cell(row=i, column=1, value=k).font = Font(bold=True)
        ws.cell(row=i, column=2, value="" if v is None else v)
    _autofit(ws)


def build_excel(profile: dict, result: dict) -> bytes:
    wb = Workbook()
    matches = result["matches"]
    summary = result["summary"]

    # Sheet 1 — Student Profile (MODULE 12)
    _write_profile_sheet(wb.active, profile, result)
    wb.active.title = "Student Profile"

    # Sheet 2 — Executive Summary
    ws = wb.create_sheet("Executive Summary")
    ws["A1"] = "CAP Admission Intelligence Report"
    ws["A1"].font = TITLE_FONT
    ws["A2"] = f"Candidate: {profile.get('candidate_name', 'Candidate')}   |   " \
               f"Percentile: {profile.get('percentile')}   |   " \
               f"Category: {profile.get('category')}   |   " \
               f"Year: {result.get('academic_year', '')}"
    ws["A2"].font = SUB_FONT
    bands = summary.get("bands", {})
    rows = [
        ("Metric", "Value"),
        ("Admission Type", result.get("admission_type", "")),
        ("Report Generated", datetime.now().strftime("%d %b %Y, %I:%M %p")),
        ("CAP Rounds Available", ", ".join(result.get("rounds_available", [])) or "—"),
        ("Total Colleges Matched", summary["total"]),
        ("Safe (gap >= +2)", bands.get("Safe", 0)),
        ("Moderate (-2..+2)", bands.get("Moderate", 0)),
        ("Dream (< -2)", bands.get("Dream", 0)),
    ]
    if summary.get("top_college"):
        tc = summary["top_college"]
        rows.append(("Top Recommended", f"{tc['college']} — {tc['branch']} ({tc['probability']}%)"))
    if summary.get("lowest_cutoff_college"):
        lc = summary["lowest_cutoff_college"]
        rows.append(("Lowest Cutoff Match", f"{lc['college']} — {lc['branch']} ({lc['cutoff']})"))
    for i, (k, v) in enumerate(rows, start=4):
        ws.cell(row=i, column=1, value=k)
        ws.cell(row=i, column=2, value=v)
        if i == 4:
            for c in (1, 2):
                ws.cell(row=i, column=c).fill = HEADER_FILL
                ws.cell(row=i, column=c).font = HEADER_FONT
    _autofit(ws)

    rounds = result.get("rounds_available", [])

    # Sheet 3 — All Predictions (every row, ranked, with Band + Gap + history)
    _write_match_sheet(wb.create_sheet("All Predictions"), matches, rounds)

    # Sheets 4-6 — by Safe / Moderate / Dream band
    for band in ["Safe", "Moderate", "Dream"]:
        subset = [m for m in matches if m["band"] == band]
        _write_match_sheet(wb.create_sheet(band), subset, rounds)

    # Sheet 7 — Historical Cutoffs (actual stored rounds only)
    ws = wb.create_sheet("Historical Cutoffs")
    hh = ["College", "Branch", "Category"] + [f"CAP Round {r}" for r in rounds]
    ws.append(hh)
    _style_header(ws, ncols=len(hh))
    for m in matches:
        hist = m.get("history", {})
        ws.append([m["college"], m["branch"], m["category"]] + [hist.get(r, "") for r in rounds])
    _autofit(ws)

    # Sheet 8 — CAP Option Form
    ws = wb.create_sheet("CAP Option Form")
    headers = ["Preference", "Code", "College", "Branch", "Chance", "Probability %", "Cutoff"]
    ws.append(headers)
    _style_header(ws, ncols=len(headers))
    for o in result["option_form"]:
        ws.append([o["preference"], o["college_code"], o["college"], o["branch"],
                   o["chance"], o["probability"], o["latest_cutoff"]])
        r = ws.max_row
        fill = CHANCE_FILL.get(o["chance"])
        if fill:
            ws.cell(row=r, column=5).fill = fill
    _autofit(ws)

    # Sheet 9 — Trend Analysis
    ws = wb.create_sheet("Trend Analysis")
    headers = ["College", "Branch", "Movement", "Movement %", "Trend",
               "Current", "Predicted Next", "Range Low", "Range High"]
    ws.append(headers)
    _style_header(ws, ncols=len(headers))
    for t in result["trends"]:
        pred = t["prediction"]
        ws.append([t["college"], t["branch"], t["movement"], t["movement_pct"],
                   t["trend"], pred["current"], pred["expected"], pred["low"], pred["high"]])
    _autofit(ws)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
