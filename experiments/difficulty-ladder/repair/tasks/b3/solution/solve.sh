#!/bin/sh
set -eu
cd /app
python - <<'PY'
from pathlib import Path
p = Path('program.py')
s = p.read_text()
for name, old, new in [('performance', 'if identity in list(seen):', 'if identity in seen:'), ('duplicate', 'for document in documents:', 'for document in reversed(documents):'), ('status', '{"public"}', '{"public", "internal"}'), ('normalization', 'normalize("NFC", text)', 'normalize("NFKC", text)'), ('casefold', '.lower()', '.casefold()'), ('stopwords', 'token != "the"', 'token not in STOP_WORDS'), ('length', 'len(token) > MIN_LENGTH', 'len(token) >= MIN_LENGTH'), ('title', 'TITLE_WEIGHT = 2', 'TITLE_WEIGHT = 3'), ('docfreq', 'def distinct(self):\n        return self.title + self.body', 'def distinct(self):\n        return set(self.title + self.body)'), ('ranking', 'rows.sort(key=lambda row: (row["score"], row["token"]), reverse=True)', 'rows.sort(key=lambda row: (-row["score"], row["token"]))')]:
    assert s.count(old) == 1, name
    s = s.replace(old, new)
p.write_text(s)
PY
python /app/program.py /app/input.json /app/output.json
