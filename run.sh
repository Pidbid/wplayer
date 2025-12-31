#!/usr/bin/env bash
set -euo pipefail

: "${WPLAYER_PUBLIC_HOST:=""}"

if [[ -z "${WPLAYER_PUBLIC_HOST}" ]]; then
  echo "WPLAYER_PUBLIC_HOST not set; using auto-detected host"
fi

exec uv run uvicorn src.api:app --host 0.0.0.0 --port 8000
