"""
medtrace.renderers.diff_renderer
----------------------------------
Compares two TraceabilityMatrix snapshots and produces a structured
diff report as JSON and/or a human-readable HTML summary.

Use case: run medtrace before and after a requirements change, then
diff the outputs to see coverage regressions, new requirements, deleted
requirements, or test result changes. Feeds directly into change control
and design review workflows under 21 CFR 820.30(i) (design changes).

The diff detects:
  - New requirements (in 'after' but not 'before')
  - Deleted requirements (in 'before' but not 'after')
  - Coverage regressions (was covered → now uncovered)
  - Coverage gains (was uncovered → now covered)
  - Test result changes (e.g. pass → fail, not_run → pass)
  - New/removed test case links
  - New/removed risk control links
"""

from __future__ import annotations

import datetime
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from jinja2 import BaseLoader, Environment

from ..matrix import ResolvedRow, TraceabilityMatrix
from ..models import TraceStatus


# ── diff data model ───────────────────────────────────────────────────────────

@dataclass
class RequirementDiff:
    req_id: str
    change_type: str  # 'added' | 'removed' | 'modified'
    before_status: Optional[str] = None
    after_status: Optional[str] = None
    added_tc_ids: list[str] = field(default_factory=list)
    removed_tc_ids: list[str] = field(default_factory=list)
    added_rc_ids: list[str] = field(default_factory=list)
    removed_rc_ids: list[str] = field(default_factory=list)
    tc_result_changes: list[dict] = field(default_factory=list)  # [{id, before, after}]

    @property
    def is_regression(self) -> bool:
        """True if this diff represents a worsening of coverage or test results."""
        if self.change_type == "removed":
            return True
        if self.before_status == TraceStatus.COVERED.value and self.after_status == TraceStatus.UNCOVERED.value:
            return True
        if any(
            c["after"] == "fail" and c["before"] in ("pass", "not_run")
            for c in self.tc_result_changes
        ):
            return True
        return False


@dataclass
class MatrixDiff:
    before_project: str
    after_project: str
    before_generated_at: str
    after_generated_at: str
    requirement_diffs: list[RequirementDiff] = field(default_factory=list)
    before_coverage_pct: float = 0.0
    after_coverage_pct: float = 0.0

    @property
    def regressions(self) -> list[RequirementDiff]:
        return [d for d in self.requirement_diffs if d.is_regression]

    @property
    def has_regressions(self) -> bool:
        return len(self.regressions) > 0

    @property
    def summary(self) -> dict:
        added    = sum(1 for d in self.requirement_diffs if d.change_type == "added")
        removed  = sum(1 for d in self.requirement_diffs if d.change_type == "removed")
        modified = sum(1 for d in self.requirement_diffs if d.change_type == "modified")
        return {
            "added":       added,
            "removed":     removed,
            "modified":    modified,
            "regressions": len(self.regressions),
            "coverage_delta": round(self.after_coverage_pct - self.before_coverage_pct, 1),
        }


# ── diff builder ──────────────────────────────────────────────────────────────

def diff_matrices(before: TraceabilityMatrix, after: TraceabilityMatrix) -> MatrixDiff:
    """
    Compare two TraceabilityMatrix instances and return a MatrixDiff.

    Parameters
    ----------
    before : TraceabilityMatrix
        The baseline (earlier) matrix.
    after : TraceabilityMatrix
        The updated (later) matrix.

    Returns
    -------
    MatrixDiff
    """
    before_rows: dict[str, ResolvedRow] = {r.requirement.id: r for r in before.rows}
    after_rows:  dict[str, ResolvedRow] = {r.requirement.id: r for r in after.rows}

    diffs: list[RequirementDiff] = []

    # Removed requirements
    for req_id in before_rows:
        if req_id not in after_rows:
            diffs.append(RequirementDiff(
                req_id=req_id,
                change_type="removed",
                before_status=before_rows[req_id].trace_status.value,
                after_status=None,
            ))

    # Added requirements
    for req_id in after_rows:
        if req_id not in before_rows:
            diffs.append(RequirementDiff(
                req_id=req_id,
                change_type="added",
                before_status=None,
                after_status=after_rows[req_id].trace_status.value,
                added_tc_ids=[tc.id for tc in after_rows[req_id].test_cases],
                added_rc_ids=[rc.id for rc in after_rows[req_id].risk_controls],
            ))

    # Modified requirements
    for req_id in before_rows:
        if req_id not in after_rows:
            continue
        b = before_rows[req_id]
        a = after_rows[req_id]

        b_tc_ids = {tc.id for tc in b.test_cases}
        a_tc_ids = {tc.id for tc in a.test_cases}
        b_rc_ids = {rc.id for rc in b.risk_controls}
        a_rc_ids = {rc.id for rc in a.risk_controls}

        # Test result changes for TCs present in both
        b_tc_results = {tc.id: tc.result.value for tc in b.test_cases}
        a_tc_results = {tc.id: tc.result.value for tc in a.test_cases}
        result_changes = [
            {"id": tid, "before": b_tc_results[tid], "after": a_tc_results[tid]}
            for tid in b_tc_ids & a_tc_ids
            if b_tc_results[tid] != a_tc_results[tid]
        ]

        added_tcs   = sorted(a_tc_ids - b_tc_ids)
        removed_tcs = sorted(b_tc_ids - a_tc_ids)
        added_rcs   = sorted(a_rc_ids - b_rc_ids)
        removed_rcs = sorted(b_rc_ids - a_rc_ids)
        status_changed = b.trace_status != a.trace_status

        if added_tcs or removed_tcs or added_rcs or removed_rcs or result_changes or status_changed:
            diffs.append(RequirementDiff(
                req_id=req_id,
                change_type="modified",
                before_status=b.trace_status.value,
                after_status=a.trace_status.value,
                added_tc_ids=added_tcs,
                removed_tc_ids=removed_tcs,
                added_rc_ids=added_rcs,
                removed_rc_ids=removed_rcs,
                tc_result_changes=result_changes,
            ))

    return MatrixDiff(
        before_project=before.project_name,
        after_project=after.project_name,
        before_generated_at=datetime.datetime.now().isoformat(timespec="seconds"),
        after_generated_at=datetime.datetime.now().isoformat(timespec="seconds"),
        requirement_diffs=diffs,
        before_coverage_pct=before.stats.coverage_pct,
        after_coverage_pct=after.stats.coverage_pct,
    )


# ── JSON export ───────────────────────────────────────────────────────────────

def render_diff_json(diff: MatrixDiff, output_path: str | Path) -> Path:
    """Serialize a MatrixDiff to JSON."""
    doc = {
        "before_project":      diff.before_project,
        "after_project":       diff.after_project,
        "generated_at":        datetime.datetime.now().isoformat(timespec="seconds"),
        "summary":             diff.summary,
        "before_coverage_pct": diff.before_coverage_pct,
        "after_coverage_pct":  diff.after_coverage_pct,
        "has_regressions":     diff.has_regressions,
        "changes": [
            {
                "req_id":            d.req_id,
                "change_type":       d.change_type,
                "is_regression":     d.is_regression,
                "before_status":     d.before_status,
                "after_status":      d.after_status,
                "added_tc_ids":      d.added_tc_ids,
                "removed_tc_ids":    d.removed_tc_ids,
                "added_rc_ids":      d.added_rc_ids,
                "removed_rc_ids":    d.removed_rc_ids,
                "tc_result_changes": d.tc_result_changes,
            }
            for d in diff.requirement_diffs
        ],
    }
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
    return out.resolve()


# ── HTML export ───────────────────────────────────────────────────────────────

_DIFF_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>{{ diff.after_project }} — RTM Diff</title>
<style>
  :root { --blue:#1a5276;--green:#1a7f4b;--red:#c0392b;--orange:#d68910;
          --grey:#566573;--light:#f4f6f7;--border:#d5d8dc; }
  * { box-sizing:border-box; margin:0; padding:0; }
  body { font-family:-apple-system,Arial,sans-serif; font-size:13px;
         color:#222; background:#fff; padding:24px; }
  h1 { font-size:20px; color:var(--blue); margin-bottom:4px; }
  .meta { color:var(--grey); font-size:11px; margin-bottom:20px; }
  .summary { display:flex; gap:12px; flex-wrap:wrap; margin-bottom:24px; }
  .card { background:var(--light); border:1px solid var(--border);
          border-radius:6px; padding:10px 16px; min-width:110px; }
  .card .num { font-size:26px; font-weight:700; line-height:1; }
  .card .label { font-size:10px; color:var(--grey); margin-top:3px;
                 text-transform:uppercase; letter-spacing:.4px; }
  .card.red .num   { color:var(--red); }
  .card.green .num { color:var(--green); }
  .card.blue .num  { color:var(--blue); }
  .card.orange .num{ color:var(--orange); }
  .warn { background:#fef9e7; border:1px solid #f9e79f; border-radius:4px;
          padding:10px 14px; margin-bottom:16px; font-size:12px; color:#7d6608; }
  table { width:100%; border-collapse:collapse; font-size:12px; margin-bottom:28px; }
  th { background:var(--blue); color:#fff; padding:7px 10px;
       text-align:left; font-weight:600; }
  td { padding:6px 10px; border-bottom:1px solid var(--border); vertical-align:top; }
  tr:nth-child(even) td { background:var(--light); }
  .req-id { font-weight:600; color:var(--blue); }
  .badge { display:inline-block; font-size:10px; border-radius:3px;
           padding:1px 6px; margin:1px 2px; white-space:nowrap; }
  .added    { background:#d5f5e3; color:var(--green); }
  .removed  { background:#fadbd8; color:var(--red); }
  .modified { background:#d6eaf8; color:var(--blue); }
  .regression { background:#fadbd8; color:var(--red); font-weight:600; }
  .gain       { background:#d5f5e3; color:var(--green); }
  .section { font-size:14px; font-weight:700; color:var(--blue);
             margin:20px 0 8px; border-bottom:2px solid var(--border); padding-bottom:4px; }
  footer { margin-top:36px; font-size:11px; color:var(--grey);
           border-top:1px solid var(--border); padding-top:10px; }
</style>
</head>
<body>
<h1>{{ diff.after_project }}</h1>
<h2 style="font-size:14px;color:#566573;font-weight:400;margin-bottom:2px;">Requirements Traceability Matrix — Change Diff</h2>
<p class="meta">Generated {{ generated_at }}  ·  medtrace  ·  Basis: 21 CFR 820.30(i) Design Changes</p>

<div class="summary">
  <div class="card blue"><div class="num">{{ summary.added }}</div><div class="label">Added</div></div>
  <div class="card red"><div class="num">{{ summary.removed }}</div><div class="label">Removed</div></div>
  <div class="card blue"><div class="num">{{ summary.modified }}</div><div class="label">Modified</div></div>
  <div class="card {% if summary.regressions > 0 %}red{% else %}green{% endif %}">
    <div class="num">{{ summary.regressions }}</div><div class="label">Regressions</div>
  </div>
  <div class="card {% if summary.coverage_delta >= 0 %}green{% else %}red{% endif %}">
    <div class="num">{% if summary.coverage_delta >= 0 %}+{% endif %}{{ summary.coverage_delta }}%</div>
    <div class="label">Coverage Δ</div>
  </div>
</div>

{% if diff.has_regressions %}
<div class="warn">⚠️ <strong>{{ summary.regressions }} regression(s) detected.</strong>
Requirements that were covered are now uncovered, or test cases have changed to FAIL.
Review before proceeding with design freeze or submission.</div>
{% endif %}

{% if diff.requirement_diffs %}
<div class="section">Requirement Changes</div>
<table>
  <thead><tr>
    <th>Req ID</th><th>Change</th><th>Before</th><th>After</th>
    <th>TC Changes</th><th>Result Changes</th><th>RC Changes</th>
  </tr></thead>
  <tbody>
  {% for d in diff.requirement_diffs %}
  <tr>
    <td class="req-id">{{ d.req_id }}</td>
    <td><span class="badge {{ d.change_type }}{% if d.is_regression %} regression{% endif %}">{{ d.change_type }}{% if d.is_regression %} ⚠{% endif %}</span></td>
    <td>{{ d.before_status or "—" }}</td>
    <td>{{ d.after_status or "—" }}</td>
    <td>
      {% for tid in d.added_tc_ids %}<span class="badge added">+ {{ tid }}</span>{% endfor %}
      {% for tid in d.removed_tc_ids %}<span class="badge removed">− {{ tid }}</span>{% endfor %}
      {% if not d.added_tc_ids and not d.removed_tc_ids %}—{% endif %}
    </td>
    <td>
      {% for c in d.tc_result_changes %}
        <span class="badge {% if c.after == 'fail' %}regression{% elif c.after == 'pass' %}gain{% else %}modified{% endif %}">
          {{ c.id }}: {{ c.before }}→{{ c.after }}
        </span>
      {% endfor %}
      {% if not d.tc_result_changes %}—{% endif %}
    </td>
    <td>
      {% for rid in d.added_rc_ids %}<span class="badge added">+ {{ rid }}</span>{% endfor %}
      {% for rid in d.removed_rc_ids %}<span class="badge removed">− {{ rid }}</span>{% endfor %}
      {% if not d.added_rc_ids and not d.removed_rc_ids %}—{% endif %}
    </td>
  </tr>
  {% endfor %}
  </tbody>
</table>
{% else %}
<p style="color:var(--green);font-weight:600;margin-top:12px;">✓ No requirement changes detected.</p>
{% endif %}

<footer>
  medtrace · Requirements Traceability Matrix diff ·
  Regulatory basis: 21 CFR 820.30(i) (Design Changes) · ISO 13485:2016 §7.3.9
</footer>
</body>
</html>
"""


def render_diff_html(diff: MatrixDiff, output_path: str | Path) -> Path:
    """Render a MatrixDiff to a self-contained HTML report."""
    env = Environment(loader=BaseLoader(), autoescape=True)
    template = env.from_string(_DIFF_TEMPLATE)
    html = template.render(
        diff=diff,
        summary=diff.summary,
        generated_at=datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
    )
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    return out.resolve()
