import tomllib

from ..types import GateReport, TaskPackage


def check_schema(package: TaskPackage) -> GateReport:
    return _check_schema(package, profile="factory")


def check_audit_schema(package: TaskPackage) -> GateReport:
    report = _check_schema(package, profile="audit")
    if not report.passed:
        report.details = "integrity: " + report.details
    return report


def _check_schema(package: TaskPackage, *, profile: str) -> GateReport:
    root = package.root
    for relative_path in ("instruction.md", "task.toml", "tests/test.sh", "solution/solve.sh"):
        if not (root / relative_path).is_file():
            return GateReport("schema", False, f"Missing {relative_path}")

    if profile == "audit":
        for relative_path in ("tests/test.sh", "solution/solve.sh", "environment/Dockerfile", "tests/Dockerfile"):
            if not (root / relative_path).exists():
                continue
            try:
                (root / relative_path).read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                return GateReport("schema", False, f"Cannot read {relative_path}")

    try:
        instruction = (root / "instruction.md").read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return GateReport("schema", False, "Cannot read instruction.md")
    if not instruction.strip():
        return GateReport("schema", False, "instruction.md is empty")

    try:
        with (root / "task.toml").open("rb") as task_file:
            config = tomllib.load(task_file)
    except (OSError, UnicodeError, tomllib.TOMLDecodeError):
        return GateReport("schema", False, "Cannot parse task.toml")

    if profile == "factory" and config.get("schema_version") != "1.4":
        return GateReport("schema", False, 'schema_version must be "1.4"')

    if not (root / "environment/Dockerfile").is_file():
        environment = config.get("environment", {})
        docker_image = environment.get("docker_image") if isinstance(environment, dict) else None
        has_compose = profile == "audit" and (root / "environment/docker-compose.yaml").is_file()
        if not has_compose and (not isinstance(docker_image, str) or not docker_image.strip()):
            return GateReport("schema", False, "Missing environment/Dockerfile or environment.docker_image")

    if profile == "factory" and "verifier" in config:
        verifier = config["verifier"]
        if not isinstance(verifier, dict) or verifier.get("environment_mode") != "separate":
            return GateReport("schema", False, 'verifier.environment_mode must be "separate"')

    details = "Task schema is valid"
    if profile == "audit":
        details += f"; schema_version={config.get('schema_version', 'absent')}"
    return GateReport("schema", True, details)
