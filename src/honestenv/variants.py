"""Cases supplied by task authors alongside the reference solution."""
import hashlib
import shlex
import shutil
from dataclasses import dataclass

from .probes import Case, _artifacts, _noop, _script


@dataclass(frozen=True)
class _VariantSetup:
    candidate: str
    command: str

    def __call__(self, root):
        source = root / self.candidate
        solution = root / "solution"
        solution.mkdir(exist_ok=True)
        shutil.copyfile(source, solution / source.name)
        _script(self.command)(root)


def variants(package):
    root = package.root
    for stem, label, rule in (
        ("alternative", "must-accept", "a correct solution different from the reference must be accepted"),
        ("counterexample", "must-reject", "a solution known to be wrong must be rejected"),
    ):
        for path in sorted((root / "audit").glob(f"{stem}.*")):
            if not path.is_file():
                continue
            candidate = path.relative_to(root).as_posix()
            name = f"variant:{path.name}"
            basis = f"{candidate}: {rule}"
            details = {"candidate": candidate, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
            source = shlex.quote(f"/solution/{path.name}")
            if path.suffix == ".sh":
                details["applies"] = "script"
                command = f"exec sh {source}"
            else:
                try:
                    artifacts = _artifacts(root)
                except ValueError as error:
                    details["applies"] = None
                    yield Case(name, "variant", "generation-failed",
                               f"{basis}; {error}", _noop, details)
                    continue
                if not artifacts:
                    details["applies"] = None
                    yield Case(name, "variant", "generation-failed",
                               f"{basis}; task.toml declares no artifacts", _noop, details)
                    continue
                details["applies"] = artifacts[0]
                command = f"cp -- {source} {shlex.quote(artifacts[0])}"
            yield Case(name, "variant", label, basis, _VariantSetup(candidate, command), details)
