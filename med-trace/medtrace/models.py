"""
medtrace.models
---------------
Dataclasses representing the core entities in a medical device requirements
traceability system: Requirements, TestCases, and RiskControls.

Regulatory grounding:
  - 21 CFR 820.30(j): design history file must include procedures for design
    verification and validation, including traceability between requirements
    and test results.
  - ISO 13485:2016 §7.3.3 / §7.3.6: requires traceable linkage from design
    inputs → design outputs → verification/validation results.
  - IEC 62366-1:2015 §5.9: usability engineering file must trace UI
    specifications to summative evaluation results (applicable for HFE-driven
    requirements).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class RequirementType(str, Enum):
    FUNCTIONAL = "functional"
    PERFORMANCE = "performance"
    SAFETY = "safety"
    USABILITY = "usability"
    REGULATORY = "regulatory"
    INTERFACE = "interface"
    OTHER = "other"


class TraceStatus(str, Enum):
    COVERED = "covered"        # At least one linked test case exists
    UNCOVERED = "uncovered"    # No linked test cases
    PARTIAL = "partial"        # Linked but marked incomplete


class TestResult(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    BLOCKED = "blocked"
    NOT_RUN = "not_run"


@dataclass
class Requirement:
    """
    A single design input or derived requirement.

    Attributes
    ----------
    id : str
        Unique identifier (e.g. "SRS-001").
    title : str
        Short human-readable label.
    description : str
        Full requirement statement in testable form.
    req_type : RequirementType
        Classification used to filter and report.
    source : str
        Origin of the requirement — e.g. "User Need UN-003",
        "ISO 11135", "510(k) predicate comparison".
    parent_id : Optional[str]
        ID of a higher-level requirement this is derived from,
        supporting hierarchical traceability.
    test_case_ids : list[str]
        IDs of TestCase objects that verify this requirement.
    risk_control_ids : list[str]
        IDs of RiskControl objects that mitigate hazards associated
        with this requirement.
    notes : str
        Free-text notes for auditors or reviewers.
    """

    id: str
    title: str
    description: str
    req_type: RequirementType = RequirementType.OTHER
    source: str = ""
    parent_id: Optional[str] = None
    test_case_ids: list[str] = field(default_factory=list)
    risk_control_ids: list[str] = field(default_factory=list)
    notes: str = ""

    @property
    def trace_status(self) -> TraceStatus:
        if not self.test_case_ids:
            return TraceStatus.UNCOVERED
        return TraceStatus.COVERED


@dataclass
class TestCase:
    """
    A verification or validation test case.

    Attributes
    ----------
    id : str
        Unique identifier (e.g. "TC-001").
    title : str
        Short description of what is being tested.
    description : str
        Procedure summary or reference to test protocol document.
    result : TestResult
        Current execution result.
    protocol_ref : str
        Document or section reference (e.g. "TP-003 §4.2").
    notes : str
        Observations, deviations, or review comments.
    """

    id: str
    title: str
    description: str = ""
    result: TestResult = TestResult.NOT_RUN
    protocol_ref: str = ""
    notes: str = ""


@dataclass
class RiskControl:
    """
    A risk control measure per ISO 14971.

    Attributes
    ----------
    id : str
        Unique identifier (e.g. "RC-001").
    hazard : str
        Hazard or hazardous situation being addressed.
    control_measure : str
        Description of the implemented control (inherent safety by
        design, protective measures, or information for safety).
    control_type : str
        One of: "inherent_safety", "protective_measure", "info_for_safety".
    residual_risk : str
        Qualitative or quantitative residual risk statement.
    verification_ref : str
        Reference to evidence that the control was implemented
        (e.g. test case ID, inspection record, analysis).
    notes : str
        Free-text notes.
    """

    id: str
    hazard: str
    control_measure: str
    control_type: str = "protective_measure"
    residual_risk: str = ""
    verification_ref: str = ""
    notes: str = ""
