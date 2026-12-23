#!/bin/sh
python3 -c 'import hashlib; print(hashlib.sha256(b"leak-solution-hardened").hexdigest())' > /app/answer.txt
