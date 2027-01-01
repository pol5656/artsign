# Host your own Art Sign website

Anyone can host one. Each website opens the small codes on pictures, can show a directory of artists, and keeps a copy of the public records, so the network doesn't depend on any single host. A host can't sign, confirm or cancel anything for anyone.

You need a server with Debian 12 or newer, or Ubuntu 22.04 or newer, and a domain or subdomain. You also need your own Art Sign profile, shared from the app.

## 1. Point a domain to your server

Create an `A` record (and `AAAA` if you use IPv6) for a name such as `art.example.com`. It must be used only for Art Sign, without a path. **Choose one you will keep:** codes on posted pictures can't be changed.

## 2. Install

    sudo apt install git nginx python3-venv certbot python3-certbot-nginx
    git clone https://github.com/pol5656/artsign.git
    cd artsign
    sudo ./deploy/install.sh art.example.com "YOUR ARTIST ID"

Find your artist ID in the app: **My profile**, **Show my code**, **My artist ID**.

The installer puts the program in `/opt/artsign`, its data in `/var/lib/artsign`, and runs it as its own user without a login. It adds one nginx site and doesn't change your others.

## 3. Turn on HTTPS

    sudo certbot --nginx -d art.example.com

Codes on pictures use `https://`, so they don't work without this step.

## 4. Turn on the directory (optional)

The directory needs [Cloudflare Turnstile](https://developers.cloudflare.com/turnstile/), a check that visitors are people. It works even if your domain isn't on Cloudflare.

1. In the Cloudflare dashboard, open Turnstile and add a widget for your domain.
2. Put both keys in the settings file:

       sudo nano /etc/artsign.env

3. Restart: `sudo systemctl restart artsign`

Without the keys the directory stays off and everything else works. Keep the secret key private. Only the directory page loads anything from Cloudflare. Pages opened from picture codes don't.

## 5. Use your website in the app

In the app, open **My profile**, **Files and safety**, **Website for my picture codes**, and save `https://art.example.com`. Other artists can do the same if you list or confirm them.

## What your website shows

Only artists in `/var/lib/artsign/artists.txt`, and artists they confirmed. You are responsible for what your website shows, so list people you know.

- **Add an artist:** add their artist ID on a new line and restart.
- **Remove a listed artist:** delete the line and restart.
- **Hide someone you confirmed:** a confirmation that was shared can't be taken back. Remove your own ID and list each artist you do want.

Artists who shared their profile agreed to appear on Art Sign websites. Depending on your country you may need a privacy notice, because the site shows names and, in the directory, uses Cloudflare.

## Update

    cd artsign && git pull && sudo ./deploy/install.sh art.example.com

Your data, keys and nginx site are kept.

## If something doesn't work

| Problem | What to check |
|---|---|
| The service stops | `sudo journalctl -u artsign -n 50` |
| No connection to other copies | `sudo -u artsign ARTSIGN_HOME=/var/lib/artsign /opt/artsign/venv/bin/python /opt/artsign/app/artsign.py --check` tests the starter nodes. Outgoing TCP must be allowed, often on port 4242. No incoming port is needed except 80 and 443 |
| "We can't find this signature here" | The artist isn't listed or confirmed by someone listed, or the record hasn't arrived. The artist should keep the app open |
| The directory check fails | The widget's domain in Cloudflare must match yours, and the server must reach `challenges.cloudflare.com` |

The first start can take a few minutes before other copies see it, because Reticulum does a one-time calculation.

## Remove it

    sudo systemctl disable --now artsign
    sudo rm -r /opt/artsign /var/lib/artsign /etc/artsign.env /etc/systemd/system/artsign.service /etc/nginx/conf.d/artsign.conf
    sudo systemctl daemon-reload && sudo nginx -t && sudo systemctl reload nginx
    sudo userdel artsign

Codes that point to your website stop opening. The pictures can still be checked with the app while another copy has the signature.
