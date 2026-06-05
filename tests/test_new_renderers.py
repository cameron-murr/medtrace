"""
tests/test_new_renderers.py
----------------------------
Tests for the JSON, XLSX, and diff renderers, plus CLI integration
of the new --format choices and --diff-against flag.
"""

from __future__ import annotations

import csv
import json
import copy
from pathlib import Path

import pytest
from openpyxl import load_workbook

from medtrace import load_file, build_matrix
from medtrace.renderers import (
    render_json,
    render_xlsx,
    diff_matrices,
    render_diff_json,
    render_diff_html,
)
from medtrace.renderers.diff_renderer import MatrixDiff, RequirementDiff
from medtrace.models import Requirement, RequirementType, TestCase, TestResult, RiskControl
from medtrace.__main__ import main


# ── shared fixtures ───────────────────────────────────────────────────────────

@pytest.fixture
def example_dir() -> Path:
    return Path(__file__).parent.parent / "examples"


@pytest.fixture
def example_matrix(example_dir):
    reqs = load_file(str(example_dir / "requirements.csv"), "requirements")
    tcs  = load_file(str(example_dir / "test_cases.csv"),   "test_cases")
    rcs  = load_file(str(example_dir / "risk_controls.csv"),"risk_controls")
    return build_matrix(reqs, tcs, rcs, project_name="Test Project")


@pytest.fixture
def simple_matrix():
    reqs = [
        Requirement(id="SRS-001", title="Accuracy", description="≤ 2 mm RMS",
                    req_type=RequirementType.FUNCTIONAL, source="UN-001",
                    test_case_ids=["TC-001"], risk_control_ids=["RC-001"]),
        Requirement(id="SRS-002", title="Latency", description="≤ 200 ms",
                    req_type=RequirementType.PERFORMANCE,
                    test_case_ids=["TC-002"]),
        Requirement(id="SRS-003", title="Uncovered req", description="No TC yet",
                    req_type=RequirementType.SAFETY),
    ]
    tcs = [
        TestCase(id="TC-001", title="Phantom accuracy", result=TestResult.PASS),
        TestCase(id="TC-002", title="Latency bench",    result=TestResult.FAIL),
    ]
    rcs = [
        RiskControl(id="RC-001", hazard="Inaccuracy", control_measure="Bounded output"),
    ]
    return build_matrix(reqs, tcs, rcs, project_name="Simple Test")


# ── JSON renderer ─────────────────────────────────────────────────────────────

class TestJSONRenderer:
    def test_file_created(self, simple_matrix, tmp_path):
        out = render_json(simple_matrix, tmp_path / "rtm.json")
        assert out.exists()

    def test_valid_json(self, simple_matrix, tmp_path):
        out = render_json(simple_matrix, tmp_path / "rtm.json")
        doc = json.loads(out.read_text(encoding="utf-8"))
        assert isinstance(doc, dict)

    def test_top_level_keys(self, simple_matrix, tmp_path):
        out = render_json(simple_matrix, tmp_path / "rtm.json")
        doc = json.loads(out.read_text(encoding="utf-8"))
        for key in ("project_name", "generated_at", "stats", "requirements",
                    "unlinked_test_cases", "unlinked_risk_controls"):
            assert key in doc, f"Missing key: {key}"

    def test_project_name(self, simple_matrix, tmp_path):
        out = render_json(simple_matrix, tmp_path / "rtm.json")
        doc = json.loads(out.read_text(encoding="utf-8"))
        assert doc["project_name"] == "Simple Test"

    def test_stats_accuracy(self, simple_matrix, tmp_path):
        out = render_json(simple_matrix, tmp_path / "rtm.json")
        doc = json.loads(out.read_text(encoding="utf-8"))
        s = doc["stats"]
        assert s["total"]    == 3
        assert s["covered"]  == 2
        assert s["uncovered"]== 1
        assert s["has_fail"] == 1

    def test_requirement_fields(self, simple_matrix, tmp_path):
        out = render_json(simple_matrix, tmp_path / "rtm.json")
        doc = json.loads(out.read_text(encoding="utf-8"))
        req = doc["requirements"][0]
        for key in ("id", "title", "description", "type", "source",
                    "trace_status", "test_cases", "risk_controls",
                    "dangling_test_ids", "dangling_risk_ids"):
            assert key in req, f"Missing req key: {key}"

    def test_linked_test_case_in_requirement(self, simple_matrix, tmp_path):
        out = render_json(simple_matrix, tmp_path / "rtm.json")
        doc = json.loads(out.read_text(encoding="utf-8"))
        srs001 = next(r for r in doc["requirements"] if r["id"] == "SRS-001")
        assert len(srs001["test_cases"]) == 1
        assert srs001["test_cases"][0]["id"] == "TC-001"
        assert srs001["test_cases"][0]["result"] == "pass"

    def test_uncovered_requirement_status(self, simple_matrix, tmp_path):
        out = render_json(simple_matrix, tmp_path / "rtm.json")
        doc = json.loads(out.read_text(encoding="utf-8"))
        srs003 = next(r for r in doc["requirements"] if r["id"] == "SRS-003")
        assert srs003["trace_status"] == "uncovered"
        assert srs003["test_cases"] == []

    def test_regulatory_basis_present(self, simple_matrix, tmp_path):
        out = render_json(simple_matrix, tmp_path / "rtm.json")
        doc = json.loads(out.read_text(encoding="utf-8"))
        assert "regulatory_basis" in doc
        assert any("820.30" in b for b in doc["regulatory_basis"])

    def test_creates_parent_dirs(self, simple_matrix, tmp_path):
        out = render_json(simple_matrix, tmp_path / "nested" / "deep" / "rtm.json")
        assert out.exists()

    def test_example_data_round_trip(self, example_matrix, tmp_path):
        out = render_json(example_matrix, tmp_path / "rtm.json")
        doc = json.loads(out.read_text(encoding="utf-8"))
        req_ids = [r["id"] for r in doc["requirements"]]
        assert "SRS-001" in req_ids
        assert "SRS-012" in req_ids
        assert len(req_ids) == 12


# ── XLSX renderer ─────────────────────────────────────────────────────────────

class TestXLSXRenderer:
    def test_file_created(self, simple_matrix, tmp_path):
        out = render_xlsx(simple_matrix, tmp_path / "rtm.xlsx")
        assert out.exists()
        assert out.stat().st_size > 1000

    def test_sheet_names(self, simple_matrix, tmp_path):
        out = render_xlsx(simple_matrix, tmp_path / "rtm.xlsx")
        wb = load_workbook(out)
        assert set(wb.sheetnames) == {"Summary", "RTM", "Test Cases", "Risk Controls"}

    def test_summary_sheet_has_data(self, simple_matrix, tmp_path):
        out = render_xlsx(simple_matrix, tmp_path / "rtm.xlsx")
        wb = load_workbook(out)
        ws = wb["Summary"]
        labels = [ws.cell(row=r, column=1).value for r in range(1, 14) if ws.cell(row=r, column=1).value]
        assert "Total Requirements" in labels
        assert "Coverage %" in labels

    def test_rtm_sheet_row_count(self, simple_matrix, tmp_path):
        out = render_xlsx(simple_matrix, tmp_path / "rtm.xlsx")
        wb = load_workbook(out)
        ws = wb["RTM"]
        # 1 header + 3 requirements = 4 rows
        assert ws.max_row == 4

    def test_rtm_sheet_header(self, simple_matrix, tmp_path):
        out = render_xlsx(simple_matrix, tmp_path / "rtm.xlsx")
        wb = load_workbook(out)
        ws = wb["RTM"]
        headers = [ws.cell(row=1, column=c).value for c in range(1, 12)]
        assert "Req ID" in headers
        assert "Coverage" in headers
        assert "Test Cases" in headers

    def test_rtm_req_ids_present(self, simple_matrix, tmp_path):
        out = render_xlsx(simple_matrix, tmp_path / "rtm.xlsx")
        wb = load_workbook(out)
        ws = wb["RTM"]
        ids = [ws.cell(row=r, column=1).value for r in range(2, ws.max_row + 1)]
        assert "SRS-001" in ids
        assert "SRS-003" in ids

    def test_test_cases_sheet(self, simple_matrix, tmp_path):
        out = render_xlsx(simple_matrix, tmp_path / "rtm.xlsx")
        wb = load_workbook(out)
        ws = wb["Test Cases"]
        # 1 header + 2 test cases
        assert ws.max_row == 3
        tc_ids = [ws.cell(row=r, column=1).value for r in range(2, ws.max_row + 1)]
        assert "TC-001" in tc_ids
        assert "TC-002" in tc_ids

    def test_risk_controls_sheet(self, simple_matrix, tmp_path):
        out = render_xlsx(simple_matrix, tmp_path / "rtm.xlsx")
        wb = load_workbook(out)
        ws = wb["Risk Controls"]
        assert ws.max_row == 2  # 1 header + 1 RC
        assert ws.cell(row=2, column=1).value == "RC-001"

    def test_coverage_value_in_rtm(self, simple_matrix, tmp_path):
        out = render_xlsx(simple_matrix, tmp_path / "rtm.xlsx")
        wb = load_workbook(out)
        ws = wb["RTM"]
        # Column 10 is Coverage
        coverage_values = [ws.cell(row=r, column=10).value for r in range(2, ws.max_row + 1)]
        assert "covered" in coverage_values
        assert "uncovered" in coverage_values

    def test_example_data(self, example_matrix, tmp_path):
        out = render_xlsx(example_matrix, tmp_path / "rtm.xlsx")
        wb = load_workbook(out)
        ws = wb["RTM"]
        # 1 header + 12 requirements
        assert ws.max_row == 13


# ── diff renderer ─────────────────────────────────────────────────────────────

class TestDiffRenderer:

    def _make_modified_matrix(self, example_dir, tmp_path):
        """Return a 'before' and 'after' matrix pair for diff testing."""
        reqs_before = load_file(str(example_dir / "requirements.csv"), "requirements")
        tcs         = load_file(str(example_dir / "test_cases.csv"),   "test_cases")
        rcs         = load_file(str(example_dir / "risk_controls.csv"),"risk_controls")

        # "After" version: remove SRS-012, add a new req, change a test link.
        # deepcopy before mutating — Requirement is a mutable dataclass and
        # modifying it in-place would corrupt the before-matrix too.
        reqs_after = [copy.deepcopy(r) for r in reqs_before if r.id != "SRS-012"]
        reqs_after.append(Requirement(
            id="SRS-013", title="New Req", description="Added in v2",
            req_type=RequirementType.FUNCTIONAL, test_case_ids=["TC-001"]
        ))
        # Change SRS-002's test link to nothing (coverage regression)
        for r in reqs_after:
            if r.id == "SRS-002":
                r.test_case_ids = []

        before = build_matrix(reqs_before, tcs, rcs, project_name="v1.0")
        after  = build_matrix(reqs_after,  tcs, rcs, project_name="v2.0")
        return before, after

    def test_diff_matrices_returns_matrix_diff(self, example_dir, tmp_path):
        before, after = self._make_modified_matrix(example_dir, tmp_path)
        diff = diff_matrices(before, after)
        assert isinstance(diff, MatrixDiff)

    def test_detects_removed_requirement(self, example_dir, tmp_path):
        before, after = self._make_modified_matrix(example_dir, tmp_path)
        diff = diff_matrices(before, after)
        removed = [d for d in diff.requirement_diffs if d.change_type == "removed"]
        assert any(d.req_id == "SRS-012" for d in removed)

    def test_detects_added_requirement(self, example_dir, tmp_path):
        before, after = self._make_modified_matrix(example_dir, tmp_path)
        diff = diff_matrices(before, after)
        added = [d for d in diff.requirement_diffs if d.change_type == "added"]
        assert any(d.req_id == "SRS-013" for d in added)

    def test_detects_coverage_regression(self, example_dir, tmp_path):
        before, after = self._make_modified_matrix(example_dir, tmp_path)
        diff = diff_matrices(before, after)
        regressions = diff.regressions
        # SRS-002 went from covered to uncovered
        assert any(d.req_id == "SRS-002" for d in regressions)

    def test_has_regressions_flag(self, example_dir, tmp_path):
        before, after = self._make_modified_matrix(example_dir, tmp_path)
        diff = diff_matrices(before, after)
        assert diff.has_regressions is True

    def test_no_regressions_on_identical_matrices(self, example_matrix):
        diff = diff_matrices(example_matrix, example_matrix)
        assert diff.has_regressions is False
        assert len(diff.requirement_diffs) == 0

    def test_detects_test_result_change(self):
        """If a TC switches from pass to fail, it's a regression."""
        reqs = [Requirement(id="SRS-001", title="T", description="D",
                            test_case_ids=["TC-001"])]
        tcs_before = [TestCase(id="TC-001", title="T", result=TestResult.PASS)]
        tcs_after  = [TestCase(id="TC-001", title="T", result=TestResult.FAIL)]
        before = build_matrix(reqs, tcs_before, [], project_name="before")
        after  = build_matrix(reqs, tcs_after,  [], project_name="after")
        diff = diff_matrices(before, after)
        assert diff.has_regressions is True
        result_changes = diff.requirement_diffs[0].tc_result_changes
        assert result_changes[0] == {"id": "TC-001", "before": "pass", "after": "fail"}

    def test_coverage_delta_in_summary(self, example_dir, tmp_path):
        before, after = self._make_modified_matrix(example_dir, tmp_path)
        diff = diff_matrices(before, after)
        # After loses SRS-002 coverage and gains SRS-013
        assert isinstance(diff.summary["coverage_delta"], float)

    def test_render_diff_json_creates_file(self, example_dir, tmp_path):
        before, after = self._make_modified_matrix(example_dir, tmp_path)
        diff = diff_matrices(before, after)
        out = render_diff_json(diff, tmp_path / "diff.json")
        assert out.exists()

    def test_render_diff_json_valid_structure(self, example_dir, tmp_path):
        before, after = self._make_modified_matrix(example_dir, tmp_path)
        diff = diff_matrices(before, after)
        out = render_diff_json(diff, tmp_path / "diff.json")
        doc = json.loads(out.read_text(encoding="utf-8"))
        for key in ("summary", "changes", "has_regressions",
                    "before_coverage_pct", "after_coverage_pct"):
            assert key in doc

    def test_render_diff_json_summary_counts(self, example_dir, tmp_path):
        before, after = self._make_modified_matrix(example_dir, tmp_path)
        diff = diff_matrices(before, after)
        out = render_diff_json(diff, tmp_path / "diff.json")
        doc = json.loads(out.read_text(encoding="utf-8"))
        assert doc["summary"]["added"]   >= 1
        assert doc["summary"]["removed"] >= 1

    def test_render_diff_html_creates_file(self, example_dir, tmp_path):
        before, after = self._make_modified_matrix(example_dir, tmp_path)
        diff = diff_matrices(before, after)
        out = render_diff_html(diff, tmp_path / "diff.html")
        assert out.exists()

    def test_render_diff_html_contains_req_ids(self, example_dir, tmp_path):
        before, after = self._make_modified_matrix(example_dir, tmp_path)
        diff = diff_matrices(before, after)
        out = render_diff_html(diff, tmp_path / "diff.html")
        content = out.read_text(encoding="utf-8")
        assert "SRS-012" in content   # removed
        assert "SRS-013" in content   # added
        assert "SRS-002" in content   # regression

    def test_render_diff_html_regression_flag(self, example_dir, tmp_path):
        before, after = self._make_modified_matrix(example_dir, tmp_path)
        diff = diff_matrices(before, after)
        out = render_diff_html(diff, tmp_path / "diff.html")
        content = out.read_text(encoding="utf-8")
        assert "regression" in content.lower()

    def test_no_change_diff_html(self, example_matrix, tmp_path):
        """Identical matrices should produce a clean diff report."""
        diff = diff_matrices(example_matrix, example_matrix)
        out = render_diff_html(diff, tmp_path / "diff.html")
        content = out.read_text(encoding="utf-8")
        assert "No requirement changes detected" in content


# ── CLI integration ───────────────────────────────────────────────────────────

class TestCLINewFormats:
    def test_json_format(self, example_dir, tmp_path):
        exit_code = main([
            "--requirements", str(example_dir / "requirements.csv"),
            "--test-cases",   str(example_dir / "test_cases.csv"),
            "--output-dir",   str(tmp_path),
            "--format",       "json",
        ])
        assert exit_code == 0
        assert (tmp_path / "rtm.json").exists()
        doc = json.loads((tmp_path / "rtm.json").read_text(encoding="utf-8"))
        assert doc["stats"]["total"] == 12

    def test_xlsx_format(self, example_dir, tmp_path):
        exit_code = main([
            "--requirements", str(example_dir / "requirements.csv"),
            "--test-cases",   str(example_dir / "test_cases.csv"),
            "--output-dir",   str(tmp_path),
            "--format",       "xlsx",
        ])
        assert exit_code == 0
        out = tmp_path / "rtm.xlsx"
        assert out.exists()
        wb = load_workbook(out)
        assert "RTM" in wb.sheetnames

    def test_all_four_formats(self, example_dir, tmp_path):
        exit_code = main([
            "--requirements", str(example_dir / "requirements.csv"),
            "--test-cases",   str(example_dir / "test_cases.csv"),
            "--output-dir",   str(tmp_path),
            "--format",       "html", "pdf", "json", "xlsx",
        ])
        assert exit_code == 0
        for fname in ("rtm.html", "rtm.pdf", "rtm.json", "rtm.xlsx"):
            assert (tmp_path / fname).exists(), f"Missing: {fname}"

    def test_diff_against_flag(self, example_dir, tmp_path):
        """--diff-against produces rtm_diff.html and rtm_diff.json."""
        # Create a minimal "v2" requirements file with one req removed
        reqs = load_file(str(example_dir / "requirements.csv"), "requirements")
        v2_reqs = [r for r in reqs if r.id != "SRS-012"]
        v2_path = tmp_path / "reqs_v2.csv"
        import csv as _csv
        with open(v2_path, "w", newline="", encoding="utf-8") as f:
            w = _csv.DictWriter(f, fieldnames=["id","type","title","description","source","parent_id","test_case_ids","risk_control_ids","notes"])
            w.writeheader()
            for r in v2_reqs:
                w.writerow({
                    "id": r.id, "type": r.req_type.value, "title": r.title,
                    "description": r.description, "source": r.source,
                    "parent_id": r.parent_id or "",
                    "test_case_ids": ", ".join(r.test_case_ids),
                    "risk_control_ids": ", ".join(r.risk_control_ids),
                    "notes": r.notes,
                })

        exit_code = main([
            "--requirements", str(v2_path),
            "--test-cases",   str(example_dir / "test_cases.csv"),
            "--output-dir",   str(tmp_path),
            "--format",       "html",
            "--diff-against", str(example_dir / "requirements.csv"),
        ])
        assert exit_code == 0
        assert (tmp_path / "rtm_diff.html").exists()
        assert (tmp_path / "rtm_diff.json").exists()
        diff_doc = json.loads((tmp_path / "rtm_diff.json").read_text(encoding="utf-8"))
        assert diff_doc["summary"]["removed"] == 1

    def test_diff_against_detects_regression(self, example_dir, tmp_path):
        """If after matrix has fewer covered reqs, diff JSON reports regressions."""
        reqs = load_file(str(example_dir / "requirements.csv"), "requirements")
        # Remove TC links from SRS-001 to create a regression
        v2_reqs = []
        import csv as _csv
        v2_path = tmp_path / "reqs_regressed.csv"
        with open(v2_path, "w", newline="", encoding="utf-8") as f:
            w = _csv.DictWriter(f, fieldnames=["id","type","title","description","source","parent_id","test_case_ids","risk_control_ids","notes"])
            w.writeheader()
            for r in reqs:
                tc_ids = "" if r.id == "SRS-001" else ", ".join(r.test_case_ids)
                w.writerow({
                    "id": r.id, "type": r.req_type.value, "title": r.title,
                    "description": r.description, "source": r.source,
                    "parent_id": r.parent_id or "", "test_case_ids": tc_ids,
                    "risk_control_ids": ", ".join(r.risk_control_ids),
                    "notes": r.notes,
                })

        main([
            "--requirements", str(v2_path),
            "--test-cases",   str(example_dir / "test_cases.csv"),
            "--output-dir",   str(tmp_path),
            "--format",       "json",
            "--diff-against", str(example_dir / "requirements.csv"),
        ])
        diff_doc = json.loads((tmp_path / "rtm_diff.json").read_text(encoding="utf-8"))
        assert diff_doc["has_regressions"] is True
