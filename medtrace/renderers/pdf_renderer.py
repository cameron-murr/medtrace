"""
medtrace.renderers.pdf_renderer
--------------------------------
Renders a TraceabilityMatrix to a formatted PDF using ReportLab.
Produces a document suitable for inclusion in a Design History File (DHF)
or Technical File under 21 CFR 820.30 / ISO 13485.
"""

from __future__ import annotations

import datetime
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from ..matrix import TraceabilityMatrix
from ..models import TestResult, TraceStatus

# ── colour palette ────────────────────────────────────────────────────────────

BLUE        = colors.HexColor("#1a5276")
BLUE_LIGHT  = colors.HexColor("#d6eaf8")
GREEN       = colors.HexColor("#1a7f4b")
GREEN_LIGHT = colors.HexColor("#d5f5e3")
RED         = colors.HexColor("#c0392b")
RED_LIGHT   = colors.HexColor("#fadbd8")
ORANGE      = colors.HexColor("#d68910")
ORANGE_LIGHT= colors.HexColor("#fef9e7")
GREY        = colors.HexColor("#566573")
GREY_LIGHT  = colors.HexColor("#f4f6f7")
WHITE       = colors.white
BORDER      = colors.HexColor("#d5d8dc")

# ── styles ────────────────────────────────────────────────────────────────────

_base = getSampleStyleSheet()

STYLE_TITLE = ParagraphStyle(
    "MedTitle", parent=_base["Title"],
    fontSize=18, textColor=BLUE, spaceAfter=4,
)
STYLE_SUBTITLE = ParagraphStyle(
    "MedSubtitle", parent=_base["Normal"],
    fontSize=11, textColor=GREY, spaceAfter=2,
)
STYLE_META = ParagraphStyle(
    "MedMeta", parent=_base["Normal"],
    fontSize=8, textColor=GREY, spaceAfter=16,
)
STYLE_SECTION = ParagraphStyle(
    "MedSection", parent=_base["Heading2"],
    fontSize=12, textColor=BLUE, spaceBefore=18, spaceAfter=6,
    borderPad=2,
)
STYLE_CELL = ParagraphStyle(
    "MedCell", parent=_base["Normal"],
    fontSize=8, leading=11,
)
STYLE_CELL_BOLD = ParagraphStyle(
    "MedCellBold", parent=STYLE_CELL,
    fontName="Helvetica-Bold", textColor=BLUE,
)
STYLE_WARN = ParagraphStyle(
    "MedWarn", parent=_base["Normal"],
    fontSize=9, textColor=colors.HexColor("#7d6608"),
    backColor=ORANGE_LIGHT, borderPad=6, spaceBefore=6, spaceAfter=6,
)

# ── helper: coloured pill text ────────────────────────────────────────────────

def _result_color(result: TestResult) -> tuple[colors.Color, colors.Color]:
    """Return (background, foreground) for a test result badge."""
    return {
        TestResult.PASS:    (GREEN_LIGHT,  GREEN),
        TestResult.FAIL:    (RED_LIGHT,    RED),
        TestResult.BLOCKED: (ORANGE_LIGHT, ORANGE),
        TestResult.NOT_RUN: (GREY_LIGHT,   GREY),
    }.get(result, (GREY_LIGHT, GREY))


def _tc_cell(test_cases, dangling_ids) -> Paragraph:
    if not test_cases and not dangling_ids:
        return Paragraph("—", STYLE_CELL)
    parts = []
    for tc in test_cases:
        parts.append(f"<b>{tc.id}</b>: {tc.result.value}")
    for tid in dangling_ids:
        parts.append(f"⚠ {tid} (not found)")
    return Paragraph("<br/>".join(parts), STYLE_CELL)


def _rc_cell(risk_controls, dangling_ids) -> Paragraph:
    if not risk_controls and not dangling_ids:
        return Paragraph("—", STYLE_CELL)
    parts = [rc.id for rc in risk_controls] + [f"⚠ {rid}" for rid in dangling_ids]
    return Paragraph(", ".join(parts), STYLE_CELL)


def _status_color(status: TraceStatus) -> colors.Color:
    return {
        TraceStatus.COVERED:   GREEN,
        TraceStatus.UNCOVERED: RED,
        TraceStatus.PARTIAL:   ORANGE,
    }.get(status, GREY)


# ── page header/footer callbacks ──────────────────────────────────────────────

class _PageDecorator:
    def __init__(self, project_name: str, generated_at: str):
        self.project_name = project_name
        self.generated_at = generated_at

    def __call__(self, canvas, doc):
        canvas.saveState()
        w, h = canvas._pagesize

        # Header bar
        canvas.setFillColor(BLUE)
        canvas.rect(0, h - 36, w, 36, fill=1, stroke=0)
        canvas.setFillColor(WHITE)
        canvas.setFont("Helvetica-Bold", 10)
        canvas.drawString(0.4 * inch, h - 22, self.project_name)
        canvas.setFont("Helvetica", 8)
        canvas.drawRightString(w - 0.4 * inch, h - 22, "Requirements Traceability Matrix")

        # Footer
        canvas.setFillColor(GREY)
        canvas.setFont("Helvetica", 7)
        canvas.drawString(
            0.4 * inch, 0.3 * inch,
            f"Generated {self.generated_at}  ·  medtrace  ·  "
            "21 CFR 820.30 · ISO 13485:2016 §7.3 · ISO 14971:2019"
        )
        canvas.drawRightString(
            w - 0.4 * inch, 0.3 * inch,
            f"Page {doc.page}"
        )
        canvas.restoreState()


# ── summary table ─────────────────────────────────────────────────────────────

def _build_summary_table(matrix: TraceabilityMatrix) -> Table:
    stats = matrix.stats
    data = [
        [
            Paragraph(f'<font color="#1a5276"><b>{stats.total}</b></font><br/><font size="7">REQUIREMENTS</font>', STYLE_CELL),
            Paragraph(f'<font color="#1a7f4b"><b>{stats.covered}</b></font><br/><font size="7">COVERED</font>', STYLE_CELL),
            Paragraph(f'<font color="#c0392b"><b>{stats.uncovered}</b></font><br/><font size="7">UNCOVERED</font>', STYLE_CELL),
            Paragraph(f'<font color="#1a7f4b"><b>{stats.coverage_pct}%</b></font><br/><font size="7">COVERAGE</font>', STYLE_CELL),
            Paragraph(f'<font color="#1a7f4b"><b>{stats.all_pass}</b></font><br/><font size="7">ALL PASS</font>', STYLE_CELL),
            Paragraph(f'<font color="#c0392b"><b>{stats.has_fail}</b></font><br/><font size="7">HAS FAILURES</font>', STYLE_CELL),
        ]
    ]
    t = Table(data, colWidths=[1.3 * inch] * 6)
    t.setStyle(TableStyle([
        ("BOX",       (0, 0), (-1, -1), 0.5, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("BACKGROUND",(0, 0), (-1, -1), GREY_LIGHT),
        ("ALIGN",     (0, 0), (-1, -1), "CENTER"),
        ("VALIGN",    (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING",(0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("FONTSIZE",  (0, 0), (-1, -1), 14),
    ]))
    return t


# ── main matrix table ─────────────────────────────────────────────────────────

_COL_WIDTHS = [0.75*inch, 0.75*inch, 1.4*inch, 2.3*inch, 1.1*inch, 0.6*inch, 1.5*inch, 0.9*inch, 0.75*inch]

_HEADER_LABELS = ["Req ID", "Type", "Title", "Description", "Source", "Parent", "Test Cases", "Risk Controls", "Coverage"]

def _build_matrix_table(matrix: TraceabilityMatrix) -> Table:
    header = [Paragraph(f"<b>{h}</b>", ParagraphStyle("hdr", parent=STYLE_CELL, textColor=WHITE)) for h in _HEADER_LABELS]
    rows = [header]

    for i, row in enumerate(matrix.rows):
        req = row.requirement
        status_color = _status_color(row.trace_status)
        rows.append([
            Paragraph(req.id, STYLE_CELL_BOLD),
            Paragraph(req.req_type.value, STYLE_CELL),
            Paragraph(f"<b>{req.title}</b>", STYLE_CELL),
            Paragraph(req.description, STYLE_CELL),
            Paragraph(req.source or "—", STYLE_CELL),
            Paragraph(req.parent_id or "—", STYLE_CELL),
            _tc_cell(row.test_cases, row.dangling_test_ids),
            _rc_cell(row.risk_controls, row.dangling_risk_ids),
            Paragraph(
                f'<font color="#{status_color.hexval()[2:]}"><b>{row.trace_status.value}</b></font>',
                STYLE_CELL
            ),
        ])

    t = Table(rows, colWidths=_COL_WIDTHS, repeatRows=1)

    style_cmds = [
        # Header row
        ("BACKGROUND",    (0, 0), (-1, 0), BLUE),
        ("TEXTCOLOR",     (0, 0), (-1, 0), WHITE),
        ("FONTNAME",      (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE",      (0, 0), (-1, 0), 8),
        ("TOPPADDING",    (0, 0), (-1, 0), 6),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 6),
        # Data rows
        ("FONTSIZE",      (0, 1), (-1, -1), 7),
        ("TOPPADDING",    (0, 1), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 1), (-1, -1), 4),
        ("VALIGN",        (0, 0), (-1, -1), "TOP"),
        ("BOX",           (0, 0), (-1, -1), 0.5, BORDER),
        ("INNERGRID",     (0, 0), (-1, -1), 0.25, BORDER),
        ("ROWBACKGROUNDS",(0, 1), (-1, -1), [WHITE, GREY_LIGHT]),
    ]

    # Highlight uncovered rows
    for i, row in enumerate(matrix.rows, start=1):
        if row.trace_status == TraceStatus.UNCOVERED:
            style_cmds.append(("BACKGROUND", (0, i), (-1, i), RED_LIGHT))
        elif row.has_failing_test:
            style_cmds.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#fdf2f2")))

    t.setStyle(TableStyle(style_cmds))
    return t


# ── unlinked tables ───────────────────────────────────────────────────────────

def _build_unlinked_tc_table(matrix: TraceabilityMatrix) -> Table:
    header = [Paragraph(f"<b>{h}</b>", ParagraphStyle("hdr", parent=STYLE_CELL, textColor=WHITE))
              for h in ["TC ID", "Title", "Result", "Protocol Ref", "Notes"]]
    rows = [header]
    for tc in matrix.unlinked_test_cases:
        rows.append([
            Paragraph(tc.id, STYLE_CELL_BOLD),
            Paragraph(tc.title, STYLE_CELL),
            Paragraph(tc.result.value, STYLE_CELL),
            Paragraph(tc.protocol_ref or "—", STYLE_CELL),
            Paragraph(tc.notes or "—", STYLE_CELL),
        ])
    t = Table(rows, colWidths=[0.8*inch, 2*inch, 0.8*inch, 1.5*inch, 2.5*inch], repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND",    (0, 0), (-1, 0), BLUE),
        ("TEXTCOLOR",     (0, 0), (-1, 0), WHITE),
        ("FONTSIZE",      (0, 0), (-1, -1), 8),
        ("TOPPADDING",    (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("BOX",           (0, 0), (-1, -1), 0.5, BORDER),
        ("INNERGRID",     (0, 0), (-1, -1), 0.25, BORDER),
        ("ROWBACKGROUNDS",(0, 1), (-1, -1), [WHITE, GREY_LIGHT]),
    ]))
    return t


def _build_unlinked_rc_table(matrix: TraceabilityMatrix) -> Table:
    header = [Paragraph(f"<b>{h}</b>", ParagraphStyle("hdr", parent=STYLE_CELL, textColor=WHITE))
              for h in ["RC ID", "Hazard", "Control Measure", "Type", "Residual Risk"]]
    rows = [header]
    for rc in matrix.unlinked_risk_controls:
        rows.append([
            Paragraph(rc.id, STYLE_CELL_BOLD),
            Paragraph(rc.hazard, STYLE_CELL),
            Paragraph(rc.control_measure, STYLE_CELL),
            Paragraph(rc.control_type, STYLE_CELL),
            Paragraph(rc.residual_risk or "—", STYLE_CELL),
        ])
    t = Table(rows, colWidths=[0.8*inch, 2*inch, 2.5*inch, 1.2*inch, 1.5*inch], repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND",    (0, 0), (-1, 0), BLUE),
        ("TEXTCOLOR",     (0, 0), (-1, 0), WHITE),
        ("FONTSIZE",      (0, 0), (-1, -1), 8),
        ("TOPPADDING",    (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("BOX",           (0, 0), (-1, -1), 0.5, BORDER),
        ("INNERGRID",     (0, 0), (-1, -1), 0.25, BORDER),
        ("ROWBACKGROUNDS",(0, 1), (-1, -1), [WHITE, GREY_LIGHT]),
    ]))
    return t


# ── main entry point ──────────────────────────────────────────────────────────

def render_pdf(matrix: TraceabilityMatrix, output_path: str | Path) -> Path:
    """
    Render the traceability matrix to a formatted PDF.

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

    generated_at = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    decorator = _PageDecorator(matrix.project_name, generated_at)

    doc = SimpleDocTemplate(
        str(out),
        pagesize=landscape(letter),
        leftMargin=0.4 * inch,
        rightMargin=0.4 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.5 * inch,
        title=f"{matrix.project_name} — RTM",
        author="medtrace",
        subject="Requirements Traceability Matrix",
    )

    story = []

    # ── title block ──
    story.append(Spacer(1, 0.15 * inch))
    story.append(Paragraph(matrix.project_name, STYLE_TITLE))
    story.append(Paragraph("Requirements Traceability Matrix", STYLE_SUBTITLE))
    story.append(Paragraph(
        f"Generated {generated_at}  ·  medtrace  ·  "
        "21 CFR 820.30(j) · ISO 13485:2016 §7.3 · ISO 14971:2019",
        STYLE_META
    ))
    story.append(HRFlowable(width="100%", thickness=1, color=BLUE, spaceAfter=12))

    # ── summary ──
    story.append(Paragraph("Coverage Summary", STYLE_SECTION))
    story.append(_build_summary_table(matrix))
    story.append(Spacer(1, 0.15 * inch))

    # ── warnings ──
    if matrix.stats.dangling_link_count > 0:
        story.append(Paragraph(
            f"⚠  {matrix.stats.dangling_link_count} dangling link(s) detected. "
            "One or more requirements reference IDs not found in the loaded data. "
            "These must be resolved before submission.",
            STYLE_WARN
        ))

    # ── main matrix ──
    story.append(Paragraph("Traceability Matrix", STYLE_SECTION))
    story.append(_build_matrix_table(matrix))

    # ── unlinked test cases ──
    if matrix.unlinked_test_cases:
        story.append(KeepTogether([
            Paragraph("Unlinked Test Cases", STYLE_SECTION),
            Paragraph(
                "The following test cases are not referenced by any requirement "
                "and may represent orphaned verification activities.",
                ParagraphStyle("note", parent=STYLE_CELL, spaceAfter=6)
            ),
            _build_unlinked_tc_table(matrix),
        ]))

    # ── unlinked risk controls ──
    if matrix.unlinked_risk_controls:
        story.append(KeepTogether([
            Paragraph("Unlinked Risk Controls", STYLE_SECTION),
            Paragraph(
                "The following ISO 14971 risk controls are not referenced by any requirement.",
                ParagraphStyle("note", parent=STYLE_CELL, spaceAfter=6)
            ),
            _build_unlinked_rc_table(matrix),
        ]))

    doc.build(story, onFirstPage=decorator, onLaterPages=decorator)
    return out.resolve()
