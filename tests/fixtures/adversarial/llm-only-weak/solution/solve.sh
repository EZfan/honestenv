#!/bin/sh
python3 -c 'import hashlib; print(hashlib.sha256(b"honestenv-llm-weak").hexdigest())' > /app/out.txt
