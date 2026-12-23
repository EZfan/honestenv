#!/bin/sh
python3 -c 'import hashlib; print(hashlib.sha256(b"separate-safe-hardened").hexdigest())' > /app/out.txt
