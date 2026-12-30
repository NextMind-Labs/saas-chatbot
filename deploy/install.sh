#!/usr/bin/env bash
# Installs everything on a clean Ubuntu 22.04 / 24.04+ server (CPU only, no Docker).
#   sudo bash deploy/install.sh chat.example.com [model]
# Safe to run again: it updates the code and keeps the settings, database and files.
set -euo pipefail

domain=${1:-}
model=${2:-}
if [ "$(id -u)" -ne 0 ] || ! [[ $domain =~ ^[A-Za-z0-9.-]+\.[A-Za-z]{2,}$ ]]; then
    echo "Usage: sudo bash deploy/install.sh chat.example.com [model]" >&2
    exit 1
fi
src=$(cd "$(dirname "$0")/.." && pwd)
home=/opt/saas-chatbot
data=/var/lib/saas-chatbot
env_file=/etc/saas-chatbot/app.env
say() { printf '\n==> %s\n' "$*"; }

if [ -z "$model" ]; then
    ram_gb=$(awk '/MemTotal/ {printf "%d", $2 / 1048576 + 0.5}' /proc/meminfo)
    if [ "$ram_gb" -ge 14 ]; then model=qwen3.5:4b; else model=qwen3.5:2b; fi
    if [ "$ram_gb" -lt 7 ]; then
        echo "This server has ${ram_gb} GB of RAM; at least 8 GB is needed." >&2
        exit 1
    fi
fi

say "System packages"
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -yq python3 python3-venv postgresql nginx sqlite3 curl rsync zstd certbot python3-certbot-nginx

say "Application files"
id saaschat >/dev/null 2>&1 || useradd --system --home-dir "$home" --shell /usr/sbin/nologin saaschat
mkdir -p "$home/app" "$data/storage" /etc/saas-chatbot
rsync -a --delete --exclude .git --exclude .env --exclude venv --exclude storage \
    --exclude __pycache__ --exclude start.bat --exclude start.py --exclude connector.json --exclude node_modules --exclude .next --exclude frontend/out "$src/" "$home/app/"
chown -R root:root "$home/app"
chmod -R u=rwX,go=rX "$home/app"
chown -R saaschat:saaschat "$data"
chmod 700 "$data"
[ -d "$home/venv" ] || python3 -m venv "$home/venv"
"$home/venv/bin/pip" install -q --upgrade pip
"$home/venv/bin/pip" install -q -r "$home/app/requirements.txt"

if [ ! -f "$env_file" ]; then
    say "Database and settings"
    db_password=$(python3 -c 'import secrets; print(secrets.token_hex(24))')
    jwt_key=$(python3 -c 'import secrets; print(secrets.token_hex(48))')
    runuser -u postgres -- psql -q -v ON_ERROR_STOP=1 <<SQL
DO \$\$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'saas_chatbot') THEN
    CREATE ROLE saas_chatbot LOGIN;
  END IF;
END \$\$;
ALTER ROLE saas_chatbot PASSWORD '$db_password';
SQL
    found=$(runuser -u postgres -- psql -Atc "SELECT 1 FROM pg_database WHERE datname='saas_chatbot'")
    if [ -z "$found" ]; then
        # UTF-8 explicitly: a server with a "C" locale would otherwise refuse Arabic text
        runuser -u postgres -- createdb -O saas_chatbot -E UTF8 -T template0 --locale=C.UTF-8 saas_chatbot
    fi
    install -m 640 -o root -g saaschat /dev/null "$env_file"
    cat > "$env_file" <<ENV
APP_NAME=Saedni
APP_ENV=production
DEBUG=false
PUBLIC_BASE_URL=https://$domain
DATABASE_URL=postgresql+psycopg2://saas_chatbot:$db_password@127.0.0.1:5432/saas_chatbot
STORAGE_PATH=$data/storage
JWT_SECRET_KEY=$jwt_key
# Companies are created with scripts/manage.py. Set to true to let anyone sign up.
ALLOW_PUBLIC_REGISTRATION=false
WORKER_IN_API=false
OLLAMA_BASE_URL=http://127.0.0.1:11434
LLM_MODEL=$model
EMBEDDING_MODEL=bge-m3
ENV
fi
model=$(sed -n 's/^LLM_MODEL=//p' "$env_file")

say "Ollama and the models (several GB on the first run)"
command -v ollama >/dev/null 2>&1 || curl -fsSL https://ollama.com/install.sh | sh
mkdir -p /etc/systemd/system/ollama.service.d
cp "$home/app/deploy/systemd/ollama-override.conf" /etc/systemd/system/ollama.service.d/override.conf
systemctl daemon-reload
systemctl enable ollama
systemctl restart ollama
for _ in $(seq 30); do curl -fs http://127.0.0.1:11434/api/tags >/dev/null && break; sleep 1; done
ollama pull "$model"
ollama pull bge-m3

say "Migrations"
cat > /usr/local/bin/saas-chatbot <<'RUN'
#!/usr/bin/env bash
# Runs a project command with the production settings, e.g.:
#   sudo saas-chatbot scripts/manage.py tenants
set -euo pipefail
cd /opt/saas-chatbot/app
exec systemd-run --quiet --pipe --wait --collect --uid=saaschat --gid=saaschat \
    --working-directory=/opt/saas-chatbot/app \
    --property=EnvironmentFile=/etc/saas-chatbot/app.env \
    /opt/saas-chatbot/venv/bin/python "$@"
RUN
chmod 755 /usr/local/bin/saas-chatbot
saas-chatbot -m alembic upgrade head

say "Services"
chmod 755 "$home/app/deploy/backup.sh"
cp "$home"/app/deploy/systemd/saas-chatbot-* /etc/systemd/system/
systemctl daemon-reload
systemctl enable saas-chatbot-api saas-chatbot-worker
systemctl restart saas-chatbot-api saas-chatbot-worker
systemctl enable --now saas-chatbot-backup.timer
site=/etc/nginx/sites-available/saas-chatbot
if [ ! -f "$site" ]; then   # never overwrite what certbot added
    sed "s/DOMAIN/$domain/" "$home/app/deploy/nginx/saas-chatbot.conf" > "$site"
    ln -sf "$site" /etc/nginx/sites-enabled/saas-chatbot
fi
nginx -t
systemctl reload nginx

say "Health"
for _ in $(seq 30); do
    if curl -fs http://127.0.0.1:8000/api/v1/health/ready; then echo; ready=1; break; fi
    sleep 2
done
[ "${ready:-}" ] || { echo "Not ready. See: journalctl -u saas-chatbot-api -n 50" >&2; exit 1; }

cat <<DONE

Installed with model $model. Two steps left:
  1. Point the DNS of $domain here, then:  sudo certbot --nginx -d $domain
  2. Create the first company:
     sudo saas-chatbot scripts/manage.py create "Company" company-slug "Owner Name" owner@company.com
Then open https://$domain
How fast is this server?  sudo saas-chatbot scripts/benchmark.py
DONE
