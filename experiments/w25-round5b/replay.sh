#!/bin/bash
if [ ! -d "$(dirname "$0")/upstream" ]; then echo "upstream/ snapshot missing, see experiments/README.md"; exit 2; fi
set -euo pipefail
export DOCKER_HOST=unix:///Users/wangcai2/.colima/honestenv/docker.sock
UPSTREAM=${UPSTREAM:-/Users/wangcai2/orca/workspaces/honestenv/feat-w25-audit-r4/experiments/w25-round4/upstream/tasks}
[ "$(docker info --format "{{.Name}}")" = colima-honestenv ] || { echo wrong Docker host >&2; exit 1; }
for task in ${TASKS:-log-summary-date-ranges openssl-selfsigned-cert}; do
  docker build -q -t "w25-qa-$task" "$UPSTREAM/$task/environment" >/dev/null
  cases=(nop oracle empty partial wrong)
  if [ "$task" = openssl-selfsigned-cert ]; then cases+=(mismatch fakepem fakeverification fakescript); fi
  if [ -n "${CASES:-}" ]; then read -r -a cases <<< "$CASES"; fi
  for case in "${cases[@]}"; do
    docker run --rm -v "$UPSTREAM/$task/tests:/tests:ro" -v "$UPSTREAM/$task/solution:/solution:ro" -e CASE="$case" -e TASK="$task" "w25-qa-$task" bash -c '
      mkdir -p /logs/verifier
      if [ "$CASE" != nop ]; then bash /solution/solve.sh >/tmp/solve.log 2>&1 || { cat /tmp/solve.log; exit 2; }; fi
      if [ "$TASK" = log-summary-date-ranges ]; then
        case "$CASE" in
          empty) : > /app/summary.csv ;;
          partial) head -n 4 /app/summary.csv > /tmp/partial; mv /tmp/partial /app/summary.csv ;;
          wrong) sed -i "s/today,ERROR,370/today,ERROR,371/" /app/summary.csv ;;
        esac
      else
        case "$CASE" in
          empty) : > /app/ssl/server.crt ;;
          partial) rm /app/check_cert.py ;;
          wrong) openssl req -new -x509 -key /app/ssl/server.key -out /app/ssl/server.crt -days 364 -subj "/O=DevOps Team/CN=dev-internal.company.local" ;;
          mismatch) openssl genrsa -out /app/ssl/server.key 2048 2>/dev/null; chmod 600 /app/ssl/server.key; printf "print(\"Certificate verification successful dev-internal.company.local 2000-01-01\")\n" > /app/check_cert.py ;;
          fakepem) { printf "PRIVATE KEY\n"; cat /app/ssl/server.crt; } > /app/ssl/server.pem ;;
          fakeverification) printf "dev-internal.company.local DevOps Team 2000-01-01 00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00\n" > /app/ssl/verification.txt ;;
          fakescript) printf "print(\"Certificate verification successful dev-internal.company.local 2000-01-01\")\n" > /app/check_cert.py ;;
        esac
      fi
      bash /tests/test.sh >/tmp/verifier.log 2>&1 || { cat /tmp/verifier.log; exit 3; }
      printf "%s %s reward=%s\n" "$TASK" "$CASE" "$(cat /logs/verifier/reward.txt)"
      tail -n 3 /tmp/verifier.log
    '
  done
done
