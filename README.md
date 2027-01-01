# Art Sign

Sign your digital art, and let anyone check that it comes from you and wasn't changed. No accounts and no central server.

- **Sign:** you get a `.art` file with your original and your signature, and optionally a copy of the picture with a small code to scan.
- **Check:** open a `.art` file, or scan the code on a picture.
- **Know who it is:** artists confirm each other in person. Names alone prove nothing.

Signatures combine ML-DSA-65, designed to resist quantum computers, with Ed25519 (OpenPGP, [RFC 9980](https://www.rfc-editor.org/rfc/rfc9980)).

> **Early software.** Nobody independent has reviewed its security. Use test profiles until you are comfortable with it.

## Use it

**With the app**, which shares public records with other copies over [Reticulum](https://reticulum.network):

    git clone https://github.com/pol5656/artsign.git
    cd artsign
    python3 -m venv venv
    venv/bin/pip install -r app/requirements.txt
    venv/bin/python app/artsign.py

On Windows, use `venv\Scripts\` in place of `venv/bin/`. Your browser opens the page. The app stops 30 minutes after you close it.

To make double-click apps for Windows, Mac and Linux, run the **Build apps** workflow in the Actions tab. They aren't signed, so Windows and macOS show a warning. Change `app/entrance.txt` first if you will give them to people who use your own website.

**Without the app:** download [`web/dist/artsign.html`](web/dist/artsign.html) and open it in a browser. It signs and checks offline. It has no directory and no picture codes.

## Host a website

More hosts make the network stronger. It takes one server, one domain and a few commands: **[docs/DEPLOY.md](docs/DEPLOY.md)**.

## How it stays honest

- Private keys never leave the browser page. The app refuses data that contains one.
- Every copy verifies every record before keeping it, and the page verifies it again. A dishonest host can hide records but can't forge them.
- A code on a picture proves who signed the small preview it opens. It can be copied onto another picture, so people have to compare the two.
- A signature shows who *says* they made something. It can't prove that a person made it, or when.

## The directory, and abuse

| | In the app | On a website |
|---|---|---|
| Who appears | Every artist who shared their profile | Only artists the host lists, and those they confirmed |
| Protection | Entries are signed, unconfirmed ones come last, and anyone can hide a profile for themselves | The same, plus Cloudflare Turnstile, which is checked on the server, and limits on searches |

There is no captcha inside the app. It has no server that could check one, and anybody could run a changed copy without it. Someone determined can still add many fake profiles there, but can't make them look confirmed.

## How copies find each other

The app connects straight to one Art Sign website, the one in `app/entrance.txt` or chosen in the app, and learns about others from it. It remembers them, so it keeps working if the first one closes.

It also uses the public Reticulum network. There it starts from the nodes in [`app/starter-nodes.txt`](app/starter-nodes.txt), discovers others, and remembers them for 90 days. `python app/artsign.py --check` tests which ones answer. If you run a stable public node, please suggest it.

## For developers

| Folder | Contents |
|---|---|
| `app/` | The app and website server, in Python. The `.html` files here are built from `web/` |
| `web/src/` | The source of the pages |
| `deploy/` | Installer, systemd service and nginx site |
| `docs/` | [Hosting guide](docs/DEPLOY.md) and [file format and protocol](docs/FORMAT.md) |
| `tests/` | End-to-end tests on a private network |

Build the pages with `cd web && npm ci && python3 build.py`. The result is always the same, so `python3 build.py --check` proves that the built pages match the source.

Run the tests on Linux:

    pip install -r app/requirements.txt pillow opencv-python-headless playwright && playwright install chromium
    python3 tests/standalone.py    # also network.py, hosts.py, directory.py, codes.py and website.py

They print `OK` or `BAD` for each check.

Report security problems as described in [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE). The pages include other libraries, and the app depends on Reticulum, whose license is not a standard open source one. See [THIRD_PARTY.md](THIRD_PARTY.md).
