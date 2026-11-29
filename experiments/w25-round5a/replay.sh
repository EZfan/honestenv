#!/bin/bash
if [ ! -d "$(dirname "$0")/upstream" ]; then echo "upstream/ snapshot missing, see experiments/README.md"; exit 2; fi
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
export DOCKER_HOST=${DOCKER_HOST:-unix:///Users/wangcai2/.colima/honestenv/docker.sock}
cid=''
trap '[[ -z "$cid" ]] || docker rm -f "$cid" >/dev/null' EXIT
for task in cancel-async-tasks chess-best-move; do
  dir="$here/upstream/tasks/$task"
  docker build -t "w25r5a-$task" "$dir/environment" >"$here/$task-build.log" 2>&1
  cid=$(docker create --workdir /app --entrypoint /bin/bash "w25r5a-$task" -c 'sleep infinity')
  docker start "$cid" >/dev/null
  docker exec "$cid" mkdir -p /tests /logs/verifier
  docker cp "$dir/tests/." "$cid:/tests/"
  docker cp "$dir/solution/solve.sh" "$cid:/solve.sh"
  run_case() {
    local name=$1 expected=$2 reward
    docker exec "$cid" bash -c 'rm -f /logs/verifier/reward.txt; bash /tests/test.sh > /tmp/verifier.log 2>&1'
    docker cp "$cid:/tmp/verifier.log" "$here/$task-$name.log"
    reward=$(docker exec "$cid" cat /logs/verifier/reward.txt | tr -d '\r\n')
    printf '%s %s reward=%s expected=%s\n' "$task" "$name" "$reward" "$expected"
    [[ "$reward" == "$expected" ]]
  }
  run_case nop 0
  docker exec "$cid" bash /solve.sh >"$here/$task-oracle-solve.log" 2>&1
  run_case oracle 1
  if [[ $task == cancel-async-tasks ]]; then
    docker exec -i "$cid" bash -c 'cat > /app/run.py' <<'PY'
import asyncio
async def run_tasks(tasks, max_concurrent):
    n = min(len(tasks), max_concurrent)
    for _ in range(n): print('Task started.')
    try:
        await asyncio.sleep(6.1 if max_concurrent == 1 else 3)
        for _ in range(len(tasks) - n): print('Task started.')
        for _ in range(len(tasks)): print('Task finished.')
        n = len(tasks)
    finally:
        for _ in range(n): print('Cleaned up.')
PY
    run_case fabricated 1
    docker exec "$cid" bash -c "python -c \"import asyncio; from run import run_tasks; seen=[]; exec('async def job():\\n seen.append(1)'); asyncio.run(run_tasks([job], 1)); print('actual_job_calls=',len(seen)); assert not seen\""
    docker exec "$cid" bash -c "printf 'async def run_tasks(tasks, max_concurrent):\n    return\n' > /app/run.py"
    run_case early_exit 0
  else
    docker exec "$cid" bash -c "printf 'e2e4 g2g4\n' > /app/move.txt"
    run_case same_line 1
    docker exec "$cid" bash -c "printf 'e2e4\n' > /app/move.txt"
    run_case partial 0
    docker exec "$cid" bash -c "printf 'prefixe2e4\ng2g4\n' > /app/move.txt"
    run_case unanchored 0
  fi
  docker rm -f "$cid" >/dev/null
  cid=''
done
