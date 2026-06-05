"""
tests/test_cli.py
-----------------
Integration tests for the medtrace CLI (__main__.py).

These tests invoke the CLI via its Python entry point (main()) rather
than subprocess, which keeps them fast while still exercising the full
argument-parsing and dispatch path.
"""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from medtrace.__main__ import main


# ── shared fixtures ───────────────────────────────────────────────────────────

@pytest.fixture
def example_dir() -> Path:
    return Path(__file__).parent.parent / "examples"


@pytest.fixture
def minimal_inputs(tmp_path) -> dict[str, str]:
    """Write the smallest valid CSV inputs to a temp directory."""
    req_path = tmp_path / "reqs.csv"
    tc_path  = tmp_path / "tcs.csv"
    rc_path  = tmp_path / "rcs.csv"

    with open(req_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["id","type","title","description","source","parent_id","test_case_ids","risk_control_ids","notes"])
        w.writeheader()
        w.writerow({"id": "SRS-001", "type": "safety", "title": "Accuracy",
                    "description": "≤ 2 mm RMS", "source": "UN-001",
                    "parent_id": "", "test_case_ids": "TC-001",
                    "risk_control_ids": "RC-001", "notes": ""})
        w.writerow({"id": "SRS-002", "type": "functional", "title": "Latency",
                    "description": "≤ 200 ms", "source": "UN-002",
                    "parent_id": "", "test_case_ids": "",
                    "risk_control_ids": "", "notes": ""})

    with open(tc_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["id","title","description","result","protocol_ref","notes"])
        w.writeheader()
        w.writerow({"id": "TC-001", "title": "Phantom accuracy",
                    "description": "", "result": "pass",
                    "protocol_ref": "TP-001", "notes": ""})

    with open(rc_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["id","hazard","control_measure","control_type","residual_risk","verification_ref","notes"])
        w.writeheader()
        w.writerow({"id": "RC-001", "hazard": "Inaccurate localization",
                    "control_measure": "Bounded output", "control_type": "inherent_safety",
                    "residual_risk": "Remote", "verification_ref": "TC-001", "notes": ""})

    return {
        "requirements":  str(req_path),
        "test_cases":    str(tc_path),
        "risk_controls": str(rc_path),
    }


# ── basic invocation ──────────────────────────────────────────────────────────

class TestCLIBasic:
    def test_html_output_created(self, minimal_inputs, tmp_path):
        out = tmp_path / "out"
        exit_code = main([
            "--requirements",  minimal_inputs["requirements"],
            "--test-cases",    minimal_inputs["test_cases"],
            "--risk-controls", minimal_inputs["risk_controls"],
            "--output-dir",    str(out),
            "--format",        "html",
        ])
        assert exit_code == 0
        assert (out / "rtm.html").exists()

    def test_pdf_output_created(self, minimal_inputs, tmp_path):
        out = tmp_path / "out"
        exit_code = main([
            "--requirements",  minimal_inputs["requirements"],
            "--test-cases",    minimal_inputs["test_cases"],
            "--output-dir",    str(out),
            "--format",        "pdf",
        ])
        assert exit_code == 0
        assert (out / "rtm.pdf").exists()

    def test_both_formats(self, minimal_inputs, tmp_path):
        out = tmp_path / "out"
        exit_code = main([
            "--requirements",  minimal_inputs["requirements"],
            "--test-cases",    minimal_inputs["test_cases"],
            "--risk-controls", minimal_inputs["risk_controls"],
            "--output-dir",    str(out),
            "--format",        "html", "pdf",
        ])
        assert exit_code == 0
        assert (out / "rtm.html").exists()
        assert (out / "rtm.pdf").exists()

    def test_project_name_appears_in_html(self, minimal_inputs, tmp_path):
        out = tmp_path / "out"
        main([
            "--requirements", minimal_inputs["requirements"],
            "--test-cases",   minimal_inputs["test_cases"],
            "--output-dir",   str(out),
            "--format",       "html",
            "--project-name", "Cameron Test Device v9",
        ])
        content = (out / "rtm.html").read_text(encoding="utf-8")
        assert "Cameron Test Device v9" in content

    def test_no_risk_controls_flag(self, minimal_inputs, tmp_path):
        """Risk controls are optional — omitting --risk-controls should succeed."""
        out = tmp_path / "out"
        exit_code = main([
            "--requirements", minimal_inputs["requirements"],
            "--test-cases",   minimal_inputs["test_cases"],
            "--output-dir",   str(out),
            "--format",       "html",
        ])
        assert exit_code == 0
        assert (out / "rtm.html").exists()

    def test_output_dir_created_if_missing(self, minimal_inputs, tmp_path):
        out = tmp_path / "deeply" / "nested" / "output"
        assert not out.exists()
        main([
            "--requirements", minimal_inputs["requirements"],
            "--test-cases",   minimal_inputs["test_cases"],
            "--output-dir",   str(out),
            "--format",       "html",
        ])
        assert (out / "rtm.html").exists()


# ── example data end-to-end ───────────────────────────────────────────────────

class TestCLIExamples:
    def test_example_csv_full_run(self, example_dir, tmp_path):
        """Full pipeline against the bundled example files."""
        out = tmp_path / "out"
        exit_code = main([
            "--requirements",  str(example_dir / "requirements.csv"),
            "--test-cases",    str(example_dir / "test_cases.csv"),
            "--risk-controls", str(example_dir / "risk_controls.csv"),
            "--project-name",  "Needle Navigation System v1.2",
            "--output-dir",    str(out),
            "--format",        "html", "pdf",
        ])
        assert exit_code == 0
        html = (out / "rtm.html").read_text(encoding="utf-8")
        assert "Needle Navigation System v1.2" in html
        assert "SRS-001" in html
        assert "SRS-012" in html
        assert "21 CFR 820.30" in html

    def test_example_yaml_requirements(self, example_dir, tmp_path):
        """YAML requirements file parses and renders without error."""
        out = tmp_path / "out"
        exit_code = main([
            "--requirements", str(example_dir / "requirements.yaml"),
            "--test-cases",   str(example_dir / "test_cases.csv"),
            "--output-dir",   str(out),
            "--format",       "html",
        ])
        assert exit_code == 0
        assert (out / "rtm.html").exists()

    def test_html_contains_regulatory_footer(self, example_dir, tmp_path):
        out = tmp_path / "out"
        main([
            "--requirements", str(example_dir / "requirements.csv"),
            "--test-cases",   str(example_dir / "test_cases.csv"),
            "--output-dir",   str(out),
            "--format",       "html",
        ])
        content = (out / "rtm.html").read_text(encoding="utf-8")
        assert "ISO 13485" in content
        assert "ISO 14971" in content

    def test_pdf_is_nonempty(self, example_dir, tmp_path):
        out = tmp_path / "out"
        main([
            "--requirements", str(example_dir / "requirements.csv"),
            "--test-cases",   str(example_dir / "test_cases.csv"),
            "--output-dir",   str(out),
            "--format",       "pdf",
        ])
        assert (out / "rtm.pdf").stat().st_size > 5000


# ── --validate flag ───────────────────────────────────────────────────────────

class TestCLIValidate:
    def test_validate_passes_on_clean_data(self, tmp_path):
        """All requirements covered, no failures → exit 0."""
        req_path = tmp_path / "reqs.csv"
        tc_path  = tmp_path / "tcs.csv"

        with open(req_path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["id","type","title","description","source","parent_id","test_case_ids","risk_control_ids","notes"])
            w.writeheader()
            w.writerow({"id": "SRS-001", "type": "functional", "title": "T",
                        "description": "D", "source": "", "parent_id": "",
                        "test_case_ids": "TC-001", "risk_control_ids": "", "notes": ""})

        with open(tc_path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["id","title","description","result","protocol_ref","notes"])
            w.writeheader()
            w.writerow({"id": "TC-001", "title": "Passing test", "description": "",
                        "result": "pass", "protocol_ref": "", "notes": ""})

        exit_code = main([
            "--requirements", str(req_path),
            "--test-cases",   str(tc_path),
            "--validate",
        ])
        assert exit_code == 0

    def test_validate_fails_on_uncovered_requirement(self, minimal_inputs):
        """SRS-002 in minimal_inputs has no test cases → exit 1."""
        exit_code = main([
            "--requirements", minimal_inputs["requirements"],
            "--test-cases",   minimal_inputs["test_cases"],
            "--validate",
        ])
        assert exit_code == 1

    def test_validate_fails_on_failing_test(self, tmp_path):
        req_path = tmp_path / "reqs.csv"
        tc_path  = tmp_path / "tcs.csv"

        with open(req_path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["id","type","title","description","source","parent_id","test_case_ids","risk_control_ids","notes"])
            w.writeheader()
            w.writerow({"id": "SRS-001", "type": "safety", "title": "T",
                        "description": "D", "source": "", "parent_id": "",
                        "test_case_ids": "TC-001", "risk_control_ids": "", "notes": ""})

        with open(tc_path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["id","title","description","result","protocol_ref","notes"])
            w.writeheader()
            w.writerow({"id": "TC-001", "title": "Failing test", "description": "",
                        "result": "fail", "protocol_ref": "", "notes": ""})

        exit_code = main([
            "--requirements", str(req_path),
            "--test-cases",   str(tc_path),
            "--validate",
        ])
        assert exit_code == 1

    def test_validate_fails_on_dangling_link(self, tmp_path):
        req_path = tmp_path / "reqs.csv"
        tc_path  = tmp_path / "tcs.csv"

        with open(req_path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["id","type","title","description","source","parent_id","test_case_ids","risk_control_ids","notes"])
            w.writeheader()
            w.writerow({"id": "SRS-001", "type": "functional", "title": "T",
                        "description": "D", "source": "", "parent_id": "",
                        "test_case_ids": "TC-MISSING", "risk_control_ids": "", "notes": ""})

        with open(tc_path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["id","title","description","result","protocol_ref","notes"])
            w.writeheader()
            w.writerow({"id": "TC-001", "title": "Unrelated test", "description": "",
                        "result": "pass", "protocol_ref": "", "notes": ""})

        exit_code = main([
            "--requirements", str(req_path),
            "--test-cases",   str(tc_path),
            "--validate",
        ])
        assert exit_code == 1

    def test_validate_does_not_write_files(self, minimal_inputs, tmp_path):
        """--validate must not write any output files."""
        out = tmp_path / "out"
        main([
            "--requirements", minimal_inputs["requirements"],
            "--test-cases",   minimal_inputs["test_cases"],
            "--output-dir",   str(out),
            "--validate",
        ])
        assert not (out / "rtm.html").exists()
        assert not (out / "rtm.pdf").exists()

    def test_validate_example_data(self, example_dir, tmp_path):
        """Example data has known gaps (SRS-012, TC-007 fail) → exit 1."""
        exit_code = main([
            "--requirements",  str(example_dir / "requirements.csv"),
            "--test-cases",    str(example_dir / "test_cases.csv"),
            "--risk-controls", str(example_dir / "risk_controls.csv"),
            "--validate",
        ])
        assert exit_code == 1


# ── --filter-type flag ────────────────────────────────────────────────────────

class TestCLIFilterType:
    def test_filter_reduces_requirements(self, example_dir, tmp_path):
        """Filtering to 'safety' should produce fewer rows than unfiltered."""
        out_all    = tmp_path / "all"
        out_safety = tmp_path / "safety"

        main([
            "--requirements", str(example_dir / "requirements.csv"),
            "--test-cases",   str(example_dir / "test_cases.csv"),
            "--output-dir",   str(out_all),
            "--format",       "html",
        ])
        main([
            "--requirements", str(example_dir / "requirements.csv"),
            "--test-cases",   str(example_dir / "test_cases.csv"),
            "--output-dir",   str(out_safety),
            "--format",       "html",
            "--filter-type",  "safety",
        ])

        all_content    = (out_all    / "rtm.html").read_text(encoding="utf-8")
        safety_content = (out_safety / "rtm.html").read_text(encoding="utf-8")

        # SRS-004 and SRS-008 are safety; SRS-001 (functional) should not appear
        assert 'class="req-id">SRS-004' in safety_content
        assert 'class="req-id">SRS-004' in safety_content
        assert 'class="req-id">SRS-008' in safety_content
        # SRS-001 is functional — must not appear as a requirement row
        assert 'class="req-id">SRS-001' not in safety_content
        assert len(safety_content) < len(all_content)

    def test_filter_usability_type(self, example_dir, tmp_path):
        out = tmp_path / "out"
        main([
            "--requirements", str(example_dir / "requirements.csv"),
            "--test-cases",   str(example_dir / "test_cases.csv"),
            "--output-dir",   str(out),
            "--format",       "html",
            "--filter-type",  "usability",
        ])
        content = (out / "rtm.html").read_text(encoding="utf-8")
        assert 'class="req-id">SRS-005' in content   # usability requirement row
        assert 'class="req-id">SRS-001' not in content  # functional — not a row

    def test_filter_with_validate(self, example_dir):
        """--filter-type and --validate can be combined."""
        exit_code = main([
            "--requirements", str(example_dir / "requirements.csv"),
            "--test-cases",   str(example_dir / "test_cases.csv"),
            "--filter-type",  "performance",
            "--validate",
        ])
        # performance reqs (SRS-003, SRS-009) are covered, no dangling links → pass
        assert exit_code == 0

    def test_filter_empty_result_runs_without_error(self, example_dir, tmp_path):
        """Filtering to a type with no matching requirements should not crash."""
        out = tmp_path / "out"
        exit_code = main([
            "--requirements", str(example_dir / "requirements.csv"),
            "--test-cases",   str(example_dir / "test_cases.csv"),
            "--output-dir",   str(out),
            "--format",       "html",
            "--filter-type",  "other",  # no 'other' reqs in example data
        ])
        assert exit_code == 0


# ── coverage gaps and warnings ────────────────────────────────────────────────

class TestCLIWarnings:
    def test_dangling_link_does_not_crash(self, tmp_path):
        """A requirement referencing a nonexistent TC ID should warn, not crash."""
        req_path = tmp_path / "reqs.csv"
        tc_path  = tmp_path / "tcs.csv"

        with open(req_path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["id","type","title","description","source","parent_id","test_case_ids","risk_control_ids","notes"])
            w.writeheader()
            w.writerow({"id": "SRS-001", "type": "functional", "title": "T",
                        "description": "D", "source": "", "parent_id": "",
                        "test_case_ids": "TC-DOESNOTEXIST",
                        "risk_control_ids": "", "notes": ""})

        with open(tc_path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["id","title","description","result","protocol_ref","notes"])
            w.writeheader()
            w.writerow({"id": "TC-001", "title": "Something", "description": "",
                        "result": "pass", "protocol_ref": "", "notes": ""})

        out = tmp_path / "out"
        exit_code = main([
            "--requirements", str(req_path),
            "--test-cases",   str(tc_path),
            "--output-dir",   str(out),
            "--format",       "html",
        ])
        assert exit_code == 0
        assert (out / "rtm.html").exists()

    def test_uncovered_requirement_in_html(self, minimal_inputs, tmp_path):
        """SRS-002 in minimal_inputs has no test cases — should appear as uncovered."""
        out = tmp_path / "out"
        main([
            "--requirements", minimal_inputs["requirements"],
            "--test-cases",   minimal_inputs["test_cases"],
            "--output-dir",   str(out),
            "--format",       "html",
        ])
        content = (out / "rtm.html").read_text(encoding="utf-8")
        assert "uncovered" in content
