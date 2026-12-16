#!/usr/bin/env bash
# Run on an isolated, empty display (for example: xvfb-run -a ./scripts/capture_control_lab.sh).
set -euo pipefail
output="${1:-control-lab.png}"
aicb dashboard &
app=$!
trap 'kill "$app" 2>/dev/null || true; wait "$app" 2>/dev/null || true' EXIT
id=""
for attempt in {1..40}; do
  id="$(xdotool search --onlyvisible --name "^AI Control Bridge.*Control Lab$" 2>/dev/null | head -n1 || true)"
  if [[ -n "$id" ]]; then break; fi
  sleep 0.1
done
[[ -n "$id" ]]
import -window "$id" "$output"
test -s "$output"
