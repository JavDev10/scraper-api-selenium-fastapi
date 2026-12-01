#!/usr/bin/env bash
# Instalación en un servidor Ubuntu 24.04 (trae Python 3.12) sin Docker. Ejecutar como root desde la
# raíz del repositorio: sudo bash deploy/install.sh
set -euo pipefail

APP_DIR=/opt/scraper-service
CONF_DIR=/etc/scraper-service

# 1. Dependencias del sistema: Python, Redis y Chrome.
apt-get update
apt-get install -y python3.12 python3.12-venv redis-server wget
if ! command -v google-chrome >/dev/null; then
    wget -q -O /tmp/chrome.deb https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb
    apt-get install -y /tmp/chrome.deb
fi

# 2. Usuario de sistema sin login ni shell.
id scraper >/dev/null 2>&1 || useradd --system --home-dir /var/lib/scraper-service --shell /usr/sbin/nologin scraper

# 3. Código + entorno virtual.
mkdir -p "$APP_DIR"
cp -r app gunicorn.conf.py requirements.txt "$APP_DIR"/
python3.12 -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/pip" install --upgrade pip
"$APP_DIR/.venv/bin/pip" install -r "$APP_DIR/requirements.txt"

# 4. Configuración (no se sobrescribe si ya existe).
mkdir -p "$CONF_DIR"
[ -f "$CONF_DIR/scraper.env" ] || cp deploy/scraper.env.example "$CONF_DIR/scraper.env"
chown root:scraper "$CONF_DIR/scraper.env"
chmod 640 "$CONF_DIR/scraper.env"

# 5. Servicios.
cp deploy/scraper-api.service deploy/scraper-worker@.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now redis-server scraper-api scraper-worker@1 scraper-worker@2

systemctl --no-pager status scraper-api scraper-worker@1 | head -n 20
echo "Listo. Logs: journalctl -u scraper-api -u 'scraper-worker@*' -f"
