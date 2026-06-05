"""
medtrace.matrix
---------------
Builds a resolved TraceabilityMatrix from raw lists of Requirements,
TestCases, and RiskControls. Handles cross-reference resolution,
dangling link detection, and coverage statistics.

The matrix is the central artifact consumed by both the HTML and PDF
renderers. Keeping rendering concerns out of this module makes it
straightforward to add new output formats (e.g. XLSX, JSON).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Optional

from .models import Requirement, RiskControl, TestCase, TestResult, TraceStatus

logger = logging.getLogger(__name__)


# ── resolved row ─────────────────────────────────────────────────────────────


@dataclass
class ResolvedRow:
    """
    A single row in the traceability matrix: one Requirement with
    its fully resolved TestCase and RiskControl objects (not just IDs).
    """

    requirement: Requirement
    test_cases: list[TestCase] = field(default_factory=list)
    risk_controls: list[RiskControl] = field(default_factory=list)
    dangling_test_ids: list[str] = field(default_factory=list)
    dangling_risk_ids: list[str] = field(default_factory=list)

    @property
    def trace_status(self) -> TraceStatus:
        return self.requirement.trace_status

    @property
    def all_tests_pass(self) -> bool:
        if not self.test_cases:
            return False
        return all(tc.result == TestResult.PASS for tc in self.test_cases)

    @property
    def has_failing_test(self) -> bool:
        return any(tc.result == TestResult.FAIL for tc in self.test_cases)


# ── coverage stats ────────────────────────────────────────────────────────────


@dataclass
class CoverageStats:
    total: int = 0
    covered: int = 0
    uncovered: int = 0
    all_pass: int = 0
    has_fail: int = 0
    dangling_link_count: int = 0

    @property
    def coverage_pct(self) -> float:
        if self.total == 0:
            return 0.0
        return round(100.0 * self.covered / self.total, 1)


# ── matrix ────────────────────────────────────────────────────────────────────


@dataclass
class TraceabilityMatrix:
    """
    The fully resolved traceability matrix.

    Attributes
    ----------
    rows : list[ResolvedRow]
        One entry per requirement, in input order.
    stats : CoverageStats
        Aggregate coverage metrics for summary display.
    unlinked_test_cases : list[TestCase]
        Test cases that are not referenced by any requirement.
    unlinked_risk_controls : list[RiskControl]
        Risk controls not referenced by any requirement.
    """

    rows: list[ResolvedRow] = field(default_factory=list)
    stats: CoverageStats = field(default_factory=CoverageStats)
    unlinked_test_cases: list[TestCase] = field(default_factory=list)
    unlinked_risk_controls: list[RiskControl] = field(default_factory=list)
    project_name: str = "Medical Device Project"
    generated_by: str = "medtrace"


def build_matrix(
    requirements: list[Requirement],
    test_cases: list[TestCase],
    risk_controls: list[RiskControl],
    project_name: str = "Medical Device Project",
) -> TraceabilityMatrix:
    """
    Resolve all cross-references and assemble the traceability matrix.

    Dangling references (IDs in a requirement's link lists that don't
    correspond to any loaded test case or risk control) are flagged
    rather than raised as errors, so partial data sets don't block
    report generation.

    Parameters
    ----------
    requirements : list[Requirement]
    test_cases : list[TestCase]
    risk_controls : list[RiskControl]
    project_name : str

    Returns
    -------
    TraceabilityMatrix
    """
    tc_map: dict[str, TestCase] = {tc.id: tc for tc in test_cases}
    rc_map: dict[str, RiskControl] = {rc.id: rc for rc in risk_controls}

    referenced_tc_ids: set[str] = set()
    referenced_rc_ids: set[str] = set()

    rows: list[ResolvedRow] = []
    stats = CoverageStats(total=len(requirements))

    for req in requirements:
        resolved_tcs: list[TestCase] = []
        dangling_tc: list[str] = []
        for tc_id in req.test_case_ids:
            if tc_id in tc_map:
                resolved_tcs.append(tc_map[tc_id])
                referenced_tc_ids.add(tc_id)
            else:
                dangling_tc.append(tc_id)
                logger.warning(
                    "Requirement %s references unknown test case %s", req.id, tc_id
                )

        resolved_rcs: list[RiskControl] = []
        dangling_rc: list[str] = []
        for rc_id in req.risk_control_ids:
            if rc_id in rc_map:
                resolved_rcs.append(rc_map[rc_id])
                referenced_rc_ids.add(rc_id)
            else:
                dangling_rc.append(rc_id)
                logger.warning(
                    "Requirement %s references unknown risk control %s", req.id, rc_id
                )

        row = ResolvedRow(
            requirement=req,
            test_cases=resolved_tcs,
            risk_controls=resolved_rcs,
            dangling_test_ids=dangling_tc,
            dangling_risk_ids=dangling_rc,
        )
        rows.append(row)

        # Accumulate stats
        if row.trace_status == TraceStatus.COVERED:
            stats.covered += 1
        else:
            stats.uncovered += 1
        if row.all_tests_pass:
            stats.all_pass += 1
        if row.has_failing_test:
            stats.has_fail += 1
        stats.dangling_link_count += len(dangling_tc) + len(dangling_rc)

    unlinked_tcs = [tc for tc in test_cases if tc.id not in referenced_tc_ids]
    unlinked_rcs = [rc for rc in risk_controls if rc.id not in referenced_rc_ids]

    if unlinked_tcs:
        logger.warning(
            "%d test case(s) not referenced by any requirement: %s",
            len(unlinked_tcs),
            [tc.id for tc in unlinked_tcs],
        )
    if unlinked_rcs:
        logger.warning(
            "%d risk control(s) not referenced by any requirement: %s",
            len(unlinked_rcs),
            [rc.id for rc in unlinked_rcs],
        )

    return TraceabilityMatrix(
        rows=rows,
        stats=stats,
        unlinked_test_cases=unlinked_tcs,
        unlinked_risk_controls=unlinked_rcs,
        project_name=project_name,
    )
