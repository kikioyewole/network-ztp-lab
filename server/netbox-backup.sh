#!/usr/bin/env bash
# Dump the NetBox database to a private folder and keep the newest 14 dumps.
# Credentials stay inside the container; nothing secret is in this script.
set -euo pipefail

DEST="${NETBOX_BACKUP_DIR:-$HOME/backups/netbox}"
CONTAINER="netbox-docker-postgres-1"
KEEP=14

mkdir -p "$DEST"
chmod 700 "$DEST"
OUT="$DEST/netbox-$(date +%F-%H%M).sql"

if ! docker exec "$CONTAINER" sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' > "$OUT.tmp"; then
    rm -f "$OUT.tmp"
    echo "backup FAILED: pg_dump did not complete" >&2
    exit 1
fi
chmod 600 "$OUT.tmp"
mv "$OUT.tmp" "$OUT"

ls -1t "$DEST"/netbox-*.sql | tail -n +$((KEEP + 1)) | xargs -r rm --
echo "backup written: $OUT"
