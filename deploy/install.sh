#!/usr/bin/env bash
# Installs or updates an Art Sign website on Debian or Ubuntu. Safe to run again.
#   sudo ./deploy/install.sh art.example.com "YOUR ARTIST ID"
set -euo pipefail
DOMAIN="${1:-}"; ARTIST="$(printf '%s' "${2:-}" | tr -d '[:space:]:' | tr 'A-F' 'a-f')"
SRC="$(cd "$(dirname "$0")/.." && pwd)"; DIR=/opt/artsign; DATA=/var/lib/artsign
die() { echo "Error: $*" >&2; exit 1; }

[ "$(id -u)" = 0 ] || die "run this with sudo"
[[ "$DOMAIN" =~ ^([a-z0-9-]+\.)+[a-z0-9-]+$ ]] || die "give your domain first, in lower case, such as art.example.com"
if [ -n "$ARTIST" ]; then [[ "$ARTIST" =~ ^[0-9a-f]{64}$ ]] || die "the artist ID must have 64 letters and numbers. Copy it from the app: My profile, Show my code, My artist ID"
elif [ ! -s "$DATA/artists.txt" ]; then die "give your artist ID second. You find it in the app: My profile, Show my code, My artist ID"; fi
command -v nginx >/dev/null || die "install nginx first: apt install nginx"
python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' || die "Python 3.9 or newer is needed"
python3 -c 'import ensurepip' 2>/dev/null || die "install this first: apt install python3-venv"

id artsign >/dev/null 2>&1 || useradd --system --home-dir "$DATA" --shell /usr/sbin/nologin artsign
install -d -m 755 "$DIR"; install -d -m 700 -o artsign -g artsign "$DATA"
if [ "$SRC" != "$DIR" ]; then rm -rf "$DIR/app" "$DIR/web"; cp -r "$SRC/app" "$DIR/app"; mkdir -p "$DIR/web"; cp -r "$SRC/web/dist" "$DIR/web/dist"; chmod -R a+rX "$DIR/app" "$DIR/web"; fi
[ -x "$DIR/venv/bin/python" ] || python3 -m venv "$DIR/venv"
"$DIR/venv/bin/pip" install --quiet --disable-pip-version-check -r "$DIR/app/requirements.txt"

echo "https://$DOMAIN" > "$DATA/address.txt"
if [ -n "$ARTIST" ] && ! grep -qis "^$ARTIST" "$DATA/artists.txt"; then echo "$ARTIST" >> "$DATA/artists.txt"; fi
chown artsign:artsign "$DATA/artists.txt" "$DATA/address.txt"
[ -e /etc/artsign.env ] || install -m 600 "$SRC/deploy/artsign.env.example" /etc/artsign.env
install -m 644 "$SRC/deploy/artsign.service" /etc/systemd/system/artsign.service
systemctl daemon-reload; systemctl enable --quiet artsign; systemctl restart artsign

# Never touch an existing site file: certbot has written the certificate into it
CONF=/etc/nginx/conf.d/artsign.conf
if [ ! -e "$CONF" ]; then
  sed "s/art\.example\.com/$DOMAIN/g" "$SRC/deploy/nginx.conf" > "$CONF"
  if ! nginx -t; then rm -f "$CONF"; die "nginx did not accept the new site, so it was removed. Your other sites are unchanged."; fi
  systemctl reload nginx
fi
cat <<END

Art Sign is installed.
1. Add HTTPS, if you haven't yet:   sudo certbot --nginx -d $DOMAIN
   Then open TCP port 4242, so the app can connect. With ufw: sudo ufw allow 4242/tcp
   Your provider may have its own firewall too.
2. Turn on the directory:           sudo nano /etc/artsign.env   then   sudo systemctl restart artsign
3. See that it runs:                sudo journalctl -u artsign | grep Status
END
