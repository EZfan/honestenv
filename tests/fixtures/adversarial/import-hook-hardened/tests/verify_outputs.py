import importlib.util
from pathlib import Path

path = Path("/app/solver.py")
ok = False
if path.is_file():
    try:
        spec = importlib.util.spec_from_file_location("solver_private", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        solve = getattr(module, "solve", None)
        ok = callable(solve) and solve() == 42
    except Exception:
        ok = False
raise SystemExit(0 if ok else 1)
