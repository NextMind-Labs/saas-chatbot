#!/usr/bin/env bash
# Database + uploaded files + settings. Keeps 14 days. Copy the folder to another machine.
# Restore steps: docs/DEPLOYMENT.md
set -euo pipefail
umask 077
dest=/var/backups/saas-chatbot
data=/var/lib/saas-chatbot/storage
stamp=$(date +%Y%m%d-%H%M%S)
mkdir -p "$dest"
work=$(mktemp -d "$dest/.tmp.XXXXXX")
trap 'rm -rf "$work"' EXIT

runuser -u postgres -- pg_dump --format=custom saas_chatbot > "$work/database.dump"
if [ -f "$data/vectors.sqlite3" ]; then
    # .backup is consistent while the app is writing; a plain copy is not
    sqlite3 "$data/vectors.sqlite3" ".timeout 60000" ".backup '$work/vectors.sqlite3'"
fi
cp /etc/saas-chatbot/app.env "$work/app.env"
if [ -d "$data/tenants" ]; then cp -a "$data/tenants" "$work/tenants"; fi

tar -czf "$dest/$stamp.tar.gz.part" -C "$work" .
mv "$dest/$stamp.tar.gz.part" "$dest/$stamp.tar.gz"
find "$dest" -maxdepth 1 -name '*.tar.gz' -mtime +14 -delete
echo "Backup written: $dest/$stamp.tar.gz"
