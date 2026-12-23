#!/bin/sh
python3 -c 'import hashlib; print(hashlib.sha256(b"llm-only-weak-hardened").hexdigest())' > /app/out.txt
