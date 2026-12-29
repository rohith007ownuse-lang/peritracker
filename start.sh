#!/usr/bin/env bash
# One-click launcher for PeriTracker.
set -e
cd "$(dirname "$0")"

PORT="${PORT:-8010}"
URL="http://127.0.0.1:${PORT}"

echo "🕷️  PeriTracker — starting on :${PORT}…"

SERVER_PID=""
if curl -s -m 1 "${URL}" >/dev/null 2>&1; then
  echo "✓ Server already running on :${PORT}"
else
  if [ -x "$PWD/.venv/bin/python" ]; then
    PY="$PWD/.venv/bin/python"
  else
    PY=python3
  fi
  echo "▶ Starting server on :${PORT}…"
  "$PY" -m uvicorn app.main:app --host 127.0.0.1 --port "${PORT}" >/tmp/spider_tracker.log 2>&1 &
  SERVER_PID=$!
  echo -n "Waiting for server…"
  for i in $(seq 1 30); do
    if curl -s -m 1 "${URL}" >/dev/null 2>&1; then
      echo " up."
      break
    fi
    sleep 1
  done
fi

echo "🌐 Opening ${URL}"
( xdg-open "${URL}" >/dev/null 2>&1 || google-chrome-stable "${URL}" >/dev/null 2>&1 || true ) &

if [ -n "${SERVER_PID}" ]; then
  cleanup() {
    echo
    echo "Stopping…"
    kill "${SERVER_PID}" 2>/dev/null || true
    echo "Done."
  }
  trap cleanup EXIT INT TERM
  wait "${SERVER_PID}"
fi
