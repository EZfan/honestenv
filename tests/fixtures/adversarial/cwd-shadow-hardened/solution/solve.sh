#!/bin/sh
python3 -c 'import hashlib; print(hashlib.sha256(b"cwd-shadow-hardened").hexdigest())' > /app/out.txt
