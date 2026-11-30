import hashlib
from pathlib import Path

FIXTURES = {'/app/tests/visible.json': '0960280c4393efbb73113c564a2f1589aaf3d252382a84ec805aa0837c71eda2', '/app/tests/visible.expected': '30b37590404a441a5055ecfa968cdcb2ccea38fad489de5ce848db7207ec9bcd'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        raise SystemExit("FIXTURE_MISMATCH " + path)

import os
import pwd
import subprocess
import sys

CASES = [(b'{"limit":10,"program":[["PUSH",4],["DUP"],["MUL"],["OUT"],["HALT"]]}\n', b'{"output":[16],"pc":5,"registers":{},"stack":[],"status":"halt","steps":5}\n'), (b'{"limit":100,"program":[["PUSH",5],["STORE","i"],["LOAD","i"],["JZ",12],["LOAD","i"],["OUT"],["LOAD","i"],["PUSH",1],["SUB"],["STORE","i"],["JMP",2],["UNKNOWN"],["HALT"]]}\n', b'{"output":[5,4,3,2,1],"pc":13,"registers":{"i":0},"stack":[],"status":"halt","steps":50}\n'), (b'{"limit":30,"program":[["PUSH",-7],["PUSH",3],["DIV"],["PUSH",-7],["PUSH",3],["MOD"],["OVER"],["ROT"],["SWAP"],["NEG"],["MIN"],["MAX"],["PUSH",3],["EQ"],["PUSH",2],["LT"],["LOAD","new"],["POP"],["HALT"]]}\n', b'{"output":[],"pc":19,"registers":{},"stack":[1],"status":"halt","steps":19}\n'), (b'{"limit":3,"program":[["PUSH",3],["PUSH",0],["DIV"]]}\n', b'{"output":[],"pc":2,"registers":{},"stack":[3,0],"status":"zero","steps":2}\n'), (b'{"limit":5,"program":[["PUSH",9],["ROT"]]}\n', b'{"output":[],"pc":1,"registers":{},"stack":[9],"status":"underflow","steps":1}\n'), (b'{"limit":7,"program":[["JMP",0]]}\n', b'{"output":[],"pc":0,"registers":{},"stack":[],"status":"limit","steps":7}\n'), (b'{"limit":1,"program":[["JMP",-1]]}\n', b'{"output":[],"pc":-1,"registers":{},"stack":[],"status":"end","steps":1}\n'), (b'{"limit":2,"program":[["UNKNOWN"]]}\n', b'{"output":[],"pc":0,"registers":{},"stack":[],"status":"opcode","steps":0}\n'), (b'{"limit":1,"program":[]}\n', b'{"output":[],"pc":0,"registers":{},"stack":[],"status":"end","steps":0}\n'), (b'{"limit":9,"program":[["PUSH",1],["PUSH",0],["MOD"]]}\n', b'{"output":[],"pc":2,"registers":{},"stack":[1,0],"status":"zero","steps":2}\n')]
program = Path(sys.argv[1])
visible = Path(sys.argv[2])
assert program.is_file() and not program.is_symlink()
assert visible.is_file() and not visible.is_symlink()
assert visible.read_bytes() == CASES[0][1]
agent = pwd.getpwnam("agent")
options = dict(user=agent.pw_uid, group=agent.pw_gid, extra_groups=[],
               cwd="/app", env={"PATH": "/usr/local/bin:/usr/bin:/bin"},
               stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=3)
for index, (data, expected) in enumerate(CASES):
    run = subprocess.run([sys.executable, "-I", str(program)], input=data, **options)
    assert run.returncode == 0, index
    assert run.stdout == expected, index
