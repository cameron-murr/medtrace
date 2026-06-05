"""
medtrace.ingest
---------------
Parsers for loading requirements, test cases, and risk controls from
CSV or YAML source files.

CSV and YAML are intentionally supported so teams can choose: YAML for
version-controlled, human-readable specs; CSV for spreadsheet-native
workflows common in regulated industry.

Expected file schemas are documented in examples/. The parser is
tolerant of missing optional fields and will surface clear errors
on missing required fields (id, title).
"""

from __future__ import annotations

import csv
import logging
from pathlib import Path
from typing import Any

import yaml

from .models import (
    Requirement,
    RequirementType,
    RiskControl,
    TestCase,
    TestResult,
)

logger = logging.getLogger(__name__)

# ── helpers ──────────────────────────────────────────────────────────────────


def _split_ids(value: str) -> list[str]:
    """Parse a comma-separated ID list, tolerating whitespace."""
    if not value or not value.strip():
        return []
    return [v.strip() for v in value.split(",") if v.strip()]


def _req_type(value: str) -> RequirementType:
    try:
        return RequirementType(value.lower().strip())
    except ValueError:
        logger.warning("Unknown requirement type %r — defaulting to 'other'", value)
        return RequirementType.OTHER


def _test_result(value: str) -> TestResult:
    try:
        return TestResult(value.lower().strip())
    except ValueError:
        logger.warning("Unknown test result %r — defaulting to 'not_run'", value)
        return TestResult.NOT_RUN


# ── requirements ─────────────────────────────────────────────────────────────


def _requirement_from_dict(row: dict[str, Any], lineno: int = 0) -> Requirement:
    req_id = row.get("id", "").strip()
    if not req_id:
        raise ValueError(f"Requirement at line/index {lineno} is missing required field 'id'")
    title = row.get("title", "").strip()
    if not title:
        raise ValueError(f"Requirement {req_id!r} is missing required field 'title'")

    return Requirement(
        id=req_id,
        title=title,
        description=row.get("description", "").strip(),
        req_type=_req_type(row.get("type", "other")),
        source=row.get("source", "").strip(),
        parent_id=row.get("parent_id", "").strip() or None,
        test_case_ids=_split_ids(row.get("test_case_ids", "")),
        risk_control_ids=_split_ids(row.get("risk_control_ids", "")),
        notes=row.get("notes", "").strip(),
    )


def load_requirements_csv(path: Path) -> list[Requirement]:
    requirements: list[Requirement] = []
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for i, row in enumerate(reader, start=2):  # start=2 → header is row 1
            requirements.append(_requirement_from_dict(row, lineno=i))
    logger.info("Loaded %d requirements from %s", len(requirements), path)
    return requirements


def load_requirements_yaml(path: Path) -> list[Requirement]:
    with open(path, encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    items = data.get("requirements", data) if isinstance(data, dict) else data
    requirements = [_requirement_from_dict(item, lineno=i) for i, item in enumerate(items)]
    logger.info("Loaded %d requirements from %s", len(requirements), path)
    return requirements


# ── test cases ───────────────────────────────────────────────────────────────


def _test_case_from_dict(row: dict[str, Any], lineno: int = 0) -> TestCase:
    tc_id = row.get("id", "").strip()
    if not tc_id:
        raise ValueError(f"TestCase at line/index {lineno} is missing required field 'id'")
    title = row.get("title", "").strip()
    if not title:
        raise ValueError(f"TestCase {tc_id!r} is missing required field 'title'")

    return TestCase(
        id=tc_id,
        title=title,
        description=row.get("description", "").strip(),
        result=_test_result(row.get("result", "not_run")),
        protocol_ref=row.get("protocol_ref", "").strip(),
        notes=row.get("notes", "").strip(),
    )


def load_test_cases_csv(path: Path) -> list[TestCase]:
    test_cases: list[TestCase] = []
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for i, row in enumerate(reader, start=2):
            test_cases.append(_test_case_from_dict(row, lineno=i))
    logger.info("Loaded %d test cases from %s", len(test_cases), path)
    return test_cases


def load_test_cases_yaml(path: Path) -> list[TestCase]:
    with open(path, encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    items = data.get("test_cases", data) if isinstance(data, dict) else data
    test_cases = [_test_case_from_dict(item, lineno=i) for i, item in enumerate(items)]
    logger.info("Loaded %d test cases from %s", len(test_cases), path)
    return test_cases


# ── risk controls ─────────────────────────────────────────────────────────────


def _risk_control_from_dict(row: dict[str, Any], lineno: int = 0) -> RiskControl:
    rc_id = row.get("id", "").strip()
    if not rc_id:
        raise ValueError(f"RiskControl at line/index {lineno} is missing required field 'id'")
    hazard = row.get("hazard", "").strip()
    if not hazard:
        raise ValueError(f"RiskControl {rc_id!r} is missing required field 'hazard'")

    return RiskControl(
        id=rc_id,
        hazard=hazard,
        control_measure=row.get("control_measure", "").strip(),
        control_type=row.get("control_type", "protective_measure").strip(),
        residual_risk=row.get("residual_risk", "").strip(),
        verification_ref=row.get("verification_ref", "").strip(),
        notes=row.get("notes", "").strip(),
    )


def load_risk_controls_csv(path: Path) -> list[RiskControl]:
    risk_controls: list[RiskControl] = []
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for i, row in enumerate(reader, start=2):
            risk_controls.append(_risk_control_from_dict(row, lineno=i))
    logger.info("Loaded %d risk controls from %s", len(risk_controls), path)
    return risk_controls


def load_risk_controls_yaml(path: Path) -> list[RiskControl]:
    with open(path, encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    items = data.get("risk_controls", data) if isinstance(data, dict) else data
    risk_controls = [_risk_control_from_dict(item, lineno=i) for i, item in enumerate(items)]
    logger.info("Loaded %d risk controls from %s", len(risk_controls), path)
    return risk_controls


# ── unified loader ────────────────────────────────────────────────────────────


def load_file(path: str | Path, entity: str) -> list:
    """
    Dispatch to the appropriate loader based on file extension.

    Parameters
    ----------
    path : str or Path
        Path to a .csv or .yaml / .yml file.
    entity : str
        One of 'requirements', 'test_cases', 'risk_controls'.

    Returns
    -------
    list
        Parsed list of the corresponding dataclass instances.
    """
    p = Path(path)
    ext = p.suffix.lower()
    loaders = {
        "requirements": {".csv": load_requirements_csv, ".yaml": load_requirements_yaml, ".yml": load_requirements_yaml},
        "test_cases":   {".csv": load_test_cases_csv,   ".yaml": load_test_cases_yaml,   ".yml": load_test_cases_yaml},
        "risk_controls":{".csv": load_risk_controls_csv,".yaml": load_risk_controls_yaml,".yml": load_risk_controls_yaml},
    }
    if entity not in loaders:
        raise ValueError(f"Unknown entity type {entity!r}. Must be one of: {list(loaders)}")
    if ext not in loaders[entity]:
        raise ValueError(f"Unsupported file extension {ext!r} for {entity}. Use .csv, .yaml, or .yml")
    return loaders[entity][ext](p)
