"""
medtrace.renderers.json_renderer
---------------------------------
Renders a TraceabilityMatrix to structured JSON.

The JSON output is designed to be composable — downstream tools (PLM
integrations, Jira plugins, dashboards, CI quality gates) can consume
it without parsing HTML or PDF.

Schema
------
{
  "project_name": str,
  "generated_at": str (ISO-8601),
  "medtrace_version": str,
  "stats": {
    "total": int, "covered": int, "uncovered": int,
    "coverage_pct": float, "all_pass": int, "has_fail": int,
    "dangling_link_count": int
  },
  "requirements": [
    {
      "id": str, "title": str, "description": str,
      "type": str, "source": str, "parent_id": str|null,
      "notes": str,
      "trace_status": "covered"|"uncovered"|"partial",
      "test_cases": [
        {"id": str, "title": str, "result": str,
         "protocol_ref": str, "notes": str}
      ],
      "risk_controls": [
        {"id": str, "hazard": str, "control_measure": str,
         "control_type": str, "residual_risk": str}
      ],
      "dangling_test_ids": [str],
      "dangling_risk_ids": [str]
    }
  ],
  "unlinked_test_cases": [ {id, title, result, protocol_ref, notes} ],
  "unlinked_risk_controls": [ {id, hazard, control_measure, ...} ]
}
"""

from __future__ import annotations

import datetime
import json
from pathlib import Path

from .. import __version__
from ..matrix import TraceabilityMatrix


def _tc_dict(tc) -> dict:
    return {
        "id":           tc.id,
        "title":        tc.title,
        "result":       tc.result.value,
        "protocol_ref": tc.protocol_ref,
        "notes":        tc.notes,
    }


def _rc_dict(rc) -> dict:
    return {
        "id":              rc.id,
        "hazard":          rc.hazard,
        "control_measure": rc.control_measure,
        "control_type":    rc.control_type,
        "residual_risk":   rc.residual_risk,
        "verification_ref":rc.verification_ref,
        "notes":           rc.notes,
    }


def render_json(
    matrix: TraceabilityMatrix,
    output_path: str | Path,
    indent: int = 2,
) -> Path:
    """
    Render the traceability matrix to a structured JSON file.

    Parameters
    ----------
    matrix : TraceabilityMatrix
    output_path : str or Path
    indent : int
        JSON indentation level (default 2). Pass 0 or None for compact output.

    Returns
    -------
    Path
        Resolved path of the written file.
    """
    stats = matrix.stats
    doc = {
        "project_name":    matrix.project_name,
        "generated_at":    datetime.datetime.now().isoformat(timespec="seconds"),
        "medtrace_version": __version__,
        "regulatory_basis": [
            "21 CFR 820.30 (Design Controls)",
            "ISO 13485:2016 §7.3",
            "ISO 14971:2019 (Risk Management)",
            "IEC 62366-1:2015 §5.9 (Usability Engineering)",
        ],
        "stats": {
            "total":               stats.total,
            "covered":             stats.covered,
            "uncovered":           stats.uncovered,
            "coverage_pct":        stats.coverage_pct,
            "all_pass":            stats.all_pass,
            "has_fail":            stats.has_fail,
            "dangling_link_count": stats.dangling_link_count,
        },
        "requirements": [
            {
                "id":               row.requirement.id,
                "title":            row.requirement.title,
                "description":      row.requirement.description,
                "type":             row.requirement.req_type.value,
                "source":           row.requirement.source,
                "parent_id":        row.requirement.parent_id,
                "notes":            row.requirement.notes,
                "trace_status":     row.trace_status.value,
                "all_tests_pass":   row.all_tests_pass,
                "has_failing_test": row.has_failing_test,
                "test_cases":       [_tc_dict(tc) for tc in row.test_cases],
                "risk_controls":    [_rc_dict(rc) for rc in row.risk_controls],
                "dangling_test_ids": row.dangling_test_ids,
                "dangling_risk_ids": row.dangling_risk_ids,
            }
            for row in matrix.rows
        ],
        "unlinked_test_cases":    [_tc_dict(tc) for tc in matrix.unlinked_test_cases],
        "unlinked_risk_controls": [_rc_dict(rc) for rc in matrix.unlinked_risk_controls],
    }

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=indent or None, ensure_ascii=False), encoding="utf-8")
    return out.resolve()
