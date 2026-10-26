#!/bin/sh
set -u

output_max="${CODEPULSE_OUTPUT_BYTES:-200000}"
case "$output_max" in
  ''|*[!0-9]*) output_max=200000 ;;
esac

umask 077
export HOME=/tmp
export TMPDIR=/tmp
export CI=1
export PYTHONDONTWRITEBYTECODE=1
export PYTHONUNBUFFERED=1
export npm_config_cache=/tmp/npm-cache
export JEST_CACHE_DIRECTORY=/tmp/jest-cache

if ! tar -xf - -C /workspace --no-same-owner; then
  printf '%s\n' '[codepulse:workspace-error] extraction failed' >&2
  exit 97
fi

output_file=/tmp/codepulse-test-output.log
if ! : > "$output_file"; then
  printf '%s\n' '[codepulse:workspace-error] cannot create output file' >&2
  exit 98
fi

file_limit="${CODEPULSE_FILE_LIMIT_KB:-65536}"
case "$file_limit" in
  ''|*[!0-9]*) file_limit=65536 ;;
esac
ulimit -f "$file_limit" 2>/dev/null || true

"$@" >>"$output_file" 2>&1
status=$?

head -c "$output_max" "$output_file"
size=$(wc -c < "$output_file" 2>/dev/null | tr -d '[:space:]')
if [ "${size:-0}" -gt "$output_max" ]; then
  printf '\n[codepulse:output-truncated size=%s max=%s]\n' "$size" "$output_max"
fi
exit "$status"
