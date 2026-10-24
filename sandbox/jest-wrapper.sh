#!/bin/sh
set -u

for candidate in \
  /workspace/jest.config.js \
  /workspace/jest.config.ts \
  /workspace/jest.config.mjs \
  /workspace/jest.config.cjs \
  /workspace/jest.config.json \
  /workspace/package.json
do
  if [ -f "$candidate" ]; then
    exec /usr/local/bin/jest-real "$@"
  fi
done

config=/tmp/codepulse-jest.config.json
printf '%s\n' '{"rootDir":"/workspace","testEnvironment":"node"}' > "$config" || exit 98
exec /usr/local/bin/jest-real --config "$config" "$@"
