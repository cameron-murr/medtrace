"""
medtrace.renderers.xlsx_renderer
----------------------------------
Renders a TraceabilityMatrix to a formatted Excel workbook (.xlsx).

The workbook contains three sheets:
  1. RTM          — main traceability matrix, one row per requirement
  2. Test Cases   — full test case inventory with result status
  3. Risk Controls — full risk control inventory

Conditional formatting highlights uncovered requirements (red) and
failing test cases (orange) so the document is immediately actionable
when opened in Excel or uploaded to SharePoint/Google Sheets.

Suitable for regulatory teams who live in Excel and need a
stakeholder-ready deliverable without HTML/PDF tooling.
"""

from __future__ import annotations

import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import (
    Alignment,
    Border,
    Font,
    PatternFill,
    Side,
)
from openpyxl.utils import get_column_letter

from ..matrix import TraceabilityMatrix
from ..models import TestResult, TraceStatus

# ── palette ───────────────────────────────────────────────────────────────────

_BLUE       = "1A5276"
_BLUE_LIGHT = "D6EAF8"
_GREEN      = "1A7F4B"
_GREEN_LIGHT= "D5F5E3"
_RED        = "C0392B"
_RED_LIGHT  = "FADBD8"
_ORANGE     = "D68910"
_ORANGE_LIGHT="FEF9E7"
_GREY       = "566573"
_GREY_LIGHT = "F4F6F7"
_WHITE      = "FFFFFF"
_BORDER_COL = "D5D8DC"

# ── style helpers ─────────────────────────────────────────────────────────────

def _fill(hex_color: str) -> PatternFill:
    return PatternFill("solid", fgColor=hex_color)

def _font(bold=False, color=None, size=10) -> Font:
    return Font(bold=bold, color=color or "000000", size=size)

def _border() -> Border:
    thin = Side(style="thin", color=_BORDER_COL)
    return Border(left=thin, right=thin, top=thin, bottom=thin)

def _wrap_align(horizontal="left") -> Alignment:
    return Alignment(wrap_text=True, vertical="top", horizontal=horizontal)

def _apply_header(ws, row: int, values: list[str]) -> None:
    for col, val in enumerate(values, 1):
        cell = ws.cell(row=row, column=col, value=val)
        cell.fill   = _fill(_BLUE)
        cell.font   = _font(bold=True, color=_WHITE, size=10)
        cell.border = _border()
        cell.alignment = Alignment(wrap_text=False, vertical="center", horizontal="left")

def _set_col_widths(ws, widths: list[int]) -> None:
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w

def _freeze(ws, cell: str = "A2") -> None:
    ws.freeze_panes = cell

# ── sheet 1: RTM ─────────────────────────────────────────────────────────────

_RTM_HEADERS = [
    "Req ID", "Type", "Title", "Description", "Source",
    "Parent", "Test Cases", "Test Results", "Risk Controls", "Coverage",
    "Notes",
]
_RTM_WIDTHS = [10, 12, 28, 45, 22, 10, 22, 22, 18, 12, 30]

_RESULT_COLORS = {
    TestResult.PASS:    _GREEN_LIGHT,
    TestResult.FAIL:    _RED_LIGHT,
    TestResult.BLOCKED: _ORANGE_LIGHT,
    TestResult.NOT_RUN: _GREY_LIGHT,
}

def _build_rtm_sheet(ws, matrix: TraceabilityMatrix) -> None:
    ws.title = "RTM"
    _apply_header(ws, 1, _RTM_HEADERS)
    _freeze(ws)

    for r, row in enumerate(matrix.rows, start=2):
        req = row.requirement

        tc_ids     = ", ".join(tc.id for tc in row.test_cases)
        tc_results = ", ".join(f"{tc.id}:{tc.result.value}" for tc in row.test_cases)
        if row.dangling_test_ids:
            tc_ids     += ("  " if tc_ids else "") + "⚠ " + ", ".join(row.dangling_test_ids)
            tc_results += ("  " if tc_results else "") + "⚠ missing: " + ", ".join(row.dangling_test_ids)

        rc_ids = ", ".join(rc.id for rc in row.risk_controls)
        if row.dangling_risk_ids:
            rc_ids += ("  " if rc_ids else "") + "⚠ " + ", ".join(row.dangling_risk_ids)

        values = [
            req.id,
            req.req_type.value,
            req.title,
            req.description,
            req.source,
            req.parent_id or "",
            tc_ids,
            tc_results,
            rc_ids,
            row.trace_status.value,
            req.notes,
        ]

        # Row background based on coverage
        if row.trace_status == TraceStatus.UNCOVERED:
            row_fill = _fill(_RED_LIGHT)
        elif row.has_failing_test:
            row_fill = _fill(_ORANGE_LIGHT)
        elif r % 2 == 0:
            row_fill = _fill(_GREY_LIGHT)
        else:
            row_fill = _fill(_WHITE)

        for c, val in enumerate(values, 1):
            cell = ws.cell(row=r, column=c, value=val)
            cell.fill      = row_fill
            cell.border    = _border()
            cell.alignment = _wrap_align()
            cell.font      = _font(size=9)

        # Bold req ID
        ws.cell(row=r, column=1).font = _font(bold=True, color=_BLUE, size=9)

        # Colour coverage cell text
        cov_cell = ws.cell(row=r, column=10)
        if row.trace_status == TraceStatus.COVERED:
            cov_cell.font = _font(bold=True, color=_GREEN, size=9)
        elif row.trace_status == TraceStatus.UNCOVERED:
            cov_cell.font = _font(bold=True, color=_RED, size=9)

        ws.row_dimensions[r].height = 48

    _set_col_widths(ws, _RTM_WIDTHS)


# ── sheet 2: test cases ───────────────────────────────────────────────────────

_TC_HEADERS = ["TC ID", "Title", "Description", "Result", "Protocol Ref", "Notes", "Linked?"]
_TC_WIDTHS  = [10, 30, 50, 12, 18, 35, 10]

def _build_tc_sheet(ws, matrix: TraceabilityMatrix) -> None:
    ws.title = "Test Cases"
    _apply_header(ws, 1, _TC_HEADERS)
    _freeze(ws)

    # Build set of all referenced TC IDs for the "Linked?" column
    linked_ids = {tc.id for row in matrix.rows for tc in row.test_cases}

    # Gather all test cases: linked first (from rows), then unlinked
    all_tcs = []
    seen = set()
    for row in matrix.rows:
        for tc in row.test_cases:
            if tc.id not in seen:
                all_tcs.append(tc)
                seen.add(tc.id)
    for tc in matrix.unlinked_test_cases:
        if tc.id not in seen:
            all_tcs.append(tc)

    for r, tc in enumerate(all_tcs, start=2):
        linked = tc.id in linked_ids
        result_fill = _fill(_RESULT_COLORS.get(tc.result, _GREY_LIGHT))

        values = [tc.id, tc.title, tc.description,
                  tc.result.value, tc.protocol_ref, tc.notes,
                  "Yes" if linked else "No — unlinked"]

        for c, val in enumerate(values, 1):
            cell = ws.cell(row=r, column=c, value=val)
            cell.border    = _border()
            cell.alignment = _wrap_align()
            cell.font      = _font(size=9)
            if c == 4:  # Result column
                cell.fill = result_fill
            elif r % 2 == 0:
                cell.fill = _fill(_GREY_LIGHT)
            else:
                cell.fill = _fill(_WHITE)

        ws.cell(row=r, column=1).font = _font(bold=True, color=_BLUE, size=9)
        ws.row_dimensions[r].height = 36

    _set_col_widths(ws, _TC_WIDTHS)


# ── sheet 3: risk controls ────────────────────────────────────────────────────

_RC_HEADERS = [
    "RC ID", "Hazard", "Control Measure", "Control Type",
    "Residual Risk", "Verification Ref", "Notes", "Linked?",
]
_RC_WIDTHS = [10, 35, 45, 18, 30, 16, 30, 10]

def _build_rc_sheet(ws, matrix: TraceabilityMatrix) -> None:
    ws.title = "Risk Controls"
    _apply_header(ws, 1, _RC_HEADERS)
    _freeze(ws)

    linked_rc_ids = {rc.id for row in matrix.rows for rc in row.risk_controls}

    all_rcs = []
    seen = set()
    for row in matrix.rows:
        for rc in row.risk_controls:
            if rc.id not in seen:
                all_rcs.append(rc)
                seen.add(rc.id)
    for rc in matrix.unlinked_risk_controls:
        if rc.id not in seen:
            all_rcs.append(rc)

    for r, rc in enumerate(all_rcs, start=2):
        linked = rc.id in linked_rc_ids
        values = [
            rc.id, rc.hazard, rc.control_measure, rc.control_type,
            rc.residual_risk, rc.verification_ref, rc.notes,
            "Yes" if linked else "No — unlinked",
        ]

        for c, val in enumerate(values, 1):
            cell = ws.cell(row=r, column=c, value=val)
            cell.border    = _border()
            cell.alignment = _wrap_align()
            cell.font      = _font(size=9)
            if r % 2 == 0:
                cell.fill = _fill(_GREY_LIGHT)
            else:
                cell.fill = _fill(_WHITE)
            if not linked:
                cell.fill = _fill(_ORANGE_LIGHT)

        ws.cell(row=r, column=1).font = _font(bold=True, color=_BLUE, size=9)
        ws.row_dimensions[r].height = 48

    _set_col_widths(ws, _RC_WIDTHS)


# ── sheet 4: summary ──────────────────────────────────────────────────────────

def _build_summary_sheet(ws, matrix: TraceabilityMatrix) -> None:
    ws.title = "Summary"
    stats = matrix.stats

    rows = [
        ("Project",              matrix.project_name),
        ("Generated",            datetime.datetime.now().strftime("%Y-%m-%d %H:%M")),
        ("Regulatory Basis",     "21 CFR 820.30 · ISO 13485:2016 §7.3 · ISO 14971:2019"),
        ("",                     ""),
        ("Total Requirements",   stats.total),
        ("Covered",              stats.covered),
        ("Uncovered",            stats.uncovered),
        ("Coverage %",           f"{stats.coverage_pct}%"),
        ("All Tests Pass",       stats.all_pass),
        ("Has Failing Tests",    stats.has_fail),
        ("Dangling Links",       stats.dangling_link_count),
        ("Unlinked Test Cases",  len(matrix.unlinked_test_cases)),
        ("Unlinked Risk Controls", len(matrix.unlinked_risk_controls)),
    ]

    for r, (label, value) in enumerate(rows, start=1):
        lc = ws.cell(row=r, column=1, value=label)
        vc = ws.cell(row=r, column=2, value=value)
        if label:
            lc.font = _font(bold=True, size=10)
        vc.font = _font(size=10)
        if label in ("Uncovered", "Dangling Links") and value and value != 0:
            vc.fill = _fill(_RED_LIGHT)
            vc.font = _font(bold=True, color=_RED, size=10)
        if label == "Coverage %":
            pct = stats.coverage_pct
            vc.fill = _fill(_GREEN_LIGHT if pct == 100 else _ORANGE_LIGHT if pct >= 80 else _RED_LIGHT)

    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["B"].width = 55


# ── main entry point ──────────────────────────────────────────────────────────

def render_xlsx(matrix: TraceabilityMatrix, output_path: str | Path) -> Path:
    """
    Render the traceability matrix to a formatted Excel workbook.

    Sheets: Summary, RTM, Test Cases, Risk Controls.

    Parameters
    ----------
    matrix : TraceabilityMatrix
    output_path : str or Path

    Returns
    -------
    Path
        Resolved path of the written file.
    """
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    wb = Workbook()
    # openpyxl creates a default "Sheet" — rename and use for Summary
    ws_summary = wb.active
    _build_summary_sheet(ws_summary, matrix)

    _build_rtm_sheet(wb.create_sheet(), matrix)
    _build_tc_sheet(wb.create_sheet(), matrix)
    _build_rc_sheet(wb.create_sheet(), matrix)

    wb.save(str(out))
    return out.resolve()
