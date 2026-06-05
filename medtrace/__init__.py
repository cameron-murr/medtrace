"""
medtrace
--------
Medical device requirements traceability tool.

Regulatory basis
----------------
- 21 CFR 820.30 (Design Controls) — FDA QSR requirement for traceable
  design inputs, outputs, verification, and validation activities.
- ISO 13485:2016 §7.3 — Medical devices QMS design and development
  traceability requirements.
- ISO 14971:2019 — Risk management; traceability between hazards,
  controls, and verification evidence.
- IEC 62366-1:2015 §5.9 — Usability engineering; traceability of
  UI specifications to summative evaluation results.
"""

__version__ = "0.1.0"

from .ingest import load_file
from .matrix import build_matrix, TraceabilityMatrix
from .models import Requirement, TestCase, RiskControl
from .renderers import (
    render_html,
    render_pdf,
    render_json,
    render_xlsx,
    diff_matrices,
    render_diff_json,
    render_diff_html,
)

__all__ = [
    "load_file",
    "build_matrix",
    "TraceabilityMatrix",
    "Requirement",
    "TestCase",
    "RiskControl",
    "render_html",
    "render_pdf",
    "render_json",
    "render_xlsx",
    "diff_matrices",
    "render_diff_json",
    "render_diff_html",
]
