"""
medtrace.__main__
-----------------
Command-line interface for medtrace.

Usage examples
--------------
# Minimal — HTML output only
python -m medtrace \\
    --requirements examples/requirements.csv \\
    --test-cases   examples/test_cases.csv   \\
    --risk-controls examples/risk_controls.csv

# All four output formats
python -m medtrace \\
    --requirements  examples/requirements.yaml \\
    --test-cases    examples/test_cases.yaml   \\
    --risk-controls examples/risk_controls.yaml \\
    --project-name  "Needle Navigation System v1.2" \\
    --output-dir    output/ \\
    --format        html pdf json xlsx \\
    --log-level     INFO

# Validate only — non-zero exit if gaps exist (useful in CI)
python -m medtrace \\
    --requirements examples/requirements.csv \\
    --test-cases   examples/test_cases.csv   \\
    --validate

# Filter to safety requirements only
python -m medtrace \\
    --requirements  examples/requirements.csv \\
    --test-cases    examples/test_cases.csv   \\
    --filter-type   safety \\
    --project-name  "Safety RTM" \\
    --format        html pdf

# Diff two requirement versions — produces HTML and JSON diff reports
python -m medtrace \\
    --requirements  examples/requirements_v2.csv \\
    --test-cases    examples/test_cases.csv \\
    --diff-against  examples/requirements.csv \\
    --output-dir    output/
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from .ingest import load_file
from .matrix import build_matrix
from .models import RequirementType
from .renderers import (
    render_html,
    render_pdf,
    render_json,
    render_xlsx,
    diff_matrices,
    render_diff_json,
    render_diff_html,
)

# Exit codes
EXIT_OK               = 0
EXIT_VALIDATION_FAIL  = 1   # --validate mode: gaps detected
EXIT_ERROR            = 2   # unexpected runtime error


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="medtrace",
        description=(
            "medtrace — Medical Device Requirements Traceability Tool\n\n"
            "Ingests requirements, test cases, and risk controls from CSV or YAML\n"
            "files and outputs a traceability matrix as HTML, PDF, JSON, and/or XLSX.\n\n"
            "Regulatory basis: 21 CFR 820.30 (Design Controls) · "
            "ISO 13485:2016 §7.3 · ISO 14971:2019"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument(
        "--requirements", "-r", required=True, metavar="FILE",
        help="Path to requirements CSV or YAML file (required)",
    )
    p.add_argument(
        "--test-cases", "-t", required=True, metavar="FILE",
        help="Path to test cases CSV or YAML file (required)",
    )
    p.add_argument(
        "--risk-controls", "-c", metavar="FILE", default=None,
        help="Path to risk controls CSV or YAML file (optional)",
    )
    p.add_argument(
        "--project-name", "-n", default="Medical Device Project", metavar="NAME",
        help="Project name shown in report headers (default: 'Medical Device Project')",
    )
    p.add_argument(
        "--output-dir", "-o", default="output", metavar="DIR",
        help="Directory for rendered output files (default: output/)",
    )
    p.add_argument(
        "--format", "-f", nargs="+",
        choices=["html", "pdf", "json", "xlsx"],
        default=["html"],
        metavar="FORMAT",
        help="Output format(s): html, pdf, json, xlsx (default: html)",
    )
    p.add_argument(
        "--filter-type", metavar="TYPE",
        choices=[t.value for t in RequirementType],
        default=None,
        help=(
            "Restrict the matrix to one requirement type. "
            f"Choices: {', '.join(t.value for t in RequirementType)}"
        ),
    )
    p.add_argument(
        "--validate",
        action="store_true",
        default=False,
        help=(
            "Validate mode: build the matrix, print a gap report, and exit with "
            "code 1 if any requirements are uncovered, any dangling links exist, "
            "or any test cases have failed. No output files are written. "
            "Designed for use in CI pipelines."
        ),
    )
    p.add_argument(
        "--diff-against", metavar="FILE", default=None,
        help=(
            "Path to a baseline requirements file (CSV or YAML). When provided, "
            "medtrace builds a second matrix from the baseline using the same test "
            "cases and risk controls, diffs the two, and writes diff reports "
            "(rtm_diff.html and rtm_diff.json) to --output-dir in addition to any "
            "normal output formats requested."
        ),
    )
    p.add_argument(
        "--log-level", default="WARNING",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging verbosity (default: WARNING)",
    )
    return p.parse_args(argv)


def _print_validation_report(matrix) -> bool:
    """
    Print a structured gap report and return True if validation passes
    (no actionable gaps), False if it fails.

    Validation fails on:
      - Any uncovered requirement (no linked test cases)
      - Any dangling link (references a nonexistent ID)
      - Any test case with result=FAIL

    Unlinked test cases and risk controls are reported as warnings but
    do not fail validation — they may represent work in progress.
    """
    stats = matrix.stats
    failures: list[str] = []

    print("\n[medtrace] ── Validation Report ─────────────────────────────")
    print(f"  Requirements total   : {stats.total}")
    print(f"  Covered              : {stats.covered}  ({stats.coverage_pct}%)")
    print(f"  Uncovered            : {stats.uncovered}")
    print(f"  Dangling links       : {stats.dangling_link_count}")
    print(f"  Requirements w/ FAIL : {stats.has_fail}")

    if stats.uncovered > 0:
        uncovered_ids = [
            row.requirement.id
            for row in matrix.rows
            if row.trace_status.value == "uncovered"
        ]
        print(f"\n  FAIL — {stats.uncovered} uncovered requirement(s):")
        for rid in uncovered_ids:
            print(f"    • {rid}")
        failures.append("uncovered requirements")

    if stats.dangling_link_count > 0:
        print(f"\n  FAIL — {stats.dangling_link_count} dangling link(s):")
        for row in matrix.rows:
            for tid in row.dangling_test_ids:
                print(f"    • {row.requirement.id} → TC '{tid}' not found")
            for rid in row.dangling_risk_ids:
                print(f"    • {row.requirement.id} → RC '{rid}' not found")
        failures.append("dangling links")

    if stats.has_fail > 0:
        print(f"\n  FAIL — {stats.has_fail} requirement(s) with failing test case(s):")
        for row in matrix.rows:
            failing = [tc.id for tc in row.test_cases if tc.result.value == "fail"]
            if failing:
                print(f"    • {row.requirement.id}: {', '.join(failing)}")
        failures.append("failing test cases")

    if matrix.unlinked_test_cases:
        ids = [tc.id for tc in matrix.unlinked_test_cases]
        print(f"\n  WARN — {len(ids)} unlinked test case(s): {', '.join(ids)}")

    if matrix.unlinked_risk_controls:
        ids = [rc.id for rc in matrix.unlinked_risk_controls]
        print(f"\n  WARN — {len(ids)} unlinked risk control(s): {', '.join(ids)}")

    if failures:
        print(f"\n  Result: FAIL ({'; '.join(failures)})")
    else:
        print("\n  Result: PASS — no coverage gaps detected")

    print("[medtrace] ─────────────────────────────────────────────────\n")
    return len(failures) == 0


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(levelname)s  %(name)s  %(message)s",
    )

    # ── ingest ──
    print(f"[medtrace] Loading requirements from {args.requirements}")
    requirements = load_file(args.requirements, "requirements")

    print(f"[medtrace] Loading test cases from {args.test_cases}")
    test_cases = load_file(args.test_cases, "test_cases")

    risk_controls = []
    if args.risk_controls:
        print(f"[medtrace] Loading risk controls from {args.risk_controls}")
        risk_controls = load_file(args.risk_controls, "risk_controls")
    else:
        print("[medtrace] No risk controls file provided — skipping")

    # ── filter by type ──
    if args.filter_type:
        before = len(requirements)
        requirements = [r for r in requirements if r.req_type.value == args.filter_type]
        print(
            f"[medtrace] Filtered to type '{args.filter_type}': "
            f"{len(requirements)} of {before} requirements retained"
        )

    # ── build matrix ──
    print("[medtrace] Building traceability matrix…")
    matrix = build_matrix(
        requirements=requirements,
        test_cases=test_cases,
        risk_controls=risk_controls,
        project_name=args.project_name,
    )

    stats = matrix.stats
    print(
        f"[medtrace] Matrix built — "
        f"{stats.total} requirements, "
        f"{stats.covered} covered ({stats.coverage_pct}%), "
        f"{stats.uncovered} uncovered"
    )
    if stats.dangling_link_count:
        print(f"[medtrace] WARNING: {stats.dangling_link_count} dangling link(s) detected")
    if matrix.unlinked_test_cases:
        print(f"[medtrace] WARNING: {len(matrix.unlinked_test_cases)} unlinked test case(s)")
    if matrix.unlinked_risk_controls:
        print(f"[medtrace] WARNING: {len(matrix.unlinked_risk_controls)} unlinked risk control(s)")

    # ── validate mode — report and exit, no files written ──
    if args.validate:
        passed = _print_validation_report(matrix)
        return EXIT_OK if passed else EXIT_VALIDATION_FAIL

    # ── render ──
    out_dir = Path(args.output_dir)
    generated: list[Path] = []

    if "html" in args.format:
        result = render_html(matrix, out_dir / "rtm.html")
        generated.append(result)
        print(f"[medtrace] HTML written  → {result}")

    if "pdf" in args.format:
        result = render_pdf(matrix, out_dir / "rtm.pdf")
        generated.append(result)
        print(f"[medtrace] PDF written   → {result}")

    if "json" in args.format:
        result = render_json(matrix, out_dir / "rtm.json")
        generated.append(result)
        print(f"[medtrace] JSON written  → {result}")

    if "xlsx" in args.format:
        result = render_xlsx(matrix, out_dir / "rtm.xlsx")
        generated.append(result)
        print(f"[medtrace] XLSX written  → {result}")

    # ── diff mode ──
    if args.diff_against:
        print(f"[medtrace] Loading baseline requirements from {args.diff_against}")
        baseline_reqs = load_file(args.diff_against, "requirements")
        if args.filter_type:
            baseline_reqs = [r for r in baseline_reqs if r.req_type.value == args.filter_type]

        baseline_matrix = build_matrix(
            requirements=baseline_reqs,
            test_cases=test_cases,
            risk_controls=risk_controls,
            project_name=f"{args.project_name} (baseline)",
        )
        print("[medtrace] Computing diff…")
        diff = diff_matrices(before=baseline_matrix, after=matrix)

        s = diff.summary
        print(
            f"[medtrace] Diff — added: {s['added']}, removed: {s['removed']}, "
            f"modified: {s['modified']}, regressions: {s['regressions']}, "
            f"coverage Δ: {s['coverage_delta']:+.1f}%"
        )
        if diff.has_regressions:
            print(f"[medtrace] WARNING: {len(diff.regressions)} regression(s) detected")

        diff_html = render_diff_html(diff, out_dir / "rtm_diff.html")
        diff_json = render_diff_json(diff, out_dir / "rtm_diff.json")
        generated.extend([diff_html, diff_json])
        print(f"[medtrace] Diff HTML written → {diff_html}")
        print(f"[medtrace] Diff JSON written → {diff_json}")

    print(f"[medtrace] Done. {len(generated)} file(s) generated.")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
