"""
medtrace.renderers.html_renderer
---------------------------------
Renders a TraceabilityMatrix to a self-contained HTML file with inline
CSS. No external dependencies at runtime — the output can be committed
to a design history file as a standalone document.
"""

from __future__ import annotations

import datetime
from pathlib import Path

from jinja2 import Environment, BaseLoader

from ..matrix import TraceabilityMatrix
from ..models import TestResult, TraceStatus

_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{{ matrix.project_name }} — Requirements Traceability Matrix</title>
<style>
  :root {
    --green:  #1a7f4b;
    --red:    #c0392b;
    --orange: #d68910;
    --blue:   #1a5276;
    --grey:   #566573;
    --light:  #f4f6f7;
    --border: #d5d8dc;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: -apple-system, Arial, sans-serif; font-size: 13px;
         color: #222; background: #fff; padding: 24px; }
  h1 { font-size: 20px; color: var(--blue); margin-bottom: 4px; }
  .meta { color: var(--grey); font-size: 11px; margin-bottom: 20px; }

  /* ── summary cards ── */
  .summary { display: flex; gap: 12px; flex-wrap: wrap; margin-bottom: 28px; }
  .card { background: var(--light); border: 1px solid var(--border);
          border-radius: 6px; padding: 12px 18px; min-width: 120px; }
  .card .num { font-size: 28px; font-weight: 700; line-height: 1; }
  .card .label { font-size: 11px; color: var(--grey); margin-top: 4px; text-transform: uppercase; letter-spacing: .4px; }
  .card.green .num { color: var(--green); }
  .card.red   .num { color: var(--red);   }
  .card.orange .num { color: var(--orange); }
  .card.blue  .num { color: var(--blue);  }

  /* ── coverage bar ── */
  .bar-wrap { margin-bottom: 28px; }
  .bar-label { font-size: 12px; color: var(--grey); margin-bottom: 4px; }
  .bar { height: 10px; background: var(--border); border-radius: 5px; width: 400px; max-width: 100%; }
  .bar-fill { height: 100%; border-radius: 5px; background: var(--green);
              transition: width .3s; }

  /* ── main table ── */
  table { width: 100%; border-collapse: collapse; font-size: 12px; margin-bottom: 36px; }
  th { background: var(--blue); color: #fff; padding: 8px 10px;
       text-align: left; font-weight: 600; white-space: nowrap; }
  td { padding: 7px 10px; border-bottom: 1px solid var(--border); vertical-align: top; }
  tr:nth-child(even) td { background: var(--light); }
  tr:hover td { background: #eaf0fb; }

  .req-id   { font-weight: 600; color: var(--blue); white-space: nowrap; }
  .req-type { font-size: 10px; border-radius: 3px; padding: 1px 5px;
              background: #d6eaf8; color: var(--blue); white-space: nowrap; }
  .req-type.safety     { background: #fadbd8; color: var(--red); }
  .req-type.usability  { background: #d5f5e3; color: var(--green); }
  .req-type.regulatory { background: #fef9e7; color: #7d6608; }

  .badge { display: inline-block; font-size: 10px; border-radius: 3px;
           padding: 1px 6px; margin: 1px 2px; white-space: nowrap; }
  .tc-pass     { background: #d5f5e3; color: var(--green); }
  .tc-fail     { background: #fadbd8; color: var(--red); }
  .tc-blocked  { background: #fef9e7; color: var(--orange); }
  .tc-not_run  { background: #eaecee; color: var(--grey); }
  .rc-badge    { background: #f9ebea; color: #78281f; }
  .dangling    { background: #fdebd0; color: #784212; }

  .status-covered   { color: var(--green); font-weight: 600; }
  .status-uncovered { color: var(--red);   font-weight: 600; }
  .status-partial   { color: var(--orange);font-weight: 600; }

  /* ── unlinked sections ── */
  .section-title { font-size: 14px; font-weight: 700; color: var(--blue);
                   margin: 24px 0 10px; border-bottom: 2px solid var(--border); padding-bottom: 4px; }
  .warn-box { background: #fef9e7; border: 1px solid #f9e79f;
              border-radius: 4px; padding: 10px 14px; margin-bottom: 12px;
              font-size: 12px; color: #7d6608; }

  /* ── footer ── */
  footer { margin-top: 40px; font-size: 11px; color: var(--grey);
           border-top: 1px solid var(--border); padding-top: 10px; }
</style>
</head>
<body>

<h1>{{ matrix.project_name }}</h1>
<h2 style="font-size:14px;color:#566573;font-weight:400;margin-bottom:2px;">Requirements Traceability Matrix</h2>
<p class="meta">Generated {{ generated_at }} &nbsp;·&nbsp; medtrace &nbsp;·&nbsp;
Regulatory basis: 21 CFR 820.30(j) · ISO 13485:2016 §7.3 · ISO 14971:2019</p>

<!-- summary cards -->
<div class="summary">
  <div class="card blue">
    <div class="num">{{ matrix.stats.total }}</div>
    <div class="label">Requirements</div>
  </div>
  <div class="card green">
    <div class="num">{{ matrix.stats.covered }}</div>
    <div class="label">Covered</div>
  </div>
  <div class="card red">
    <div class="num">{{ matrix.stats.uncovered }}</div>
    <div class="label">Uncovered</div>
  </div>
  <div class="card green">
    <div class="num">{{ matrix.stats.all_pass }}</div>
    <div class="label">All Tests Pass</div>
  </div>
  {% if matrix.stats.has_fail > 0 %}
  <div class="card red">
    <div class="num">{{ matrix.stats.has_fail }}</div>
    <div class="label">Has Failures</div>
  </div>
  {% endif %}
  {% if matrix.stats.dangling_link_count > 0 %}
  <div class="card orange">
    <div class="num">{{ matrix.stats.dangling_link_count }}</div>
    <div class="label">Dangling Links</div>
  </div>
  {% endif %}
</div>

<!-- coverage bar -->
<div class="bar-wrap">
  <div class="bar-label">Traceability Coverage — {{ matrix.stats.coverage_pct }}%</div>
  <div class="bar"><div class="bar-fill" style="width:{{ matrix.stats.coverage_pct }}%"></div></div>
</div>

{% if matrix.stats.dangling_link_count > 0 %}
<div class="warn-box">
  ⚠️ <strong>{{ matrix.stats.dangling_link_count }} dangling link(s) detected.</strong>
  One or more requirements reference test case or risk control IDs that were not found in the
  loaded data. These are highlighted below and must be resolved before submission.
</div>
{% endif %}

<!-- main matrix table -->
<table>
  <thead>
    <tr>
      <th>Req ID</th>
      <th>Type</th>
      <th>Title</th>
      <th>Description</th>
      <th>Source</th>
      <th>Parent</th>
      <th>Test Cases</th>
      <th>Risk Controls</th>
      <th>Coverage</th>
    </tr>
  </thead>
  <tbody>
  {% for row in matrix.rows %}
    <tr>
      <td class="req-id">{{ row.requirement.id }}</td>
      <td><span class="req-type {{ row.requirement.req_type.value }}">{{ row.requirement.req_type.value }}</span></td>
      <td><strong>{{ row.requirement.title }}</strong>
        {% if row.requirement.notes %}<br><span style="color:#888;font-size:11px">{{ row.requirement.notes }}</span>{% endif %}
      </td>
      <td>{{ row.requirement.description }}</td>
      <td style="white-space:nowrap">{{ row.requirement.source }}</td>
      <td style="white-space:nowrap">{{ row.requirement.parent_id or "—" }}</td>
      <td>
        {% for tc in row.test_cases %}
          <span class="badge tc-{{ tc.result.value }}" title="{{ tc.title }}{% if tc.protocol_ref %} · {{ tc.protocol_ref }}{% endif %}">{{ tc.id }}: {{ tc.result.value }}</span>
        {% endfor %}
        {% for tid in row.dangling_test_ids %}
          <span class="badge dangling" title="ID not found in loaded test cases">⚠ {{ tid }}</span>
        {% endfor %}
        {% if not row.test_cases and not row.dangling_test_ids %}—{% endif %}
      </td>
      <td>
        {% for rc in row.risk_controls %}
          <span class="badge rc-badge" title="{{ rc.hazard }}">{{ rc.id }}</span>
        {% endfor %}
        {% for rid in row.dangling_risk_ids %}
          <span class="badge dangling" title="ID not found in loaded risk controls">⚠ {{ rid }}</span>
        {% endfor %}
        {% if not row.risk_controls and not row.dangling_risk_ids %}—{% endif %}
      </td>
      <td class="status-{{ row.trace_status.value }}">{{ row.trace_status.value }}</td>
    </tr>
  {% endfor %}
  </tbody>
</table>

<!-- unlinked test cases -->
{% if matrix.unlinked_test_cases %}
<div class="section-title">⚠ Unlinked Test Cases</div>
<p style="font-size:12px;margin-bottom:8px;color:#566573">
  The following test cases are not referenced by any requirement. They may be orphaned, or
  the corresponding requirement links may be missing.
</p>
<table>
  <thead><tr><th>TC ID</th><th>Title</th><th>Result</th><th>Protocol Ref</th><th>Notes</th></tr></thead>
  <tbody>
  {% for tc in matrix.unlinked_test_cases %}
    <tr>
      <td class="req-id">{{ tc.id }}</td>
      <td>{{ tc.title }}</td>
      <td><span class="badge tc-{{ tc.result.value }}">{{ tc.result.value }}</span></td>
      <td>{{ tc.protocol_ref or "—" }}</td>
      <td>{{ tc.notes or "—" }}</td>
    </tr>
  {% endfor %}
  </tbody>
</table>
{% endif %}

<!-- unlinked risk controls -->
{% if matrix.unlinked_risk_controls %}
<div class="section-title">⚠ Unlinked Risk Controls</div>
<p style="font-size:12px;margin-bottom:8px;color:#566573">
  The following risk controls (ISO 14971) are not referenced by any requirement.
</p>
<table>
  <thead><tr><th>RC ID</th><th>Hazard</th><th>Control Measure</th><th>Type</th><th>Residual Risk</th></tr></thead>
  <tbody>
  {% for rc in matrix.unlinked_risk_controls %}
    <tr>
      <td class="req-id">{{ rc.id }}</td>
      <td>{{ rc.hazard }}</td>
      <td>{{ rc.control_measure }}</td>
      <td>{{ rc.control_type }}</td>
      <td>{{ rc.residual_risk or "—" }}</td>
    </tr>
  {% endfor %}
  </tbody>
</table>
{% endif %}

<footer>
  medtrace · open-source requirements traceability tool ·
  Regulatory basis: 21 CFR 820.30 (Design Controls) · ISO 13485:2016 §7.3 · ISO 14971:2019 (Risk Management) ·
  IEC 62366-1:2015 §5.9 (Usability Engineering)
</footer>
</body>
</html>
"""


def render_html(matrix: TraceabilityMatrix, output_path: str | Path) -> Path:
    """
    Render the traceability matrix to a self-contained HTML file.

    Parameters
    ----------
    matrix : TraceabilityMatrix
    output_path : str or Path
        Destination file path (e.g. 'output/rtm.html').

    Returns
    -------
    Path
        Resolved path of the written file.
    """
    env = Environment(loader=BaseLoader(), autoescape=True)
    template = env.from_string(_TEMPLATE)

    html = template.render(
        matrix=matrix,
        generated_at=datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        TraceStatus=TraceStatus,
        TestResult=TestResult,
    )

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    return out.resolve()
