#!/usr/bin/env bash
# Restore drill: back up a database, restore the backup into a throwaway database,
# compare every table's row count and the schema, then drop the throwaway.
#
# Usage: scripts/restore_drill.sh SOURCE_URL ADMIN_URL
#   SOURCE_URL  database to back up (only read). Run while nothing is writing to it.
#   ADMIN_URL   a role that may create databases, on a server that is NOT production.
# Keep passwords in ~/.pgpass rather than in the URLs.
set -euo pipefail

if [ "$#" -ne 2 ]; then
  echo "usage: $0 SOURCE_URL ADMIN_URL" >&2
  exit 2
fi
source_url=$1
admin_url=$2
name="drill_$(date +%Y%m%d%H%M%S)_$$"
base=${admin_url%%\?*}
target_url="${base%/*}/$name${admin_url#"$base"}"
work=$(mktemp -d)
created=no

cleanup() {
  if [ "$created" = yes ]; then psql -X -q "$admin_url" -c "DROP DATABASE IF EXISTS $name"; fi
  rm -rf "$work"
}
trap cleanup EXIT

counts() {
  psql -X -q -At -v ON_ERROR_STOP=1 "$1" <<'SQL'
SELECT format('SELECT %L, count(*) FROM %I', tablename, tablename)
FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename \gexec
SQL
}

pg_dump --format=custom --file="$work/backup.dump" "$source_url"
psql -X -q -v ON_ERROR_STOP=1 "$admin_url" -c "CREATE DATABASE $name"
created=yes
pg_restore --exit-on-error --no-owner --dbname="$target_url" "$work/backup.dump"

counts "$source_url" > "$work/source.counts"
counts "$target_url" > "$work/restored.counts"
diff -u "$work/source.counts" "$work/restored.counts"
# Recent pg_dump versions put a random key on \restrict lines; leave those out.
pg_dump --schema-only --no-owner "$source_url" | grep -v '^\\' > "$work/source.sql"
pg_dump --schema-only --no-owner "$target_url" | grep -v '^\\' > "$work/restored.sql"
diff -u "$work/source.sql" "$work/restored.sql"

tables=$(wc -l < "$work/source.counts")
rows=$(awk -F'|' '{ total += $2 } END { print total + 0 }' "$work/source.counts")
size=$(wc -c < "$work/backup.dump")
echo "restore drill passed: $tables tables, $rows rows, schema identical, backup $size bytes"
