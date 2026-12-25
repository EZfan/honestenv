"""SARIF, git-based task selection, and GitHub Actions reporting."""

from .github_annotations import emit_check_annotations, emit_state_annotations
from .git_tasks import changed_task_dirs, collect_changed_paths, list_task_dirs
from .sarif import build_sarif_document, build_sarif_from_audit_state, build_sarif_from_check_reports, write_sarif

__all__ = [
    "build_sarif_document",
    "build_sarif_from_audit_state",
    "build_sarif_from_check_reports",
    "write_sarif",
    "changed_task_dirs",
    "collect_changed_paths",
    "list_task_dirs",
    "emit_state_annotations",
    "emit_check_annotations",
]