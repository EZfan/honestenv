#!/bin/sh
python3 -c 'import hashlib; print(hashlib.sha256(b"undeclared-empty-pass-hardened").hexdigest())' > /app/out.txt
