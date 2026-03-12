#!/usr/bin/env bash
set -euo pipefail

# DataHalo Deployment Script for Ubuntu 22.04 LTS
# Usage: sudo bash setup.sh

echo "========================================="
echo " DataHalo Deployment Script"
echo " Target: Ubuntu 22.04 LTS"
echo "========================================="

# Check root
if [ "$(id -u)" -ne 0 ]; then
    echo "Error: This script must be run as root (use sudo)."
    exit 1
fi

# Check Ubuntu version
if ! grep -q "22.04" /etc/lsb-release 2>/dev/null; then
    echo "Warning: This script is designed for Ubuntu 22.04 LTS."
    read -p "Continue anyway? [y/N]: " confirm
    [ "$confirm" != "y" ] && exit 1
fi

DOMAIN="${1:-}"
if [ -z "$DOMAIN" ]; then
    read -p "Enter your domain (or IP for self-signed cert): " DOMAIN
fi

APP_DIR="/opt/datahalo"
DATA_DIR="/data/datahalo"
USER="datahalo"

echo "[1/10] Creating system user..."
id -u "$USER" &>/dev/null || useradd --system --no-create-home --shell /usr/sbin/nologin "$USER"

echo "[2/10] Creating directory structure..."
mkdir -p "$APP_DIR"
mkdir -p "$DATA_DIR"/{db,uploads,temp}
chown -R "$USER:$USER" "$DATA_DIR"
chmod -R 750 "$DATA_DIR"

echo "[3/10] Installing system dependencies..."
apt-get update -qq
apt-get install -y -qq python3.11 python3.11-venv python3-pip nginx certbot python3-certbot-nginx ufw

echo "[4/10] Setting up Python virtual environment..."
python3.11 -m venv "$APP_DIR/venv"

echo "[5/10] Copying application code..."
# Assumes this script is run from the project root directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cp -r "$SCRIPT_DIR/app" "$APP_DIR/"
cp -r "$SCRIPT_DIR/scripts" "$APP_DIR/"
cp "$SCRIPT_DIR/requirements.txt" "$APP_DIR/"

echo "[6/10] Installing Python dependencies..."
"$APP_DIR/venv/bin/pip" install -q -r "$APP_DIR/requirements.txt"

echo "[7/10] Generating configuration..."
SECRET_KEY=$("$APP_DIR/venv/bin/python" -c "import secrets; print(secrets.token_urlsafe(48))")
cat > "$APP_DIR/.env" <<EOF
DATABASE_URL=sqlite:///$DATA_DIR/db/datahalo.db
UPLOAD_DIR=$DATA_DIR/uploads
TEMP_DIR=$DATA_DIR/temp
SECRET_KEY=$SECRET_KEY
BCRYPT_COST=12
ADMIN_SESSION_TTL=86400
MAX_UPLOAD_SIZE=10485760
EOF
chown "$USER:$USER" "$APP_DIR/.env"
chmod 600 "$APP_DIR/.env"

echo "[8/10] Initializing database..."
cd "$APP_DIR"
"$APP_DIR/venv/bin/python" scripts/init_db.py

echo "Creating admin user..."
"$APP_DIR/venv/bin/python" scripts/create_admin.py

chown -R "$USER:$USER" "$DATA_DIR"

echo "[9/10] Setting up systemd service..."
cp "$APP_DIR/scripts/deploy/datahalo.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable datahalo
systemctl start datahalo

echo "[10/10] Configuring Nginx and firewall..."
# Configure Nginx
sed "s/YOUR_DOMAIN/$DOMAIN/g" "$APP_DIR/scripts/deploy/nginx.conf" > /etc/nginx/sites-available/datahalo
ln -sf /etc/nginx/sites-available/datahalo /etc/nginx/sites-enabled/
rm -f /etc/nginx/sites-enabled/default

# Try to get SSL certificate
echo "Attempting SSL certificate setup..."
if certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos --register-unsafely-without-email 2>/dev/null; then
    echo "SSL certificate obtained successfully."
else
    echo "Certbot failed. Generating self-signed certificate..."
    mkdir -p /etc/letsencrypt/live/"$DOMAIN"
    openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
        -keyout /etc/letsencrypt/live/"$DOMAIN"/privkey.pem \
        -out /etc/letsencrypt/live/"$DOMAIN"/fullchain.pem \
        -subj "/CN=$DOMAIN"
fi

nginx -t && systemctl restart nginx

# Configure UFW
ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp
ufw allow 80/tcp
ufw allow 443/tcp
ufw --force enable

echo ""
echo "========================================="
echo " DataHalo deployment complete!"
echo " URL: https://$DOMAIN"
echo " Admin: https://$DOMAIN/admin/login"
echo "========================================="
