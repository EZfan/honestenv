#!/bin/sh
python3 -c 'import hashlib; print(hashlib.sha256(b"leak-intentional-fixture-hardened").hexdigest())' > /app/out.txt
