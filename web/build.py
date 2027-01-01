"""Builds every page into one self-contained file. Run: npm ci && python3 build.py (add --check to only compare)"""
import base64, hashlib, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
OUT = {"artsign.html": HERE / "dist", "SHA512.txt": HERE / "dist", "page.html": HERE.parent / "app", "scan.html": HERE.parent / "app", "artists.html": HERE.parent / "app"}
read = lambda p: (HERE / p).read_text(encoding="utf-8").replace("\r\n", "\n")
sri = lambda s: "'sha256-" + base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() + "'"
PGP, QR, JSQR = (read("node_modules/" + p) for p in ("openpgp/dist/openpgp.min.js", "qrcode-generator/dist/qrcode.js", "jsqr/dist/jsQR.js"))
CSS = read("src/style.css")
SITE_CSS = CSS + read("src/site.css")


def page(body, css, scripts, connect, extra_csp="", script_hosts="", frame="", head="", referrer="no-referrer"):
    """The security policy allows these exact scripts and nothing else."""
    assert not any("</script" in j.lower() or "<!--" in j for j in scripts)
    csp = f"default-src 'none'; script-src {' '.join(map(sri, scripts))}{extra_csp}{script_hosts}; style-src {sri(css)}; img-src blob:; connect-src {connect}; {frame}form-action 'none'; base-uri 'none'"
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{csp}">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="{referrer}">{head}
<title>Art Sign</title><style>{css}</style></head><body>
{read(body)}{''.join('<script>' + j + '</script>' for j in scripts)}
</body></html>
"""


main = [PGP, QR, JSQR, read("src/app.js")]
make = lambda connect, entrance: page("src/body.html", CSS, main, connect, " 'wasm-unsafe-eval'", head=f'\n<meta name="entrance" content="{entrance}">')
CF = "https://challenges.cloudflare.com"
files = {
    "artsign.html": make("'none'", ""),                      # opened by hand: no connections at all
    "page.html": make("'self'", "__ENTRANCE__"),             # inside the app: may talk to the app only
    "scan.html": page("src/scan.html", SITE_CSS, [PGP, read("src/scan.js")], "'self'", head='<meta name="robots" content="noindex">'),
    "artists.html": page("src/artists.html", SITE_CSS, [PGP, read("src/artists.js")], "'self'", script_hosts=" " + CF, frame=f"frame-src {CF}; ", referrer="strict-origin",
                         head=f'<meta name="robots" content="noindex"><meta name="turnstile" content="__SITE_KEY__">').replace("</body>", f'<script src="{CF}/turnstile/v0/api.js?render=explicit&amp;onload=artsignReady" async defer></script></body>'),
}
files["SHA512.txt"] = hashlib.sha512(files["artsign.html"].encode()).hexdigest() + "  artsign.html\n"
bad = 0
for name, text in files.items():
    f = OUT[name] / name; f.parent.mkdir(exist_ok=True)
    if "--check" in sys.argv:
        same = f.exists() and f.read_bytes() == text.encode(); bad += not same; print("same     " if same else "DIFFERENT", f.relative_to(HERE.parent))
    else: f.write_bytes(text.encode()); print("wrote", f.relative_to(HERE.parent), len(text))
sys.exit(1 if bad else 0)
