from .. import harbor_cli
from ..types import GateReport, TaskPackage


def check_lint(package: TaskPackage, timeout: float | None = None) -> GateReport:
    result = harbor_cli.lint(package.root) if timeout is None else harbor_cli.lint(package.root, timeout=timeout)
    details = (result.stderr or result.stdout).strip()
    if not details:
        details = (
            "harbor lint clean"
            if result.returncode == 0
            else f"harbor lint exited with status {result.returncode} and no output"
        )
    return GateReport(
        name="lint",
        passed=result.returncode == 0,
        details=details,
    )
