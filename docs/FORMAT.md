# The .art format, version 1

A `.art` file is an uncompressed ZIP. Any unzip tool can extract it. Extracting is not checking: use `artsign.html` or an OpenPGP tool that supports RFC 9980.

## Kinds

`art.txt` must be first when writing. It holds `ART 1`, `Kind:` and `Saved:`.

| Kind | `key.asc` | Also contains |
|---|---|---|
| `artwork` | The artist's public key | `statement.asc`, `artwork/original.<ext>`, vouches for the artist |
| `card` | A public key | Vouches for that key |
| `profile` | The owner's public key | `secret.asc` (the password-protected private key), keys and vouches the owner has collected. **Private.** Uses the extension `.artkey` |
| `circle` | The owner's public key | Same as a profile without `secret.asc`. Older files only |
| `revocation` | A public key with its OpenPGP revocation signature | Nothing |

- `people/<fingerprint>.asc`: public keys of other artists
- `vouches/<voucher>-<subject>.asc`: signed vouches
- `README.txt` and `art.txt` are not signed. Never use them to decide trust.

The interface uses plain words: a vouch is a "confirmation", a fingerprint is an "artist ID" and a revocation is an "emergency file".

A profile may also have `Share: yes` or `Share: no` in `art.txt`: whether the owner agreed to publish their key and confirmations.

## Signed texts

Both are OpenPGP cleartext signatures made with ML-DSA-65+Ed25519 v6 keys. Fingerprints and hashes are lowercase hex.

Artwork (`statement.asc`):

    ARTWORK SIGNATURE v2
    Title: ...
    Artist: ...
    Date: YYYY-MM-DD
    Statement: ...            (optional)
    File: original.png
    SHA-512: ...
    Preview SHA-512: ...      (optional, hash of preview.jpg)
    Process SHA-512: ...      (optional, repeatable)
    Link: ...                 (optional)
    Key: <artist fingerprint>

Vouch:

    ARTIST KEY VOUCH v1
    I checked in person, or live with someone I know, that this key belongs to this artist.
    Artist: <name on the key>
    Key: <subject fingerprint>
    Voucher: <voucher fingerprint>
    Date: YYYY-MM-DD

Directory entry:

    ARTIST LISTING v1
    Artist: <name on the key>
    About: ...                (optional, up to 160 characters in the app)
    Link: https://...         (optional)
    Shown: yes | no
    Updated: <Unix time, 10 digits>
    Key: <artist fingerprint>

Only the entry with the highest `Updated` counts, so an artist can change it or leave the directory, and an old copy can't undo that. Readers ignore entries dated more than a day ahead. A profile keeps its own entry as `listing.asc`. Names are not unique and not checked: readers must show who confirmed each artist.

The QR code for a key is `ART1:` followed by the fingerprint in uppercase hex.

## Rules for readers

1. Accept only the exact ZIP layout: method 0, no flags, no extra fields or comments, fixed DOS date 1980-01-01, no data before, between or after entries, no duplicate names. Check every CRC-32.
2. Accept only ML-DSA-65+Ed25519 keys. Verify the key's self-signature.
3. Reject an artwork unless the signature is valid, `Key:` equals the fingerprint of `key.asc`, and the original matches `SHA-512:`.
4. Ignore vouches that don't verify, and vouches from revoked keys.
5. Trust stops at two steps: keys the profile's owner verified, and keys vouched for by those. Read the owner's own vouches only from their profile, never from a file received from someone else.
6. A revoked key stays revoked. It cancels all its signatures, including older ones.
7. Show how old the profile file is. Missing revocations can't be detected offline.

## Codes on pictures

A QR code holds at most 2,953 bytes, less than one ML-DSA-65 signature. So the code holds a link: `<entrance>/Q/<id>`, all uppercase.

The id is the SHA-256 hash of the signed artwork text (UTF-8, LF line ends, no final line end) in base32 without padding. It fixes the artist's key, the original and the preview. A website can withhold the signature but can't replace it.

The preview is a JPEG of at most 24,000 bytes. Readers must show it and ask people to compare, because a code can be copied onto any picture. The copy with the code is a different file from the signed original, so its hash is never checked.

`GET /r/<id>` on the website returns JSON: `asc`, `preview` (base64), `keys`, `vouches`, `roots` (artists the website lists) and `root_keys`. Readers verify all of it and recompute the id.

## Website directory

Off unless the host sets Cloudflare Turnstile keys. `POST /d/open` with `{token}` checks the token with Cloudflare, including its host name and the action `directory`, and returns `{pass}`, good for 15 minutes or 60 searches. `POST /d/search` with `{pass, text}` returns `listings`, `keys`, `vouches`, `roots`, `root_keys` and `total`. `text` is part of a name or description, or the first 6 to 64 characters of an artist ID. Only listed artists and those they confirmed are returned.

## Network

Copies of the app exchange public keys, confirmations and revocations over Reticulum, destination `artsign.node.v1`. Nobody has a special role. Profiles and original artworks are never sent. Signed previews are sent only for art the artist added a code to, and a copy keeps only those by artists it follows.

Copies meet in two ways. They connect straight to websites: `GET /node` returns `{app, node, port}`, where `node` is the Reticulum destination, reached with a TCP client interface on that port. And they hear each other's announcements over the public network. Websites pass on the addresses of other websites they have reached (`/hosts`).

Each record has an id: `K0<fingerprint>` for a key, `K1<fingerprint>` for a revoked key, `V<voucher><subject>` for a confirmation, `L<fingerprint><updated>` for a directory entry. Requests, all open to anyone:

| Path | Data | Answer |
|---|---|---|
| `/sum` | none | 64 hashes, one per bucket: first 8 bytes of SHA-256 over the sorted ids. Bucket = first byte of SHA-256(id) mod 64 |
| `/ids` | bucket numbers | ids in those buckets |
| `/get` | ids | `{keys, vouches, listings}`, lists of armored text |
| `/put` | `{keys, vouches, listings}` | number of new records |
| `/works` | none | `<id><fingerprint>` of each signed preview it keeps |
| `/work` | id | `{asc, preview, key}` or `{}` |
| `/offer` | list from `/works` | the ones it wants |
| `/pwork` | `{asc, preview, key}` | whether it kept it |
| `/hosts` | none | addresses of websites it has reached |
| `/who` | fingerprints | their keys, confirmations about them and the keys of whoever confirmed them |

Every copy verifies every record before it keeps or passes it on, and the page verifies it again. A revoked key replaces the key and can't be replaced back. A node may withhold or delay records, but can't forge them. Reticulum's own encryption is not post-quantum. That doesn't weaken the records, which are public and carry post-quantum signatures.
