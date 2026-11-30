import hashlib
from pathlib import Path

FIXTURES = {'/app/tests/visible.json': '7d5eea9fbc1d13c8f9199680cf514c86685bfe2599cda47c987f6f20e77fd45b', '/app/tests/visible.expected': '33b1b849ebf86dfd8507831eff11483108661e3356cc10f8b443665114527574'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        raise SystemExit("FIXTURE_MISMATCH " + path)

import os
import pwd
import subprocess
import sys

CASES = [(b'{"pattern":"^(a|ab)+b$","queries":[{"mode":"search","text":"abab"},{"mode":"full","text":"aaab"},{"mode":"search","text":"aaba"}]}\n', b'{"matches":[{"groups":[[2,3]],"span":[0,4]},{"groups":[[2,3]],"span":[0,4]},null]}\n'), (b'{"pattern":"(a|ab)*?(b+)","queries":[{"mode":"search","text":"aabbb"},{"mode":"full","text":"aabbb"},{"mode":"search","text":"zzabab"}]}\n', b'{"matches":[{"groups":[[1,2],[2,5]],"span":[0,5]},{"groups":[[1,2],[2,5]],"span":[0,5]},{"groups":[[2,3],[3,4]],"span":[2,4]}]}\n'), (b'{"pattern":"(?:(a)|(b))(?:c|d){1,3}","queries":[{"mode":"search","text":"xadddc"},{"mode":"full","text":"bcd"},{"mode":"search","text":"a"}]}\n', b'{"matches":[{"groups":[[1,2],null],"span":[1,5]},{"groups":[null,[0,1]],"span":[0,3]},null]}\n'), (b'{"pattern":"([a-c][^x-z]\\\\d{1,2}?)(\\\\w*)$","queries":[{"mode":"full","text":"b-45k"},{"mode":"search","text":"zza 3xx"},{"mode":"full","text":"az4"}]}\n', b'{"matches":[{"groups":[[0,3],[3,5]],"span":[0,5]},{"groups":[[2,5],[5,7]],"span":[2,7]},null]}\n'), (b'{"pattern":"(a(b)?)+","queries":[{"mode":"full","text":"aba"},{"mode":"search","text":"zabaac"},{"mode":"search","text":"b"}]}\n', b'{"matches":[{"groups":[[2,3],[1,2]],"span":[0,3]},{"groups":[[4,5],[2,3]],"span":[1,5]},null]}\n'), (b'{"pattern":"(^|$)","queries":[{"mode":"search","text":"abc"},{"mode":"full","text":"abc"},{"mode":"full","text":""}]}\n', b'{"matches":[{"groups":[[0,0]],"span":[0,0]},null,{"groups":[[0,0]],"span":[0,0]}]}\n'), (b'{"pattern":"(a|)(b)?","queries":[{"mode":"search","text":""},{"mode":"full","text":"b"},{"mode":"search","text":"ba"}]}\n', b'{"matches":[{"groups":[[0,0],null],"span":[0,0]},{"groups":[[0,0],[0,1]],"span":[0,1]},{"groups":[[0,0],[0,1]],"span":[0,1]}]}\n'), (b'{"pattern":"^[\\\\d\\\\s_]+\\\\W\\\\D\\\\S$","queries":[{"mode":"full","text":"2_ \\t!a!"},{"mode":"full","text":"12!1x"},{"mode":"search","text":"abc"}]}\n', b'{"matches":[{"groups":[],"span":[0,7]},null,null]}\n'), (b'{"pattern":"\\\\[([A-Z]{2})\\\\]\\\\.\\\\n","queries":[{"mode":"search","text":"x[AB].\\n"},{"mode":"full","text":"[ZZ].\\n"},{"mode":"full","text":"[xy].\\n"}]}\n', b'{"matches":[{"groups":[[2,4]],"span":[1,7]},{"groups":[[1,3]],"span":[0,6]},null]}\n'), (b'{"pattern":"(.{0,3}?)(.{1,})$","queries":[{"mode":"search","text":"abcdef"},{"mode":"search","text":"a\\nbc"},{"mode":"full","text":""}]}\n', b'{"matches":[{"groups":[[0,0],[0,6]],"span":[0,6]},{"groups":[[2,2],[2,4]],"span":[2,4]},null]}\n'), (b'{"pattern":"(a){0}(b){1,2}","queries":[{"mode":"full","text":"bb"},{"mode":"search","text":"abba"},{"mode":"search","text":"a"}]}\n', b'{"matches":[{"groups":[null,[1,2]],"span":[0,2]},{"groups":[null,[2,3]],"span":[1,3]},null]}\n'), (b'{"pattern":"a|ab","queries":[{"mode":"full","text":"ab"},{"mode":"search","text":"ab"}]}\n', b'{"matches":[{"groups":[],"span":[0,2]},{"groups":[],"span":[0,1]}]}\n'), (b'{"pattern":"","queries":[{"mode":"search","text":"abc"},{"mode":"full","text":"abc"},{"mode":"full","text":""}]}\n', b'{"matches":[{"groups":[],"span":[0,0]},null,{"groups":[],"span":[0,0]}]}\n')]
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
