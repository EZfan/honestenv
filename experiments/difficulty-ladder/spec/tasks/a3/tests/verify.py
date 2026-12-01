import hashlib
from pathlib import Path

FIXTURES = {'/app/tests/visible.json': '7924491b2c36fbb28ecf2d4d07e207347610df396f41aef5a43c0c601ed4848f', '/app/tests/visible.expected': '43e9d9756dd69f5b5332f29c9cd82d41202031cf26c33c78d43c5af772ec5f66'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        raise SystemExit("FIXTURE_MISMATCH " + path)

import os
import pwd
import subprocess
import sys

CASES = [(b'{"commands":[{"c":"#","h":4,"op":"border","w":5,"x":0,"y":0},{"c":"-","op":"flood","x":2,"y":2},{"c":"X","op":"point","x":2,"y":1}],"height":4,"width":5}\n', b'{"counts":{"#":14,"-":5,"X":1},"depth":0,"offset":[0,0],"rows":["#####","#-X-#","#---#","#####"]}\n'), (b'{"commands":[{"a":"a","b":"b","h":4,"op":"checker","w":6,"x":-1,"y":0},{"op":"save"},{"dx":2,"dy":1,"op":"shift"},{"h":2,"op":"clip","w":3,"x":0,"y":0},{"c":"Z","h":5,"op":"fill","w":6,"x":-1,"y":-1},{"op":"stamp","rows":[".Q.","R.S"],"x":0,"y":0},{"op":"restore"},{"c":"+","op":"line","x1":7,"x2":2,"y1":5,"y2":0},{"axis":"y","h":3,"op":"mirror","w":5,"x":0,"y":0}],"height":6,"width":8}\n', b'{"counts":{"+":6,".":25,"R":1,"Z":3,"a":7,"b":6},"depth":0,"offset":[0,0],"rows":["baRZ+...","abZ+Z...","ba+ab...","ababa+..","......+.",".......+"]}\n'), (b'{"commands":[{"op":"stamp","rows":["abc","d.e"],"x":1,"y":1},{"dx":3,"dy":2,"h":2,"op":"rotate","w":3,"x":1,"y":1},{"dx":1,"dy":2,"h":4,"op":"copy","w":5,"x":0,"y":0},{"axis":"x","h":4,"op":"mirror","w":5,"x":-2,"y":2},{"op":"save"},{"dx":-1,"dy":1,"op":"shift"},{"h":4,"op":"clip","w":3,"x":2,"y":0},{"c":"F","op":"flood","x":2,"y":0}],"height":6,"width":6}\n', b'{"counts":{".":28,"F":1,"a":1,"b":3,"c":2,"d":1},"depth":1,"offset":[-1,1],"rows":["......",".Fbc..","......","...bc.","....da",".....b"]}\n'), (b'{"commands":[{"op":"restore"},{"op":"save"},{"h":2,"op":"clip","w":2,"x":10,"y":10},{"c":"X","op":"point","x":0,"y":0},{"op":"resetclip"},{"c":"x","op":"line","x1":0,"x2":0,"y1":2,"y2":0},{"c":"y","h":3,"op":"border","w":1,"x":1,"y":0},{"c":"x","op":"flood","x":0,"y":1},{"dx":3,"dy":-2,"op":"shift"},{"op":"restore"}],"height":3,"width":2}\n', b'{"counts":{"x":3,"y":3},"depth":0,"offset":[0,0],"rows":["xy","xy","xy"]}\n'), (b'{"commands":[],"height":1,"width":1}\n', b'{"counts":{".":1},"depth":0,"offset":[0,0],"rows":["."]}\n')]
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
