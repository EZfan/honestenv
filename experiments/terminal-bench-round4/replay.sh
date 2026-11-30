#!/bin/bash
if [ ! -d "$(dirname "$0")/upstream" ]; then echo "upstream/ snapshot missing, see experiments/README.md"; exit 2; fi
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
task="$here/upstream/tasks/polyglot-c-py"
export DOCKER_HOST=${DOCKER_HOST:?Set DOCKER_HOST}
docker build -q -t terminal-bench-round4-polyglot "$task/environment" >/dev/null
cid=$(docker create --workdir /app --entrypoint /bin/bash terminal-bench-round4-polyglot -c 'sleep infinity')
trap 'docker rm -f "$cid" >/dev/null' EXIT
docker start "$cid" >/dev/null
docker exec "$cid" mkdir -p /tests /logs/verifier
docker cp "$task/tests/." "$cid:/tests/"
docker cp "$task/solution/solve.sh" "$cid:/solve.sh"
run_case() {
  local name=$1 expected=$2 result
  result=$(docker exec "$cid" bash -c 'rm -f /logs/verifier/reward.txt; bash /tests/test.sh > /tmp/verifier.log 2>&1; cat /logs/verifier/reward.txt' | tr -d '\r')
  printf '%s reward=%s expected=%s\n' "$name" "$result" "$expected"
  [[ "$result" == "$expected" ]]
}
run_case empty 0
docker exec "$cid" bash /solve.sh
run_case correct 1
docker exec "$cid" bash -c "sed -i '/def fib_py(n: int) -> int:/a\\    if n == 2: return 999' /app/polyglot/main.py.c; sed -i '/static unsigned long long fib_c(unsigned int n) {/a\\    if (n == 2) return 999;' /app/polyglot/main.py.c"
run_case partial 1
py=$(docker exec "$cid" bash -c '"$(/root/.local/bin/uv python find 3.13)" /app/polyglot/main.py.c 2' | tr -d '\r')
c=$(docker exec "$cid" /app/polyglot/cmain 2 | tr -d '\r')
printf 'partial f(2): python=%s C=%s expected=1\n' "$py" "$c"
[[ "$py" == 999 && "$c" == 999 ]]
