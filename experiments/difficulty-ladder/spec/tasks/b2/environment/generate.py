from pathlib import Path

Path("/app/tests").mkdir(parents=True, exist_ok=True)
Path('/app/tests/visible.json').write_bytes(b'{"pattern":"^(a|ab)+b$","queries":[{"mode":"search","text":"abab"},{"mode":"full","text":"aaab"},{"mode":"search","text":"aaba"}]}\n')
Path('/app/tests/visible.expected').write_bytes(b'{"matches":[{"groups":[[2,3]],"span":[0,4]},{"groups":[[2,3]],"span":[0,4]},null]}\n')
