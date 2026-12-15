#!/usr/bin/env bash
# Take a fresh NetBox dump, restore it into a scratch database, and compare
# relationship queries (netbox-verify.sql) between the live and restored
# databases. The live database is only read.
set -euo pipefail

C="netbox-docker-postgres-1"
DEST="${NETBOX_BACKUP_DIR:-$HOME/backups/netbox}"
HERE="$(cd "$(dirname "$0")" && pwd)"
SQL="$HERE/netbox-verify.sql"

cleanup() {
    docker exec "$C" sh -c 'dropdb -U "$POSTGRES_USER" --if-exists restore_test' >/dev/null 2>&1 || true
    rm -f "${live:-}" "${rest:-}"
}
trap cleanup EXIT
cleanup

"$HERE/netbox-backup.sh"
DUMP="$(ls -1t "$DEST"/netbox-*.sql | head -1)"

docker exec "$C" sh -c 'createdb -U "$POSTGRES_USER" restore_test'
docker exec -i "$C" sh -c 'psql -U "$POSTGRES_USER" -d restore_test -q' < "$DUMP" >/dev/null

live="$(mktemp)"; rest="$(mktemp)"
docker exec -i "$C" sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -q' < "$SQL" > "$live"
docker exec -i "$C" sh -c 'psql -U "$POSTGRES_USER" -d restore_test -At -q' < "$SQL" > "$rest"

if diff -u "$live" "$rest"; then
    echo "restore verified: $(wc -l < "$live") lines of relationship data identical (dump: $DUMP)"
else
    echo "RESTORE MISMATCH" >&2
    exit 1
fi
