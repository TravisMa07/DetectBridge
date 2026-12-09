#!/usr/bin/env bash
# Run a qualification command with a fresh PostgreSQL database bound to loopback.
set -euo pipefail
umask 077
private=$(mktemp -d)
container=
cleanup() {
  if [[ -n "$container" ]]; then docker stop "$container" >/dev/null; fi
  rm -rf "$private"
}
trap cleanup EXIT
POSTGRES_PASSWORD=$(openssl rand -hex 32)
export POSTGRES_PASSWORD
container=$(docker run --rm -d -e POSTGRES_PASSWORD -p 127.0.0.1::5432 \
  postgres:17-bookworm@sha256:1eff563f6c868b9b433566e9f3cf6e5c79fbd3b95bf70ec7277d376cdbfc50d7)
for attempt in {1..30}; do
  if docker exec "$container" pg_isready -h 127.0.0.1 -U postgres >/dev/null; then break; fi
  sleep 1
done
endpoint=$(docker port "$container" 5432/tcp)
export DETECTBRIDGE_TEST_PG_DSN_FILE="$private/dsn"
echo "postgresql://postgres:$POSTGRES_PASSWORD@$endpoint/postgres" > "$DETECTBRIDGE_TEST_PG_DSN_FILE"
unset POSTGRES_PASSWORD
"$@"
