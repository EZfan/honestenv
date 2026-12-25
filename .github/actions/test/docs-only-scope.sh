#!/usr/bin/env bash
# Fail-closed docs-only detection for pull_request workflows.
set -euo pipefail
docs_only=false
if [ "${EVENT_NAME:-}" = "pull_request" ] && [ -n "${BASE_SHA:-}" ]; then
  changed=()
  if ! mapfile -t changed < <(git diff --name-only "${BASE_SHA}"...HEAD 2>/dev/null); then
    changed=()
  fi
  if [ "${#changed[@]}" -eq 0 ]; then
    docs_only=false
  else
    docs_only=true
    for file in "${changed[@]}"; do
      [ -n "$file" ] || continue
      case "$file" in
        README.md|CHANGELOG.md|docs/*|*.svg|*.png) ;;
        *) docs_only=false; break ;;
      esac
    done
  fi
fi
echo "docs_only=${docs_only}"