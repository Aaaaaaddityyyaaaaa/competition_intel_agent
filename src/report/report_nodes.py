from __future__ import annotations

import logging

from src.state import GraphState
from .generate import write_report_files

logger = logging.getLogger(__name__)


def generate_report_node(state: GraphState) -> dict:
    brief_path, evidence_path = write_report_files(state, output_dir=state.output_dir)
    return {"report_path": brief_path, "evidence_path": evidence_path}
