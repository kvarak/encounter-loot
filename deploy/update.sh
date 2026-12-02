#!/bin/sh
# Pull the latest encounter-loot image; recreate the container only if it changed.
set -e
cd "$(dirname "$0")"
docker compose pull -q
docker compose up -d               # recreates only when the image changed
docker image prune -f >/dev/null   # remove the old, now-untagged image layers
