import hashlib
from pathlib import Path

FIXTURES = {'/app/tests/visible.json': 'e04f7c2c681b8f98a48178b8584181c91e40be8bd4ea2848e6b6f1576d9e3888', '/app/tests/visible.expected': '5afd55212c40debc49a2626de44005a4a7e19b3a94c49c739315f903315ee853'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        raise SystemExit("FIXTURE_MISMATCH " + path)

import os
import pwd
import subprocess
import sys

CASES = [(b'{"capacity":{"A":10,"B":7},"events":[{"id":"box","op":"add","priority":2,"qty":6,"warehouse":"A"},{"op":"query","warehouse":"A"},{"id":"box","new":"bag","op":"split","qty":2},{"id":"bag","op":"move","warehouse":"B"}]}\n', b'{"bookings":{"bag":{"priority":2,"qty":2,"warehouse":"B"},"box":{"priority":2,"qty":4,"warehouse":"A"}},"capacity":{"A":10,"B":7},"free":{"A":6,"B":5},"results":[{"ok":true},{"free":4,"ok":true},{"ok":true},{"ok":true}]}\n'), (b'{"capacity":{"V":5,"W":12},"events":[{"id":"a","op":"add","priority":1,"qty":4,"warehouse":"W"},{"id":"b","op":"add","priority":1,"qty":4,"warehouse":"W"},{"id":"c","op":"add","priority":3,"qty":4,"warehouse":"W"},{"op":"capacity","qty":7,"warehouse":"W"},{"id":"b","op":"add","priority":3,"qty":4,"warehouse":"V"},{"first":"c","op":"swap","second":"b"},{"first":"c","op":"merge","second":"a"},{"id":"c","op":"resize","qty":6},{"id":"c","op":"cancel"}]}\n', b'{"bookings":{"b":{"priority":3,"qty":4,"warehouse":"W"}},"capacity":{"V":5,"W":7},"free":{"V":5,"W":3},"results":[{"ok":true},{"ok":true},{"ok":true},{"evicted":["b","a"],"ok":true},{"ok":true},{"ok":true},{"ok":false,"reason":"missing"},{"ok":false,"reason":"space"},{"ok":true}]}\n'), (b'{"capacity":{"A":5,"B":4},"events":[{"id":"x","op":"add","priority":0,"qty":5,"warehouse":"A"},{"id":"y","op":"add","priority":2,"qty":3,"warehouse":"B"},{"first":"x","op":"swap","second":"y"},{"id":"x","op":"move","warehouse":"A"},{"id":"x","op":"resize","qty":6},{"id":"x","new":"y","op":"split","qty":5},{"id":"x","new":"z","op":"split","qty":5},{"first":"x","op":"merge","second":"x"},{"first":"x","op":"merge","second":"y"},{"op":"query","warehouse":"B"}]}\n', b'{"bookings":{"x":{"priority":0,"qty":5,"warehouse":"A"},"y":{"priority":2,"qty":3,"warehouse":"B"}},"capacity":{"A":5,"B":4},"free":{"A":0,"B":1},"results":[{"ok":true},{"ok":true},{"ok":false,"reason":"space"},{"ok":true},{"ok":false,"reason":"space"},{"ok":false,"reason":"exists"},{"ok":false,"reason":"quantity"},{"ok":false,"reason":"same"},{"ok":false,"reason":"warehouse"},{"free":1,"ok":true}]}\n'), (b'{"capacity":{"X":10},"events":[{"id":"missing","op":"cancel"},{"id":"p","op":"add","priority":0,"qty":1,"warehouse":"ZZ"},{"id":"p","op":"add","priority":0,"qty":11,"warehouse":"X"},{"id":"p","op":"add","priority":-1,"qty":5,"warehouse":"X"},{"id":"q","op":"add","priority":0,"qty":3,"warehouse":"X"},{"first":"p","op":"merge","second":"q"},{"id":"q","op":"priority","priority":-1},{"first":"p","op":"merge","second":"q"},{"id":"p","op":"add","priority":2,"qty":1,"warehouse":"X"},{"op":"query","warehouse":"ZZ"},{"op":"capacity","qty":9,"warehouse":"ZZ"}]}\n', b'{"bookings":{"p":{"priority":-1,"qty":8,"warehouse":"X"}},"capacity":{"X":10},"free":{"X":2},"results":[{"ok":false,"reason":"missing"},{"ok":false,"reason":"warehouse"},{"ok":false,"reason":"space"},{"ok":true},{"ok":true},{"ok":false,"reason":"priority"},{"ok":true},{"ok":true},{"ok":false,"reason":"exists"},{"ok":false,"reason":"warehouse"},{"ok":false,"reason":"warehouse"}]}\n'), (b'{"capacity":{},"events":[]}\n', b'{"bookings":{},"capacity":{},"free":{},"results":[]}\n')]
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
