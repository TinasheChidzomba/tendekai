#!/usr/bin/env bash
# TendekAI installer for a Hostinger VPS running HestiaCP (Ubuntu 24.04).
#
#   curl -fsSL https://raw.githubusercontent.com/TinasheChidzomba/tendekai/main/deploy/setup_vps.sh -o /root/tendekai-setup.sh && bash /root/tendekai-setup.sh
#
# What it does: installs the app in /opt/tendekai, runs it as a background service on
# 127.0.0.1, adds the web address in HestiaCP, points it at the app and gets a free
# HTTPS certificate. Your other HestiaCP sites are not touched.
# Safe to run again at any time: it pulls the newest code and restarts the app.
set -euo pipefail

DOMAIN="${DOMAIN:-tendekai.mufudzi.tech}"
REPO="${REPO:-https://github.com/TinasheChidzomba/tendekai.git}"
APP_DIR=/opt/tendekai
SERVICE=tendekai
TPL_NAME=tendekai
HESTIA=/usr/local/hestia
export PATH="$PATH:$HESTIA/bin"

say()  { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m%s\033[0m\n' "$*"; }
fail() { printf '\n\033[1;31mStopped: %s\033[0m\n' "$*"; exit 1; }

[ "$(id -u)" -eq 0 ] || fail "please run this as root."
[ -d "$HESTIA" ] || fail "HestiaCP was not found on this server."

# ---------------------------------------------------------------- 1. packages
say "1/7 Installing system packages (a minute or two)"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq git python3-venv python3-pip curl >/dev/null

# ---------------------------------------------------------------- 2. code
say "2/7 Getting the newest TendekAI code"
git config --global --get-all safe.directory 2>/dev/null | grep -qx "$APP_DIR" || git config --global --add safe.directory "$APP_DIR"
if [ -d "$APP_DIR/.git" ]; then
  git -C "$APP_DIR" fetch -q origin main
  git -C "$APP_DIR" reset -q --hard origin/main     # keeps .env and the database (both untracked)
else
  git clone -q "$REPO" "$APP_DIR" || fail "could not download the code. Is the GitHub repository set to Public?"
fi
git -C "$APP_DIR" log -1 --format='   version: %h %s'

# ---------------------------------------------------------------- 3. python
say "3/7 Installing Python libraries"
[ -x "$APP_DIR/.venv/bin/python" ] || python3 -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/pip" install -q --upgrade pip
"$APP_DIR/.venv/bin/pip" install -q -r "$APP_DIR/requirements.txt"

# ---------------------------------------------------------------- 4. settings
say "4/7 Settings"
if [ -f "$APP_DIR/.env" ] && grep -q '^CAIMEX_API_KEY=..*' "$APP_DIR/.env"; then
  echo "   Existing settings kept (CAIMEX key already saved)."
else
  KEY="${CAIMEX_API_KEY:-}"
  if [ -z "$KEY" ]; then
    printf '   Paste your CAIMEX API key and press Enter.\n   (Nothing will show on screen while you paste; that is normal.)\n   Key: '
    read -rs KEY </dev/tty
    echo
  fi
  # Some web terminals wrap pasted text in invisible markers (ESC[200~ ... ESC[201~); strip them.
  KEY="$(printf '%s' "$KEY" | sed 's/\x1b\[20[01]~//g; s/\[20[01]~//g' | tr -cd '[:alnum:]_.-')"
  [ -n "$KEY" ] || fail "no CAIMEX key was entered. Run the command again."
  ( umask 077
    cat > "$APP_DIR/.env" <<EOF
CAIMEX_API_KEY=$KEY
CAIMEX_BASE_URL=https://api.caimex.ai/v1
MODEL_FAST=deepseek-v4-flash
MODEL_STRONG=qwen-qwen3.5-122b-a10b-gptq-int4
MODEL_CHAT=qwen-qwen3.5-122b-a10b-gptq-int4
MODEL_FALLBACK=caimex/auto
MODEL_OMNI=
MODEL_VISION=qwen-qwen3.5-122b-a10b-gptq-int4
MODEL_EMBED=
MODEL_ASR=
MODEL_NAIVE=deepseek-v4-flash
DEMO_MODE=auto
SANDBOX=on
EOF
  )
  unset KEY
  echo "   Key saved privately in $APP_DIR/.env"
fi

# ---------------------------------------------------------------- 5. service
say "5/7 Starting the app as a background service"
id "$SERVICE" >/dev/null 2>&1 || useradd --system --home-dir "$APP_DIR" --shell /usr/sbin/nologin "$SERVICE"
port_busy() { ss -ltnH "sport = :$1" | grep -q .; }
if [ -f "$APP_DIR/.port" ]; then
  PORT="$(cat "$APP_DIR/.port")"
else
  PORT="${PORT:-8010}"
  while port_busy "$PORT"; do PORT=$((PORT + 1)); done
  echo "$PORT" > "$APP_DIR/.port"
fi
mkdir -p "$APP_DIR/data"
chown -R "$SERVICE:$SERVICE" "$APP_DIR"
chmod 600 "$APP_DIR/.env"

cat > "/etc/systemd/system/$SERVICE.service" <<EOF
[Unit]
Description=TendekAI (honest books for Zimbabwean traders)
After=network-online.target
Wants=network-online.target

[Service]
User=$SERVICE
Group=$SERVICE
WorkingDirectory=$APP_DIR
ExecStart=$APP_DIR/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port $PORT --proxy-headers --forwarded-allow-ips=127.0.0.1
Restart=always
RestartSec=3
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable -q "$SERVICE"
systemctl restart "$SERVICE"

ok=""
for _ in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:$PORT/api/status" >/dev/null 2>&1; then ok=1; break; fi
  sleep 1
done
[ -n "$ok" ] || { journalctl -u "$SERVICE" -n 30 --no-pager; fail "the app did not start (log above)."; }
echo "   App running on 127.0.0.1:$PORT"

# Auto-update: every 5 minutes, pull new commits from GitHub (main) and restart the app.
# Turn it off with:  systemctl disable --now tendekai-update.timer
cat > /usr/local/bin/tendekai-update <<'UPDATER'
#!/usr/bin/env bash
set -euo pipefail
APP_DIR=/opt/tendekai
as_app() { runuser -u tendekai -- "$@"; }
old="$(as_app git -C "$APP_DIR" rev-parse HEAD)"
as_app git -C "$APP_DIR" fetch -q origin main
new="$(as_app git -C "$APP_DIR" rev-parse origin/main)"
[ "$old" = "$new" ] && exit 0
as_app git -C "$APP_DIR" reset -q --hard origin/main
if ! as_app git -C "$APP_DIR" diff --quiet "$old" "$new" -- requirements.txt; then
  as_app "$APP_DIR/.venv/bin/pip" install -q -r "$APP_DIR/requirements.txt"
fi
systemctl restart tendekai
logger -t tendekai-update "updated ${old:0:7} -> ${new:0:7}"
UPDATER
chmod 755 /usr/local/bin/tendekai-update
cat > /etc/systemd/system/tendekai-update.service <<'UNIT'
[Unit]
Description=Pull the newest TendekAI code from GitHub and restart if it changed

[Service]
Type=oneshot
ExecStart=/usr/local/bin/tendekai-update
UNIT
cat > /etc/systemd/system/tendekai-update.timer <<'UNIT'
[Unit]
Description=Check GitHub for TendekAI updates every 5 minutes

[Timer]
OnBootSec=2min
OnUnitActiveSec=5min

[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable -q --now tendekai-update.timer
echo "   Auto-update on: new code on GitHub goes live within 5 minutes."

# ---------------------------------------------------------------- 6. web address
say "6/7 Adding $DOMAIN to HestiaCP"
# shellcheck disable=SC1091
source "$HESTIA/conf/hestia.conf"
# Use the HestiaCP user that owns this address or its parent domain (mufudzi.tech).
owner_of() {
  { grep -ls "^DOMAIN='$1'" "$HESTIA"/data/users/*/web.conf "$HESTIA"/data/users/*/dns.conf \
      "$HESTIA"/data/users/*/mail.conf 2>/dev/null || true; } | awk -F/ 'NR==1{print $(NF-1)}'
}
HUSER="$(owner_of "$DOMAIN")"
[ -n "$HUSER" ] || HUSER="$(owner_of "${DOMAIN#*.}")"
if [ -z "$HUSER" ]; then
  if v-list-user admin >/dev/null 2>&1; then HUSER="admin"; else HUSER="$(v-list-users plain | awk 'NR==1{print $1}')"; fi
fi
echo "   HestiaCP user: $HUSER"

if [ -n "${PROXY_SYSTEM:-}" ]; then
  TDIR="$HESTIA/data/templates/web/nginx";         P='%proxy_port%'; PS='%proxy_ssl_port%'
else
  TDIR="$HESTIA/data/templates/web/nginx/php-fpm"; P='%web_port%';   PS='%web_ssl_port%'
fi
mkdir -p "$TDIR"

cat > "$TDIR/$TPL_NAME.tpl" <<'EOF'
# TendekAI: forwards the site to the app on this server.
server {
    listen      %ip%:__P__;
    server_name %domain_idn% %alias_idn%;
    include %home%/%user%/conf/web/%domain%/nginx.forcessl.conf*;
    client_max_body_size 20m;

    location ~ /\.(?!well-known\/) { deny all; return 404; }

    location / {
        proxy_pass         http://127.0.0.1:__PORT__;
        proxy_http_version 1.1;
        proxy_set_header   Host $host;
        proxy_set_header   X-Real-IP $remote_addr;
        proxy_set_header   X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header   X-Forwarded-Proto $scheme;
        proxy_read_timeout 120s;
    }

    include %home%/%user%/conf/web/%domain%/nginx.conf_*;
}
EOF

cat > "$TDIR/$TPL_NAME.stpl" <<'EOF'
# TendekAI (HTTPS): forwards the site to the app on this server.
server {
    listen      %ip%:__PS__ ssl;
    server_name %domain_idn% %alias_idn%;
    ssl_certificate     %ssl_pem%;
    ssl_certificate_key %ssl_key%;
    include %home%/%user%/conf/web/%domain%/nginx.hsts.conf*;
    client_max_body_size 20m;

    location ~ /\.(?!well-known\/) { deny all; return 404; }

    location / {
        proxy_pass         http://127.0.0.1:__PORT__;
        proxy_http_version 1.1;
        proxy_set_header   Host $host;
        proxy_set_header   X-Real-IP $remote_addr;
        proxy_set_header   X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header   X-Forwarded-Proto $scheme;
        proxy_read_timeout 120s;
    }

    include %home%/%user%/conf/web/%domain%/nginx.ssl.conf_*;
}
EOF
sed -i "s/__PS__/$PS/; s/__P__/$P/; s/__PORT__/$PORT/g" "$TDIR/$TPL_NAME.tpl" "$TDIR/$TPL_NAME.stpl"

if v-list-web-domain "$HUSER" "$DOMAIN" >/dev/null 2>&1; then
  echo "   $DOMAIN already exists in HestiaCP; updating it."
else
  v-add-web-domain "$HUSER" "$DOMAIN"
fi
v-delete-web-domain-alias "$HUSER" "$DOMAIN" "www.$DOMAIN" >/dev/null 2>&1 || true   # no DNS for www, so it would break HTTPS

if [ -n "${PROXY_SYSTEM:-}" ]; then
  v-change-web-domain-proxy-tpl "$HUSER" "$DOMAIN" "$TPL_NAME"
else
  v-change-web-domain-tpl "$HUSER" "$DOMAIN" "$TPL_NAME"
fi
echo "   $DOMAIN now points to TendekAI."

# ---------------------------------------------------------------- 7. https
say "7/7 HTTPS certificate"
CRT="/home/$HUSER/conf/web/$DOMAIN/ssl/$DOMAIN.crt"
MYIP="$(curl -fsS --max-time 10 https://api.ipify.org || hostname -I | awk '{print $1}')"
if [ -s "$CRT" ]; then
  echo "   Certificate already in place."
else
  for _ in $(seq 1 18); do
    getent ahostsv4 "$DOMAIN" | grep -q "$MYIP" && break
    echo "   Waiting for $DOMAIN to point at $MYIP..."
    sleep 10
  done
  if v-add-letsencrypt-domain "$HUSER" "$DOMAIN"; then
    v-add-web-domain-ssl-force "$HUSER" "$DOMAIN" >/dev/null 2>&1 || true
    echo "   HTTPS is on."
  else
    warn "   The certificate could not be issued yet (the web address may still be spreading)."
    warn "   Wait 10 minutes and run the same command again."
  fi
fi

say "Done"
code="$(curl -sk -o /dev/null -w '%{http_code}' --resolve "$DOMAIN:443:$MYIP" "https://$DOMAIN/api/status" || true)"
echo "   Check: https://$DOMAIN/api/status answered $code (200 means all good)"
printf '\n   Open \033[1mhttps://%s\033[0m on your phone.\n   Judge view: https://%s/judge\n\n' "$DOMAIN" "$DOMAIN"
