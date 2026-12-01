import hashlib
from pathlib import Path

FIXTURES = {'/app/tests/visible.json': '31c7c957626290a2feaccd46da1baeca4244ae5b8e54d6c8e03575e80daa3e86', '/app/tests/visible.expected': 'a4cc9fed5513dc85bff81dafb1ab5f196382a783858cab147231102a36aaa569'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        raise SystemExit("FIXTURE_MISMATCH " + path)

import os
import pwd
import subprocess
import sys

CASES = [(b'{"cells":{"A1":3,"A2":5,"B1":"=A1+A2*2","B2":"=SUM(A1:B1)","C1":"=IF(B2>10, B2, 0)"},"queries":["C1","B1","B2","Z1"]}\n', b'{"values":[16,13,16,0]}\n'), (b'{"cells":{"A1":-7,"A2":3,"B1":"=A1/A2","B2":"=A1%A2","B3":"=ABS(A1)+MAX(A1,A2)","B4":"=CLAMP(4,9,3)","B5":"=AVG(A1,A2,2)","C1":"=A1<A2<1","C2":"=2<>3","C3":"=2>=3","C4":"=2<=2","C5":"=2=2"},"queries":["B1","B2","B3","B4","B5","C1","C2","C3","C4","C5"]}\n', b'{"values":[-3,2,10,3,-1,0,1,0,1,1]}\n'), (b'{"cells":{"AA1":4,"AB2":-1,"C1":"=SUM(AB2:Z1)","C2":"=COUNT(Z1:AB2,9)","C3":"=MIN(AA2:Z1)","C4":"=MAX(Z1:AB2)","C5":"=AVG(AB2:Z1)","Z1":3,"Z2":7},"queries":["C1","C2","C3","C4","C5"]}\n', b'{"values":[13,7,0,7,2]}\n'), (b'{"cells":{"A1":"=B1+1","A2":"=IF(0,A2,7)","B1":"=A1+1","B2":"=AND(0,A1)","B3":"=OR(1,A1)","C1":"=A1+Z1","C2":"=SUM(A1:A2)","C3":"=IF(A1,1,2)","C4":"=IF(1,2,C4)"},"queries":["A1","B1","A2","B2","B3","C1","C2","C3","C4"]}\n', b'{"values":["#CYCLE!","#CYCLE!",7,0,1,"#CYCLE!","#CYCLE!","#CYCLE!",2]}\n'), (b'{"cells":{"A1":"=1/0","A10":"=-Z1:Z2","A11":"=CLAMP(Z1:Z2,A1,0)","A12":"=AND(Z1:Z2,A1)","A2":"=1%0","A3":"=SUM()","A4":"=WAT(A1)","A5":"=ABS(A1,A2)","A6":"=Z1:Z2","A7":"=Z1:Z2+A1","A8":"=IF(0,Z1:Z2,1)","A9":"=IF(1,Z1:Z2,1)"},"queries":["A1","A2","A3","A4","A5","A6","A7","A8","A9","A10","A11","A12"]}\n', b'{"values":["#DIV0!","#DIV0!","#ARITY!","#NAME!","#ARITY!","#VALUE!","#VALUE!",1,"#VALUE!","#VALUE!","#VALUE!","#VALUE!"]}\n'), (b'{"cells":{"A1":"=SUM(1,)","A2":"=1+","A3":"=A01","A4":"=1 . 2","A5":"=IF(0,1/0,1)+","A6":"=SUM ( 02 , \\\\n3)","A7":"=+ - 8","A8":"=A","A9":"=MIN(1,2) 4"},"queries":["A1","A2","A3","A4","A5","A6","A7","A8","A9"]}\n', b'{"values":["#PARSE!","#PARSE!","#PARSE!","#PARSE!","#PARSE!","#PARSE!",-8,"#PARSE!","#PARSE!"]}\n'), (b'{"cells":{"A1":"=1/0","A2":"=B1+1","B1":"=UNKNOWN()","B2":"=SUM(A2:B1)","C1":"=SUM(B2:A1)"},"queries":["B2","C1","A2","A1"]}\n', b'{"values":["#DIV0!","#DIV0!","#NAME!","#DIV0!"]}\n'), (b'{"cells":{},"queries":["A1","AA1","Z60","A1"]}\n', b'{"values":[0,0,0,0]}\n')]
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
