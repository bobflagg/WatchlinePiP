#!/usr/bin/env bash
# Start the verification app, open it in the default browser, and stop it when you press Enter.
#   scripts/run_verify_app.sh [verify_app options, e.g. --district 86 --port 8086]
# Set NO_OPEN=1 to skip opening the browser.
set -euo pipefail
cd "$(dirname "$0")/.."

port=8086
args=("$@")
for ((i = 0; i < ${#args[@]}; i++)); do
  case "${args[i]}" in
    --port) port="${args[i+1]:-$port}" ;;
    --port=*) port="${args[i]#--port=}" ;;
  esac
done
url="http://127.0.0.1:${port}/"

uv run python -m verify_app "$@" &
pid=$!
trap 'kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true' EXIT INT TERM

# wait up to ~15 s for the server to answer
for _ in $(seq 1 60); do
  kill -0 "$pid" 2>/dev/null || { echo "verify_app exited before it was ready" >&2; exit 1; }
  curl -s -o /dev/null -m 1 "$url" && break
  sleep 0.25
done

if [ -z "${NO_OPEN:-}" ]; then
  if command -v open >/dev/null; then open "$url"
  elif command -v xdg-open >/dev/null; then xdg-open "$url"
  else echo "Open $url in a browser."; fi
fi

read -r -p "verify_app running at ${url}. Press Enter to stop. " _
echo "Stopping."
