#!/usr/bin/env bash
# Dump the database to /opt/calorize/backups/calorize-YYYYmmdd.sql.gz and keep the last 14.
set -euo pipefail
cd /opt/calorize
mkdir -p backups
out="backups/calorize-$(date +%Y%m%d).sql.gz"
docker compose -f docker-compose.prod.yml exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB"' | gzip > "$out.tmp"
mv "$out.tmp" "$out"
ls -1t backups/calorize-*.sql.gz | tail -n +15 | xargs -r rm --
echo "$(date -Is) wrote $out"
