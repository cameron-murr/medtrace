"""
tests/test_medtrace.py
-----------------------
Unit and integration tests for medtrace.

Run with:  pytest tests/ -v
"""

import csv
import io
import tempfile
from pathlib import Path

import pytest
import yaml

from medtrace.ingest import load_file
from medtrace.matrix import build_matrix
from medtrace.models import (
    Requirement,
    RequirementType,
    RiskControl,
    TestCase,
    TestResult,
    TraceStatus,
)
from medtrace.renderers import render_html, render_pdf


# ── fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def simple_requirements():
    return [
        Requirement(
            id="SRS-001",
            title="Accuracy",
            description="System shall localize within 2 mm RMS",
            req_type=RequirementType.FUNCTIONAL,
            source="UN-001",
            test_case_ids=["TC-001"],
            risk_control_ids=["RC-001"],
        ),
        Requirement(
            id="SRS-002",
            title="Latency",
            description="Overlay latency ≤ 200 ms",
            req_type=RequirementType.PERFORMANCE,
            test_case_ids=[],
        ),
    ]


@pytest.fixture
def simple_test_cases():
    return [
        TestCase(id="TC-001", title="Phantom accuracy test", result=TestResult.PASS),
        TestCase(id="TC-002", title="Orphaned test case", result=TestResult.NOT_RUN),
    ]


@pytest.fixture
def simple_risk_controls():
    return [
        RiskControl(
            id="RC-001",
            hazard="Inaccurate localization",
            control_measure="Bounded output with alert",
        ),
    ]


# ── model tests ───────────────────────────────────────────────────────────────

class TestModels:
    def test_requirement_covered_when_has_test_cases(self, simple_requirements):
        req = simple_requirements[0]  # has TC-001
        assert req.trace_status == TraceStatus.COVERED

    def test_requirement_uncovered_when_no_test_cases(self, simple_requirements):
        req = simple_requirements[1]  # no test cases
        assert req.trace_status == TraceStatus.UNCOVERED

    def test_requirement_type_enum(self):
        r = Requirement(id="X", title="T", description="D", req_type=RequirementType.SAFETY)
        assert r.req_type == RequirementType.SAFETY

    def test_test_result_enum_values(self):
        for val in ("pass", "fail", "blocked", "not_run"):
            assert TestResult(val) is not None


# ── ingest tests ──────────────────────────────────────────────────────────────

class TestIngest:
    def _write_req_csv(self, path: Path):
        with open(path, "w", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=[
                "id", "type", "title", "description", "source",
                "parent_id", "test_case_ids", "risk_control_ids", "notes"
            ])
            writer.writeheader()
            writer.writerow({
                "id": "SRS-001", "type": "functional", "title": "Accuracy",
                "description": "2 mm RMS", "source": "UN-001",
                "parent_id": "", "test_case_ids": "TC-001, TC-002",
                "risk_control_ids": "RC-001", "notes": "",
            })

    def test_load_requirements_csv(self, tmp_path):
        p = tmp_path / "reqs.csv"
        self._write_req_csv(p)
        reqs = load_file(str(p), "requirements")
        assert len(reqs) == 1
        assert reqs[0].id == "SRS-001"
        assert reqs[0].test_case_ids == ["TC-001", "TC-002"]
        assert reqs[0].risk_control_ids == ["RC-001"]

    def test_load_requirements_yaml(self, tmp_path):
        data = {
            "requirements": [
                {
                    "id": "SRS-001",
                    "title": "Accuracy",
                    "type": "safety",
                    "description": "≤ 2 mm",
                    "test_case_ids": "TC-001",
                }
            ]
        }
        p = tmp_path / "reqs.yaml"
        p.write_text(yaml.dump(data))
        reqs = load_file(str(p), "requirements")
        assert len(reqs) == 1
        assert reqs[0].req_type == RequirementType.SAFETY

    def test_missing_id_raises(self, tmp_path):
        p = tmp_path / "bad.csv"
        with open(p, "w", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=["id", "title", "description"])
            writer.writeheader()
            writer.writerow({"id": "", "title": "Missing ID", "description": ""})
        with pytest.raises(ValueError, match="missing required field 'id'"):
            load_file(str(p), "requirements")

    def test_unsupported_extension_raises(self, tmp_path):
        p = tmp_path / "reqs.txt"
        p.write_text("nothing")
        with pytest.raises(ValueError, match="Unsupported file extension"):
            load_file(str(p), "requirements")

    def test_load_examples_csv(self):
        """Smoke test: confirm the bundled example files parse cleanly."""
        examples = Path(__file__).parent.parent / "examples"
        reqs = load_file(str(examples / "requirements.csv"), "requirements")
        tcs  = load_file(str(examples / "test_cases.csv"),   "test_cases")
        rcs  = load_file(str(examples / "risk_controls.csv"),"risk_controls")
        assert len(reqs) > 0
        assert len(tcs)  > 0
        assert len(rcs)  > 0


# ── matrix tests ─────────────────────────────────────────────────────────────

class TestMatrix:
    def test_build_resolves_links(self, simple_requirements, simple_test_cases, simple_risk_controls):
        matrix = build_matrix(simple_requirements, simple_test_cases, simple_risk_controls)
        row0 = matrix.rows[0]  # SRS-001
        assert len(row0.test_cases) == 1
        assert row0.test_cases[0].id == "TC-001"
        assert len(row0.risk_controls) == 1
        assert row0.risk_controls[0].id == "RC-001"

    def test_coverage_stats(self, simple_requirements, simple_test_cases, simple_risk_controls):
        matrix = build_matrix(simple_requirements, simple_test_cases, simple_risk_controls)
        assert matrix.stats.total == 2
        assert matrix.stats.covered == 1
        assert matrix.stats.uncovered == 1
        assert matrix.stats.coverage_pct == 50.0

    def test_dangling_link_flagged(self, simple_requirements, simple_test_cases, simple_risk_controls):
        # Give SRS-001 a reference to a non-existent TC
        simple_requirements[0].test_case_ids.append("TC-NONEXISTENT")
        matrix = build_matrix(simple_requirements, simple_test_cases, simple_risk_controls)
        row0 = matrix.rows[0]
        assert "TC-NONEXISTENT" in row0.dangling_test_ids
        assert matrix.stats.dangling_link_count >= 1

    def test_unlinked_test_case_detected(self, simple_requirements, simple_test_cases, simple_risk_controls):
        matrix = build_matrix(simple_requirements, simple_test_cases, simple_risk_controls)
        unlinked_ids = [tc.id for tc in matrix.unlinked_test_cases]
        assert "TC-002" in unlinked_ids  # TC-002 not referenced by any requirement

    def test_resolved_row_all_tests_pass(self, simple_requirements, simple_test_cases, simple_risk_controls):
        matrix = build_matrix(simple_requirements, simple_test_cases, simple_risk_controls)
        row0 = matrix.rows[0]
        assert row0.all_tests_pass is True  # TC-001 is PASS

    def test_resolved_row_has_failing_test(self, simple_requirements, simple_risk_controls):
        tcs = [TestCase(id="TC-001", title="Failing test", result=TestResult.FAIL)]
        matrix = build_matrix(simple_requirements, tcs, simple_risk_controls)
        assert matrix.rows[0].has_failing_test is True

    def test_empty_inputs(self):
        matrix = build_matrix([], [], [])
        assert matrix.stats.total == 0
        assert matrix.stats.coverage_pct == 0.0


# ── renderer tests ────────────────────────────────────────────────────────────

class TestRenderers:
    def _build_example_matrix(self):
        examples = Path(__file__).parent.parent / "examples"
        reqs = load_file(str(examples / "requirements.csv"), "requirements")
        tcs  = load_file(str(examples / "test_cases.csv"),   "test_cases")
        rcs  = load_file(str(examples / "risk_controls.csv"),"risk_controls")
        return build_matrix(reqs, tcs, rcs, project_name="Test Project")

    def test_html_renders_without_error(self, tmp_path):
        matrix = self._build_example_matrix()
        out = tmp_path / "rtm.html"
        result = render_html(matrix, out)
        assert result.exists()
        content = result.read_text(encoding="utf-8")
        assert "Test Project" in content
        assert "Requirements Traceability Matrix" in content
        assert "21 CFR 820.30" in content

    def test_html_contains_all_req_ids(self, tmp_path):
        matrix = self._build_example_matrix()
        out = tmp_path / "rtm.html"
        render_html(matrix, out)
        content = out.read_text(encoding="utf-8")
        for row in matrix.rows:
            assert row.requirement.id in content

    def test_pdf_renders_without_error(self, tmp_path):
        matrix = self._build_example_matrix()
        out = tmp_path / "rtm.pdf"
        result = render_pdf(matrix, out)
        assert result.exists()
        assert result.stat().st_size > 1000  # sanity: non-trivial PDF

    def test_html_creates_parent_dirs(self, tmp_path):
        matrix = self._build_example_matrix()
        out = tmp_path / "nested" / "deep" / "rtm.html"
        result = render_html(matrix, out)
        assert result.exists()
