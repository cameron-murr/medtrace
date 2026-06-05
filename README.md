![CI](https://github.com/cameron-murr/medtrace/actions/workflows/ci.yml/badge.svg)

# medtrace

**Medical Device Requirements Traceability Tool**

`medtrace` ingests design requirements, test cases, and risk controls from CSV or YAML files and renders a complete Requirements Traceability Matrix (RTM) as HTML or PDF — with coverage statistics, dangling-link detection, and gap highlighting.

---

## Why this tool exists

### The regulatory context (for non-regulatory readers)

Medical devices sold in the US and EU are subject to design control regulations that mandate **traceable linkage** between what a device is supposed to do, how it is verified, and how risks are managed. Specifically:

| Regulation | Requirement |
|------------|------------|
| **21 CFR 820.30(j)** — FDA Quality System Regulation | Design History File must contain procedures establishing traceability from design inputs (requirements) through design outputs, verification, and validation. |
| **ISO 13485:2016 §7.3.3 / §7.3.6** — Medical devices QMS | Design and development inputs shall be traceable to design outputs; verification and validation activities shall demonstrate requirements are met. |
| **ISO 14971:2019** — Risk Management | Risk controls shall be traceable to the hazards they mitigate and to verification evidence confirming implementation. |
| **IEC 62366-1:2015 §5.9** — Usability Engineering | UI specifications and safety-critical tasks must be traceable to summative usability evaluation results. |

In practice, this means a regulatory reviewer — or an FDA inspector during a 510(k) review or QSR audit — will ask: *"Show me the requirement, show me the test that verified it, and show me where the risk was addressed."* An RTM is the standard artifact that answers this question.

Traditional approaches (manual Excel matrices) break down quickly: links go stale, coverage gaps are invisible, and there's no automated way to detect orphaned test cases or dangling references. `medtrace` solves this with a code-driven, version-controllable workflow.

---

## Features

- **CSV and YAML input** — teams can use YAML for version-controlled repos or CSV for spreadsheet-native workflows
- **Hierarchical requirements** — parent/child requirement relationships via `parent_id`
- **Bidirectional gap detection** — flags requirements without test coverage *and* test cases not linked to any requirement
- **Dangling link detection** — warns on broken cross-references before they surface in an audit
- **Risk control traceability** — links ISO 14971 risk controls to the requirements they protect
- **Self-contained HTML output** — no external dependencies; suitable for committing to a DHF
- **Formatted PDF output** — paginated, landscape, with blue header bar and page numbers; suitable for formal document packages
- **Clean Python API** — usable as a library, not just a CLI

---

## Installation

```bash
git clone https://github.com/cameron-murr/medtrace.git
cd medtrace
pip install -e ".[dev]"
```

**Dependencies:** `pyyaml`, `reportlab`, `jinja2` — all available on PyPI, no proprietary tools required.

---

## Quick start

```bash
# Generate HTML report from the bundled example data
python -m medtrace \
    --requirements  examples/requirements.csv \
    --test-cases    examples/test_cases.csv   \
    --risk-controls examples/risk_controls.csv \
    --project-name  "Needle Navigation System v1.2" \
    --format        html pdf \
    --output-dir    output/
```

Output:
```
[medtrace] Loading requirements from examples/requirements.csv
[medtrace] Loading test cases from examples/test_cases.csv
[medtrace] Loading risk controls from examples/risk_controls.csv
[medtrace] Building traceability matrix…
[medtrace] Matrix built — 12 requirements, 10 covered (83.3%), 2 uncovered
[medtrace] WARNING: 1 unlinked test case(s)
[medtrace] HTML written → /path/to/output/rtm.html
[medtrace] PDF written  → /path/to/output/rtm.pdf
[medtrace] Done. 2 file(s) generated.
```

---

## Input file schemas

### requirements.csv / requirements.yaml

| Field | Required | Description |
|-------|----------|-------------|
| `id` | ✓ | Unique identifier, e.g. `SRS-001` |
| `title` | ✓ | Short human-readable label |
| `description` | | Full testable requirement statement |
| `type` | | One of: `functional`, `performance`, `safety`, `usability`, `regulatory`, `interface`, `other` |
| `source` | | Origin — user need ID, standard clause, or predicate reference |
| `parent_id` | | ID of parent requirement (for hierarchical decomposition) |
| `test_case_ids` | | Comma-separated TC IDs that verify this requirement |
| `risk_control_ids` | | Comma-separated RC IDs that mitigate associated hazards |
| `notes` | | Free-text notes for reviewers |

### test_cases.csv / test_cases.yaml

| Field | Required | Description |
|-------|----------|-------------|
| `id` | ✓ | Unique identifier, e.g. `TC-001` |
| `title` | ✓ | Short description |
| `description` | | Procedure summary |
| `result` | | One of: `pass`, `fail`, `blocked`, `not_run` |
| `protocol_ref` | | Document/section reference, e.g. `TP-003 §4.2` |
| `notes` | | Deviations, observations, reviewer comments |

### risk_controls.csv / risk_controls.yaml

| Field | Required | Description |
|-------|----------|-------------|
| `id` | ✓ | Unique identifier, e.g. `RC-001` |
| `hazard` | ✓ | Hazard or hazardous situation per ISO 14971 |
| `control_measure` | | Description of the implemented control |
| `control_type` | | `inherent_safety`, `protective_measure`, or `info_for_safety` |
| `residual_risk` | | Post-mitigation risk statement |
| `verification_ref` | | Reference to verification evidence |
| `notes` | | Free-text notes |

See `examples/` for complete working files.

---

## Python API

```python
from medtrace import load_file, build_matrix, render_html, render_pdf

requirements  = load_file("requirements.yaml",  "requirements")
test_cases    = load_file("test_cases.csv",      "test_cases")
risk_controls = load_file("risk_controls.csv",   "risk_controls")

matrix = build_matrix(
    requirements=requirements,
    test_cases=test_cases,
    risk_controls=risk_controls,
    project_name="My Device v2.0",
)

print(f"Coverage: {matrix.stats.coverage_pct}%")
print(f"Uncovered requirements: {matrix.stats.uncovered}")

render_html(matrix, "output/rtm.html")
render_pdf(matrix,  "output/rtm.pdf")
```

---

## CLI reference

```
python -m medtrace [OPTIONS]

Options:
  -r, --requirements FILE     Requirements CSV or YAML (required)
  -t, --test-cases FILE       Test cases CSV or YAML (required)
  -c, --risk-controls FILE    Risk controls CSV or YAML (optional)
  -n, --project-name NAME     Project name for report headers
  -o, --output-dir DIR        Output directory (default: output/)
  -f, --format [html] [pdf]   Output format(s) (default: html)
      --log-level LEVEL       DEBUG / INFO / WARNING / ERROR
```

---

## Running the tests

```bash
pytest tests/ -v
# With coverage:
pytest tests/ -v --cov=medtrace --cov-report=term-missing
```

---

## Project structure

```
medtrace/
├── medtrace/
│   ├── __init__.py          # Public API
│   ├── __main__.py          # CLI entry point
│   ├── models.py            # Dataclasses: Requirement, TestCase, RiskControl
│   ├── ingest.py            # CSV + YAML parsers
│   ├── matrix.py            # Cross-reference resolver + coverage stats
│   └── renderers/
│       ├── html_renderer.py # Jinja2 → self-contained HTML
│       └── pdf_renderer.py  # ReportLab → landscape PDF
├── examples/
│   ├── requirements.csv
│   ├── requirements.yaml
│   ├── test_cases.csv
│   └── risk_controls.csv
├── tests/
│   └── test_medtrace.py
├── pyproject.toml
└── README.md
```

---

## Design decisions

**Why CSV and YAML, not a database?** Small-to-medium device programs typically live in document-centric workflows. CSV and YAML are version-controllable, diff-readable, and editable without special tooling. A database backend could be added without changing the public API.

**Why does traceability go on the requirement, not the test case?** This mirrors standard RTM practice and the 21 CFR 820.30 model: requirements are the authoritative record; test cases are referenced as evidence against them. It also means a requirement with no test case IDs is visibly uncovered — which is the failure mode regulators care about.

**Why is risk acceptability not probability-based in the model?** Per ISO 14971:2019 and IEC 62366-1, risk acceptability is determined by the combination of severity and probability, with the benefit-risk analysis as the final arbiter. The `medtrace` model stores the residual risk as a free-text field and defers the acceptability judgment to the risk management file — this tool traces the linkage, not the analysis.

---

## License

MIT — see [LICENSE](LICENSE).

---

## Contributing

Issues and PRs welcome. If you're extending this for a specific device program, the most useful additions are likely: XLSX output, requirement versioning/diff support, and integration with PLM systems (e.g. Jama, Polarion).
