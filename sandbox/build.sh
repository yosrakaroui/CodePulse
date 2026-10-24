#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

docker build -f python/Dockerfile -t codepulseai/test-python:local .
docker build -f node/Dockerfile -t codepulseai/test-node:local .

echo "Images sandbox construites : codepulseai/test-python:local, codepulseai/test-node:local"
