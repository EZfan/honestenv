from pathlib import Path

Path("/app/tests").mkdir(parents=True, exist_ok=True)
Path('/app/tests/visible.json').write_bytes(b'{"source":"let x = 3; repeat 2 {set x=x*2; print x;} if x >= 12 {print clamp(x, -1, 10);} else {print 0;}"}\n')
Path('/app/tests/visible.expected').write_bytes(b'{"error":null,"output":[6,12,10],"variables":{"x":12}}\n')
