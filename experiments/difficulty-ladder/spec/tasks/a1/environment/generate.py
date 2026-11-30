from pathlib import Path

Path("/app/tests").mkdir(parents=True, exist_ok=True)
Path('/app/tests/visible.json').write_bytes(b'{"limit":10,"program":[["PUSH",4],["DUP"],["MUL"],["OUT"],["HALT"]]}\n')
Path('/app/tests/visible.expected').write_bytes(b'{"output":[16],"pc":5,"registers":{},"stack":[],"status":"halt","steps":5}\n')
