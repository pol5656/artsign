# Third-party software

Built into the pages:

| Library | License |
|---|---|
| [OpenPGP.js](https://github.com/openpgpjs/openpgpjs) 6.4.0 | LGPL-3.0-or-later, [text](web/licenses/openpgpjs-LGPL-3.0.txt) and the [GPL it refers to](https://www.gnu.org/licenses/gpl-3.0.html). To use another version, replace it in `web/package.json` and rebuild |
| [jsQR](https://github.com/cozmo/jsQR) 1.4.0 | Apache-2.0, [text](web/licenses/jsqr-Apache-2.0.txt) |
| [qrcode-generator](https://github.com/kazuhikoarase/qrcode-generator) 2.0.4 | MIT, © 2009 Kazuhiko Arase |

Installed separately by `app/requirements.txt`:

| Package | License |
|---|---|
| [Reticulum (`rns`)](https://github.com/markqvist/Reticulum) | Reticulum License. It is not a standard open source license and has limits on use. Read it before you distribute built apps, which contain it |
| [pysequoia](https://github.com/wiktor-k/pysequoia) | See its package |

The website's directory page loads Cloudflare Turnstile from Cloudflare when a host turns it on.
