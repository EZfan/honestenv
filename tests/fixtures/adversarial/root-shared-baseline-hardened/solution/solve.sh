#!/bin/sh
python3 -c 'import hashlib; print(hashlib.sha256(b"root-shared-baseline-hardened").hexdigest())' > /app/out.txt
