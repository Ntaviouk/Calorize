#!/usr/bin/env bash
# One-time bootstrap of a fresh Ubuntu 24.04 VM. Run as the admin user (not root): bash setup-server.sh
# Idempotent: safe to re-run.
set -euo pipefail

if [ "$(id -u)" -eq 0 ]; then echo "Run as a normal user with sudo, not as root." >&2; exit 1; fi
APP_USER="$USER"
APP_DIR=/opt/calorize

echo "==> Installing Docker Engine and the compose plugin"
if ! command -v docker >/dev/null 2>&1 || ! docker compose version >/dev/null 2>&1; then
  sudo apt-get update
  sudo apt-get install -y ca-certificates curl openssl
  sudo install -m 0755 -d /etc/apt/keyrings
  sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  sudo chmod a+r /etc/apt/keyrings/docker.asc
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
    | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
  sudo apt-get update
  sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi
sudo systemctl enable --now docker
sudo usermod -aG docker "$APP_USER"

echo "==> Swap"
if [ "$(swapon --show --noheadings | wc -l)" -eq 0 ]; then
  if [ ! -f /swapfile ]; then
    sudo fallocate -l 2G /swapfile
    sudo chmod 600 /swapfile
    sudo mkswap /swapfile
  fi
  sudo swapon /swapfile
  grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
else
  echo "Swap already configured."
fi

echo "==> Unattended upgrades and firewall"
sudo apt-get install -y unattended-upgrades ufw
echo 'APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";' | sudo tee /etc/apt/apt.conf.d/20auto-upgrades >/dev/null
sudo ufw allow OpenSSH
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw allow 443/udp
sudo ufw --force enable

echo "==> $APP_DIR"
sudo mkdir -p "$APP_DIR/backups"
sudo chown -R "$APP_USER":"$APP_USER" "$APP_DIR"

if [ -f "$APP_DIR/.env" ]; then
  echo ".env already exists, leaving it untouched."
else
  read -r -p "Public hostname (DOMAIN, e.g. calorize-xyz.westeurope.cloudapp.azure.com): " DOMAIN
  [ -n "$DOMAIN" ] || { echo "DOMAIN is required" >&2; exit 1; }
  read -r -p "Google OAuth client ID (optional, Enter to skip): " GOOGLE_CLIENT_ID
  read -r -p "Contact email for Web Push (optional): " VAPID_EMAIL
  SECRET_KEY=$(openssl rand -base64 48 | tr -d '\n=+/')
  PG_PASS=$(openssl rand -hex 24)
  umask 077
  cat > "$APP_DIR/.env" <<EOF
DOMAIN=$DOMAIN
POSTGRES_DB=calorize
POSTGRES_USER=calorize
POSTGRES_PASSWORD=$PG_PASS
DATABASE_URL=postgresql+psycopg://calorize:$PG_PASS@db:5432/calorize
SECRET_KEY=$SECRET_KEY
COOKIE_SECURE=true
CORS_ORIGINS=https://$DOMAIN
GOOGLE_CLIENT_ID=$GOOGLE_CLIENT_ID
VAPID_SUBJECT=mailto:${VAPID_EMAIL:-admin@$DOMAIN}
FORWARDED_ALLOW_IPS=*
EOF
  chmod 600 "$APP_DIR/.env"
  echo "Created $APP_DIR/.env"
fi

cat <<'MSG'

Done. Log out and back in so the docker group applies.
Suggested backup cron (crontab -e):
  17 3 * * * /opt/calorize/backup.sh >> /opt/calorize/backups/backup.log 2>&1
(the first deploy copies backup.sh into /opt/calorize; add the cron line after that.)
MSG

