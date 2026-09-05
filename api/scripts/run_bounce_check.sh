#!/bin/bash
# Wrapper script for bounce check (Dalga D)
# Runs check_bounces.py inside the Docker container

set -e

CONTAINER_NAME="kidaily-api"

echo "Running bounce check in container: $CONTAINER_NAME"
docker exec "$CONTAINER_NAME" python /app/scripts/check_bounces.py

exit $?
