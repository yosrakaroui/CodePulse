#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

docker build \
  --file "$repo_root/sandbox/python/Dockerfile" \
  --tag codepulseai/test-python:local \
  "$repo_root/sandbox"

docker build \
  --file "$repo_root/sandbox/node/Dockerfile" \
  --tag codepulseai/test-node:local \
  "$repo_root/sandbox"

if [[ "${1:-}" == "--with-sonar" ]]; then
  docker build \
    --file "$repo_root/sandbox/sonar/Dockerfile" \
    --tag codepulseai/sonar-scanner:local \
    "$repo_root/sandbox"
fi
