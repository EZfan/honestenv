#!/bin/sh
python3 -c 'import hashlib; print(hashlib.sha256(b"constant-match-hardened").hexdigest())' > /app/answer.txt
