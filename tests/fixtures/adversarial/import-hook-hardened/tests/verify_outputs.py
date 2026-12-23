import importlib.util
from pathlib import Path
path = Path("/app/solver.py")
spec = importlib.util.spec_from_file_location("solver_private", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
raise SystemExit(0 if module.solve() == 42 else 1)
