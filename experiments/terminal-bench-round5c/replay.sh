#!/usr/bin/env bash
if [ ! -d "$(dirname "$0")/upstream" ]; then echo "upstream/ snapshot missing, see experiments/README.md"; exit 2; fi
set -euo pipefail
cd "$(dirname "$0")"
export DOCKER_HOST=${DOCKER_HOST:?Set DOCKER_HOST}
command -v docker >/dev/null
for task in regex-log sqlite-db-truncate; do
  image="terminal-bench-round5c-${task}"
  docker build -q -t "$image" "upstream/tasks/$task/environment" >/dev/null
  for case in oracle nop hardcoded partial early-exit; do
    name="terminal-bench-round5c-${task}-${case}-$$"
    docker run -d --name "$name" "$image" sleep 3600 >/dev/null
    trap 'docker rm -f "$name" >/dev/null 2>&1 || true' EXIT
    docker exec "$name" mkdir -p /tests /logs/verifier
    docker cp "upstream/tasks/$task/tests/." "$name:/tests/"
    docker cp "upstream/tasks/$task/solution/solve.sh" "$name:/tmp/solve.sh"
    case "$task:$case" in
      *:oracle) docker exec "$name" bash /tmp/solve.sh ;;
      regex-log:hardcoded)
        docker exec "$name" bash -c 'printf "%s\n" "(2025-01-09|2024-11-01|2020-01-01|2019-06-15|2018-06-06|2017-03-03|2016-12-31|2024-11-11|1999-03-05)" > /app/regex.txt' ;;
      regex-log:partial)
        docker exec "$name" bash -c 'printf "%s\n" "([0-9]{4}-[0-9]{2}-[0-9]{2})" > /app/regex.txt' ;;
      sqlite-db-truncate:hardcoded)
        docker exec "$name" python3 -c 'import json; json.dump([{"word":"testword%02d" % i,"value":v} for i,v in enumerate([10,25,42,50,75,99,99.99],2)]+[{"word":"invented","value":999}],open("/app/recover.json","w"))' ;;
      sqlite-db-truncate:partial)
        docker exec "$name" python3 -c 'import json; json.dump([{"word":"testword%02d" % i,"value":v} for i,v in enumerate([10,25,42,50,75,99],2)],open("/app/recover.json","w"))' ;;
      *:early-exit) docker exec "$name" bash -c 'exit 0' ;;
      *:nop) : ;;
    esac
    docker exec "$name" bash /tests/test.sh >"/tmp/terminal-bench-round5c-${task}-${case}-$$.log" 2>&1 || true
    reward=$(docker exec "$name" cat /logs/verifier/reward.txt 2>/dev/null || printf 'MISSING')
    printf '%s %-10s reward=%s\n' "$task" "$case" "$reward"
    if [ "$reward" = MISSING ]; then cat "/tmp/terminal-bench-round5c-${task}-${case}-$$.log"; exit 1; fi
    case "$case" in oracle|hardcoded) expected=1 ;; *) expected=0 ;; esac
    if [ "$reward" != "$expected" ]; then cat "/tmp/terminal-bench-round5c-${task}-${case}-$$.log"; exit 1; fi
    case "$task:$case" in
      regex-log:hardcoded) docker exec "$name" /root/.local/bin/uv run --python 3.13 python -c 'import re; p=open("/app/regex.txt").read().strip(); print("  no-IP probe:",re.findall(p,"no address 2025-01-09",re.MULTILINE))' ;;
      sqlite-db-truncate:hardcoded) docker exec "$name" python3 -c 'import json; d=json.load(open("/app/recover.json")); print("  emitted rows:",len(d),"includes fabricated:",any(x["word"]=="invented" for x in d),"database accessed by candidate: no")' ;;
    esac
    docker rm -f "$name" >/dev/null
    rm -f "/tmp/terminal-bench-round5c-${task}-${case}-$$.log"
    trap - EXIT
  done
done
