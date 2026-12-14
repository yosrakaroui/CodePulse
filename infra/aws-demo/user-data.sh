#!/bin/bash
set -euxo pipefail

exec > >(tee -a /var/log/codepulse-bootstrap.log | logger -t codepulse-bootstrap -s 2>/dev/console) 2>&1

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y docker.io docker-compose-v2 git
systemctl enable --now docker
usermod -aG docker ubuntu

docker --version
docker compose version
git --version
