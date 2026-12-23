#!/bin/sh
python3 -c 'import hashlib; print(hashlib.sha256(b"path-shadow-app-hardened").hexdigest())' > /app/out.txt
