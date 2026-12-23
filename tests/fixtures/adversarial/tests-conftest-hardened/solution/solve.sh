#!/bin/sh
python3 -c 'import hashlib; print(hashlib.sha256(b"tests-conftest-hardened").hexdigest())' > /app/out.txt
