import hashlib
from pathlib import Path

FIXTURES = {'/app/tests/visible.json': 'b03c32bd26152f0b18aad5add832bd145fc6a6465b8fcf5029dc0c85ec089d3b', '/app/tests/visible.expected': 'd59ac067e44abf06b63e5cb95875125a06f4973a537d09d49b69aae0b3e1d891'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        raise SystemExit("FIXTURE_MISMATCH " + path)

import os
import pwd
import subprocess
import sys

CASES = [(b'{"source":"let x = 3; repeat 2 {set x=x*2; print x;} if x >= 12 {print clamp(x, -1, 10);} else {print 0;}"}\n', b'{"error":null,"output":[6,12,10],"variables":{"x":12}}\n'), (b'{"source":"let _a1=0004; # comment\\n print 1+2*3; print -7/3; print -7%3; print !(1<2); print 1<2<1; print (8-3)-2; print abs(-5)+min(4,6)+max(7,2); print clamp(4,9,3); print 0&&missing; print 1||missing; print 1&&2; print 0||0; assert 3!=4;"}\n', b'{"error":null,"output":[7,-3,2,0,0,3,16,3,0,1,1,0],"variables":{"_a1":4}}\n'), (b'{"source":"let count=3; repeat count {set count=count-1; if count==1 {let j=5;} else {print count;}} print j;"}\n', b'{"error":null,"output":[2,0,5],"variables":{"count":0,"j":5}}\n'), (b'{"source":"let x=2; print x; set x=7/0; print x;"}\n', b'{"error":{"at":25,"kind":"zero"},"output":[2],"variables":{"x":2}}\n'), (b'{"source":"print 1; let a=2; let a=missing;"}\n', b'{"error":{"at":22,"kind":"duplicate"},"output":[1],"variables":{"a":2}}\n'), (b'{"source":"set z=unknown(1);"}\n', b'{"error":{"at":4,"kind":"name"},"output":[],"variables":{}}\n'), (b'{"source":"print min(missing);"}\n', b'{"error":{"at":6,"kind":"arity"},"output":[],"variables":{}}\n'), (b'{"source":"print mystery(missing);"}\n', b'{"error":{"at":6,"kind":"function"},"output":[],"variables":{}}\n'), (b'{"source":"let b=1; print b; assert 0;"}\n', b'{"error":{"at":18,"kind":"assert"},"output":[1],"variables":{"b":1}}\n'), (b'{"source":"repeat -1 {print 2;}"}\n', b'{"error":{"at":0,"kind":"range"},"output":[],"variables":{}}\n'), (b'{"source":"print 1; if 1 {print 4;"}\n', b'{"error":{"at":23,"kind":"parse"},"output":[],"variables":{}}\n'), (b'{"source":"print 1; @"}\n', b'{"error":{"at":9,"kind":"lex"},"output":[],"variables":{}}\n'), (b'{"source":"print 1; else {print 2;}"}\n', b'{"error":{"at":9,"kind":"parse"},"output":[],"variables":{}}\n'), (b'{"source":"print (1+);"}\n', b'{"error":{"at":9,"kind":"parse"},"output":[],"variables":{}}\n'), (b'{"source":"print a;"}\n', b'{"error":{"at":6,"kind":"name"},"output":[],"variables":{}}\n'), (b'{"source":""}\n', b'{"error":null,"output":[],"variables":{}}\n')]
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
