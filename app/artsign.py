#!/usr/bin/env python3
"""Art Sign companion app.

Opens the Art Sign page on this computer and shares public artist records with
other copies over Reticulum. It never receives private keys: the page does all
signing, and this program refuses anything that looks like one.

  artsign.py            open the page and sync while it is in use
  artsign.py --node     run in the background only, for a computer that stays on
  artsign.py --check    test which starter nodes can be reached, then exit
  artsign.py --node --web 127.0.0.1:47880
                        also answer scanned codes, behind your own web server
"""
import argparse, base64, hashlib, ipaddress, json, os, random, re, secrets, socket, sqlite3, ssl, sys, threading, time, urllib.parse, urllib.request, warnings, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import certifi
import pysequoia
import RNS
from RNS.vendor.configobj import ConfigObj

VERSION = "7.1"
warnings.filterwarnings("ignore", category=DeprecationWarning, message="Use Tsk")
PORT = int(os.environ.get("ARTSIGN_PORT", 47873))
HERE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
FAST = bool(os.environ.get("ARTSIGN_TEST"))          # shorter timers for the test suite
ANNOUNCE_EVERY = 8 if FAST else 6 * 3600
SYNC_EVERY = 4 if FAST else 600
HOST_EVERY = 4 if FAST else 120                       # how often to compare records with a website we are connected to
TLS = ssl.create_default_context(cafile=certifi.where())
IDLE_EXIT = 30 * 60
MAX_KEY, MAX_VOUCH, MAX_PREVIEW = 24_000, 12_000, 24_000   # bytes
WORKS_LIMIT = 500_000_000
ENTRANCE = re.compile(r"https://(?:[a-z0-9-]+\.)+[a-z0-9-]+(:\d+)?")
WORK_ID = re.compile(r"[A-Z2-7]{52}")
STORE_LIMIT = 300_000_000
BATCH = 200_000                                       # bytes per network reply
BUCKETS = 64
V1 = "ARTIST KEY VOUCH v1"
FPR = re.compile(r"[0-9a-f]{64}")


def data_dir():
    if os.environ.get("ARTSIGN_HOME"): return Path(os.environ["ARTSIGN_HOME"])
    if sys.platform == "win32": return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ArtSign"
    if sys.platform == "darwin": return Path.home() / "Library/Application Support/ArtSign"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "artsign"


# ---------------------------------------------------------------- records

def dearmor(text):
    body = text.strip().replace("\r\n", "\n").split("\n")
    if body[0] != "-----BEGIN PGP PUBLIC KEY BLOCK-----" or body[-1] != "-----END PGP PUBLIC KEY BLOCK-----": raise ValueError("armor")
    lines = body[1:-1]
    lines = lines[lines.index("") + 1:] if "" in lines else lines
    return base64.b64decode("".join(l for l in lines if not l.startswith("=")), validate=True)


def first_key(raw):
    """Return (fingerprint, algorithm) of a v6 primary public key packet, read without trusting any library."""
    if raw[0] != 0xC6: raise ValueError("not a public key")
    a = raw[1]
    if a < 192: n, o = a, 2
    elif a < 224: n, o = ((a - 192) << 8) + raw[2] + 192, 3
    elif a == 255: n, o = int.from_bytes(raw[2:6], "big"), 6
    else: raise ValueError("length")
    body = raw[o:o + n]
    if len(body) != n or body[0] != 6: raise ValueError("version")
    return hashlib.sha256(b"\x9b" + n.to_bytes(4, "big") + body).hexdigest(), body[5]


def read_key(text):
    if not isinstance(text, str) or len(text) > MAX_KEY or "PRIVATE" in text: raise ValueError("key")
    raw = dearmor(text)
    fpr, algo = first_key(raw)
    cert = pysequoia.Cert.from_bytes(raw)
    if algo != 30 or cert.fingerprint.lower() != fpr or cert.has_secret_keys: raise ValueError("key")
    return fpr, cert, bool(cert.is_revoked)


def read_vouch(text, find):
    """Check a signed confirmation. find(fingerprint) returns the voucher's key text or None."""
    if not isinstance(text, str) or len(text) > MAX_VOUCH: raise ValueError("vouch")
    who = re.findall(r"^Voucher: ([0-9a-f]{64})\r?$", text, re.M)
    if len(who) != 1: raise ValueError("vouch")
    key = find(who[0])
    if not key: raise LookupError("voucher unknown")
    fpr, cert, _ = read_key(key)
    res = pysequoia.verify(bytes=text.encode(), store=lambda ids: [cert])
    if len(res.valid_sigs) != 1 or fpr != who[0]: raise ValueError("signature")
    lines = bytes(res.bytes).decode().replace("\r\n", "\n").split("\n")
    def field(k):
        v = [l[len(k) + 2:] for l in lines if l.startswith(k + ": ")]
        return v[0] if len(v) == 1 else None
    to = field("Key") or ""
    if lines[0] != V1 or field("Voucher") != fpr or not FPR.fullmatch(to) or to == fpr or not field("Artist"): raise ValueError("vouch")
    return fpr, to


def read_listing(asc, find):
    """Check an artist's own entry for the directory. Returns (fingerprint, time, shown, name, about)."""
    if not isinstance(asc, str) or len(asc) > MAX_VOUCH: raise ValueError("listing")
    who = re.findall(r"^Key: ([0-9a-f]{64})\r?$", asc, re.M)
    if len(who) != 1: raise ValueError("listing")
    key = find(who[0])
    if not key: raise LookupError("artist unknown")
    fpr, cert, _ = read_key(key)
    res = pysequoia.verify(bytes=asc.encode(), store=lambda ids: [cert])
    lines = bytes(res.bytes).decode().replace("\r\n", "\n").rstrip("\n").split("\n")
    def field(k):
        v = [l[len(k) + 2:] for l in lines if l.startswith(k + ": ")]
        return v[0] if len(v) == 1 else ""
    when, shown, name, about = field("Updated"), field("Shown"), field("Artist"), field("About")
    if len(res.valid_sigs) != 1 or lines[0] != "ARTIST LISTING v1" or field("Key") != fpr or shown not in ("yes", "no") or not re.fullmatch(r"\d{10}", when): raise ValueError("listing")
    if not 0 < len(name) <= 100 or len(about) > 200 or int(when) > time.time() + 86400: raise ValueError("listing")
    return fpr, int(when), shown == "yes", name, about


def read_work(asc, preview, find):
    """Check a signed artwork statement and its small preview. Returns (id, artist fingerprint)."""
    if not isinstance(asc, str) or len(asc) > MAX_VOUCH or not isinstance(preview, bytes) or not 100 < len(preview) <= MAX_PREVIEW or preview[:3] != b"\xff\xd8\xff": raise ValueError("work")
    who = re.findall(r"^Key: ([0-9a-f]{64})\r?$", asc, re.M)
    if len(who) != 1: raise ValueError("work")
    key = find(who[0])
    if not key: raise LookupError("artist unknown")
    fpr, cert, _ = read_key(key)
    res = pysequoia.verify(bytes=asc.encode(), store=lambda ids: [cert])
    text = bytes(res.bytes).decode().replace("\r\n", "\n").rstrip("\n"); lines = text.split("\n")
    if len(res.valid_sigs) != 1 or fpr != who[0] or lines[0] != "ARTWORK SIGNATURE v2" or lines.count("Key: " + fpr) != 1: raise ValueError("signature")
    if [l for l in lines if l.startswith("Preview SHA-512: ")] != ["Preview SHA-512: " + hashlib.sha512(preview).hexdigest()]: raise ValueError("preview")
    return base64.b32encode(hashlib.sha256(text.encode()).digest()).decode().rstrip("="), fpr


class Store:
    """Every record is verified before it is saved, so a copy never passes on a forgery."""

    def __init__(self, path):
        self.lock = threading.RLock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.executescript("""PRAGMA journal_mode=WAL;
          CREATE TABLE IF NOT EXISTS keys(fpr TEXT PRIMARY KEY, revoked INT, data TEXT);
          CREATE TABLE IF NOT EXISTS vouches(frm TEXT, too TEXT, data TEXT, PRIMARY KEY(frm,too));
          CREATE INDEX IF NOT EXISTS vt ON vouches(too);
          CREATE TABLE IF NOT EXISTS pins(fpr TEXT PRIMARY KEY);
          CREATE TABLE IF NOT EXISTS follow(fpr TEXT PRIMARY KEY);
          CREATE TABLE IF NOT EXISTS listings(fpr TEXT PRIMARY KEY, at INT, shown INT, name TEXT, about TEXT, data TEXT);
          CREATE TABLE IF NOT EXISTS hidden(fpr TEXT PRIMARY KEY);
          CREATE TABLE IF NOT EXISTS works(id TEXT PRIMARY KEY, fpr TEXT, data TEXT, preview BLOB);
          CREATE INDEX IF NOT EXISTS wf ON works(fpr);""")
        self.roots = []

    def q(self, sql, *a):
        with self.lock:
            r = self.db.execute(sql, a).fetchall(); self.db.commit(); return r

    def key(self, fpr):
        r = self.q("SELECT data FROM keys WHERE fpr=?", fpr); return r[0][0] if r else None

    def full(self):
        return self.q("SELECT (SELECT coalesce(sum(length(data)),0) FROM keys)+(SELECT coalesce(sum(length(data)),0) FROM vouches)+(SELECT coalesce(sum(length(data)),0) FROM listings)")[0][0] > STORE_LIMIT

    def pinned(self, *f): return any(self.q("SELECT 1 FROM pins WHERE fpr=?", x) for x in f)
    def pin(self, fprs):
        for f in fprs: self.q("INSERT OR IGNORE INTO pins VALUES(?)", f)

    def add(self, keys=(), vouches=(), listings=(), own=False):
        """Returns how many records were new. Bad ones are skipped."""
        n, full = 0, self.full()
        for t in keys:
            try:
                fpr, _, rev = read_key(t)
                old = self.q("SELECT revoked FROM keys WHERE fpr=?", fpr)
                if old and (old[0][0] or not rev): continue      # a cancelled key stays cancelled
                if full and not (own or rev or self.pinned(fpr)): continue
                self.q("INSERT OR REPLACE INTO keys VALUES(?,?,?)", fpr, int(rev), t); n += 1
            except Exception as e: RNS.log(f"Skipped a key: {e!r}", RNS.LOG_DEBUG)
        for t in listings:
            try:
                fpr, at, shown, name, about = read_listing(t, self.key)
                old = self.q("SELECT at FROM listings WHERE fpr=?", fpr)
                if old and old[0][0] >= at or full and not (old or own or self.pinned(fpr)): continue   # the newest one counts
                self.q("INSERT OR REPLACE INTO listings VALUES(?,?,?,?,?,?)", fpr, at, int(shown), name.casefold(), about.casefold(), t); n += 1
            except Exception as e: RNS.log(f"Skipped a listing: {e!r}", RNS.LOG_DEBUG)
        for t in vouches:
            try:
                m = re.search(r"^Voucher: ([0-9a-f]{64})\r?$", t, re.M), re.search(r"^Key: ([0-9a-f]{64})\r?$", t, re.M)
                if all(m) and self.q("SELECT 1 FROM vouches WHERE frm=? AND too=?", m[0][1], m[1][1]): continue
                frm, to = read_vouch(t, self.key)
                if full and not (own or self.pinned(frm, to)): continue
                self.q("INSERT OR IGNORE INTO vouches VALUES(?,?,?)", frm, to, t); n += 1
            except Exception as e: RNS.log(f"Skipped a confirmation: {e!r}", RNS.LOG_DEBUG)
        return n

    def about(self, fprs, trusted=None, limit=60):
        """Keys of these artists, confirmations about them, and the keys of whoever confirmed them."""
        keys, vs = {}, []
        for f in fprs:
            keys[f] = self.key(f)
            rows = self.q("SELECT frm,data FROM vouches WHERE too=?", f)
            first = [r for r in rows if trusted and r[0] in trusted]
            rest = [r for r in rows if not (trusted and r[0] in trusted)]
            random.shuffle(rest)
            for frm, d in first + rest[:limit]:
                vs.append(d); keys.setdefault(frm, self.key(frm))
        ls = [x[0] for f in fprs for x in self.q("SELECT data FROM listings WHERE fpr=?", f)]
        return {"keys": [k for k in keys.values() if k], "vouches": vs, "listings": ls}

    @staticmethod
    def artist_id(text):
        """An artist ID, or the start of one, typed with or without spaces. Returns "" if it is something else."""
        t = re.sub(r"[\s:]", "", text).lower(); t = t[4:] if t.startswith("art1") else t
        return t if re.fullmatch(r"[0-9a-f]{6,64}", t) else ""

    def directory(self, text, trusted, limit=60, known_only=False):
        """Artists who chose to be listed. People you confirmed come first, then people they confirmed."""
        like = "%" + re.sub(r"([%_!])", r"!\1", text.casefold().strip()[:60]) + "%"
        rows = self.q("SELECT l.fpr,l.at FROM listings l JOIN keys k ON k.fpr=l.fpr WHERE l.shown=1 AND k.revoked=0 AND l.fpr NOT IN (SELECT fpr FROM hidden) AND (l.name LIKE ? ESCAPE '!' OR l.about LIKE ? ESCAPE '!' OR (?<>'' AND substr(l.fpr,1,length(?))=?))", like, like, *[self.artist_id(text)] * 3)
        near = {t for f in trusted for (t,) in self.q("SELECT too FROM vouches WHERE frm=?", f)}
        if known_only: rows = [x for x in rows if x[0] in trusted or x[0] in near]
        rows.sort(key=lambda x: (x[0] not in trusted, x[0] not in near, -x[1]))
        out = {"keys": {}, "vouches": [], "listings": []}
        for f, _ in rows[:limit]:
            out["listings"].append(self.q("SELECT data FROM listings WHERE fpr=?", f)[0][0]); out["keys"][f] = self.key(f)
            for frm, d in self.q("SELECT frm,data FROM vouches WHERE too=?", f):
                if frm in trusted: out["vouches"].append(d); out["keys"][frm] = self.key(frm)
        return {**out, "keys": [k for k in out["keys"].values() if k], "total": len(rows), "hidden": self.q("SELECT count(*) FROM hidden")[0][0]}

    # ---- signed artworks. Pictures from strangers are never stored: only from artists this copy follows
    def follow(self, fprs):
        for f in fprs: self.q("INSERT OR IGNORE INTO follow VALUES(?)", f)

    def follows(self, fpr):
        """Your own art, artists you confirmed, and on a website the listed artists and those they confirmed."""
        if fpr in self.roots or self.q("SELECT 1 FROM follow WHERE fpr=?", fpr): return True
        return any(self.q("SELECT 1 FROM vouches v JOIN keys k ON k.fpr=v.frm WHERE v.frm=? AND v.too=? AND k.revoked=0", x, fpr) for x in self.roots)

    def work(self, i):
        w = self.q("SELECT data,preview,fpr FROM works WHERE id=?", i); return w[0] if w else None

    def works(self): return [i + f for i, f in self.q("SELECT id,fpr FROM works ORDER BY rowid DESC LIMIT 4000")]
    def wants_work(self, x): return isinstance(x, str) and bool(WORK_ID.fullmatch(x[:52]) and FPR.fullmatch(x[52:])) and not self.work(x[:52]) and self.follows(x[52:])

    def add_work(self, asc, preview):
        try:
            i, fpr = read_work(asc, preview, self.key)
            if self.work(i): return i
            if not self.follows(fpr) or self.q("SELECT count(*) FROM works WHERE fpr=?", fpr)[0][0] >= 2000 or self.q("SELECT coalesce(sum(length(preview)+length(data)),0) FROM works")[0][0] > WORKS_LIMIT: return None
            self.q("INSERT OR IGNORE INTO works VALUES(?,?,?,?)", i, fpr, asc, preview); return i
        except Exception as e: RNS.log(f"Skipped an artwork: {e!r}", RNS.LOG_DEBUG)

    # ids used when two copies compare what they have
    def ids(self):
        return [f"K{r}{f}" for f, r in self.q("SELECT fpr,revoked FROM keys")] + [f"V{a}{b}" for a, b in self.q("SELECT frm,too FROM vouches")] + [f"L{f}{at:010d}" for f, at in self.q("SELECT fpr,at FROM listings")]

    def get(self, i):
        if i[0] == "K": r = self.q("SELECT data FROM keys WHERE fpr=? AND revoked=?", i[2:], int(i[1]))
        elif i[0] == "L": r = self.q("SELECT data FROM listings WHERE fpr=? AND at=?", i[1:65], int(i[65:]))
        else: r = self.q("SELECT data FROM vouches WHERE frm=? AND too=?", i[1:65], i[65:])
        return r[0][0] if r else None

    def wants(self, i):
        if re.fullmatch(r"K[01][0-9a-f]{64}", i):
            r = self.q("SELECT revoked FROM keys WHERE fpr=?", i[2:]); return not r or (i[1] == "1" and not r[0][0])
        if re.fullmatch(r"L[0-9a-f]{64}\d{10}", i):
            r = self.q("SELECT at FROM listings WHERE fpr=?", i[1:65]); return int(i[65:]) < time.time() + 86400 and (not r or r[0][0] < int(i[65:]))
        return bool(re.fullmatch(r"V[0-9a-f]{128}", i)) and not self.q("SELECT 1 FROM vouches WHERE frm=? AND too=?", i[1:65], i[65:])

    def pack(self, ids):
        out, size = {"keys": [], "vouches": [], "listings": []}, 0
        for i in sorted(ids):                                   # K first: everything else needs its key
            d = self.get(i)
            if not d: continue
            size += len(d)
            if size > BATCH: break
            out[{"K": "keys", "L": "listings", "V": "vouches"}[i[0]]].append(d)
        return out


def bucket(i): return hashlib.sha256(i.encode()).digest()[0] % BUCKETS
def summary(ids):
    b = [[] for _ in range(BUCKETS)]
    for i in ids: b[bucket(i)].append(i)
    return [hashlib.sha256("".join(sorted(x)).encode()).digest()[:8] if x else b"" for x in b]


# ---------------------------------------------------------------- Reticulum nodes

def connect_tcp(rns, name, host, port, temporary=False):
    """Add a connection while running. Reticulum needs its own settings type here: with a plain dict it exits the program."""
    c = ConfigObj({name: {"type": "TCPClientInterface", "enabled": "Yes", "target_host": host, "target_port": str(port), "bootstrap_only": "Yes" if temporary else "No"}})[name]
    c["name"] = name; rns._synthesize_interface(c, name)


class Nodes:
    """Starter nodes get us in. Reticulum then discovers better ones, and we remember those for next time."""

    def __init__(self, home):
        self.path = home / "nodes.json"
        try: self.learned = json.loads(self.path.read_text())
        except Exception: self.learned = {}
        own = home / "starter-nodes.txt"
        src = own if own.exists() else HERE / "starter-nodes.txt"
        self.starters = [l.split()[0] for l in src.read_text().splitlines() if l.strip() and not l.startswith("#")]

    @staticmethod
    def usable(host, port):
        if not isinstance(port, int) or not 0 < port < 65536 or not isinstance(host, str) or not re.fullmatch(r"[A-Za-z0-9.:-]{3,253}", host): return False
        if host.endswith((".onion", ".i2p", ".local")) or host == "localhost": return FAST
        try: return FAST or ipaddress.ip_address(host).is_global
        except ValueError: return "." in host

    def learn(self):
        now, changed = time.time(), False
        up = {(getattr(i, "target_ip", None), getattr(i, "target_port", None)) for i in RNS.Transport.interfaces if getattr(i, "online", False)}
        for d in RNS.Discovery.InterfaceDiscovery(discover_interfaces=False).list_discovered_interfaces(only_transport=True):
            h, p = d.get("reachable_on"), d.get("port")
            if d["type"] not in ("BackboneInterface", "TCPServerInterface") or d.get("ifac_netname") or d.get("ifac_netkey") or not self.usable(h, p): continue
            e = self.learned.setdefault(f"{h}:{p}", {"worked": 0}); e["heard"] = d["last_heard"]; changed = True
            if (h, p) in up: e["worked"] = now
        if changed:
            keep = sorted(((k, v) for k, v in self.learned.items() if max(v["heard"], v["worked"]) > now - 90 * 86400), key=lambda x: (x[1]["worked"], x[1]["heard"]), reverse=True)[:200]
            self.learned = dict(keep)
            tmp = self.path.with_suffix(".tmp"); tmp.write_text(json.dumps(self.learned)); tmp.replace(self.path)

    def choose(self):
        best = sorted(self.learned, key=lambda k: (self.learned[k]["worked"], self.learned[k]["heard"]), reverse=True)[:12]
        a = random.sample(best, min(3, len(best)))
        rest = [s for s in self.starters if s not in a]; random.shuffle(rest)
        spare = [b for b in best if b not in a]
        return a + rest[:3], rest[3:] + spare

    def write_config(self, d, listen=None, server=False):
        first, self.spare = self.choose()
        c = ["[reticulum]", "enable_transport = No", "share_instance = No", "discover_interfaces = Yes", "autoconnect_discovered_interfaces = 3"]
        if FAST: c += ["required_discovery_value = 1"]
        c += ["[logging]", f"loglevel = {os.environ.get('ARTSIGN_LOG', 3)}", "[interfaces]"]
        if listen: c += ["[[Art Sign visitors]]", "type = TCPServerInterface", "enabled = Yes", "listen_ip = 0.0.0.0", f"listen_port = {listen}"]
        if not FAST and not server: c += ["[[Local network]]", "type = AutoInterface", "enabled = Yes"]
        for n in first:
            h, p = n.rsplit(":", 1)
            c += [f"[[Start {n.replace('[', '').replace(']', '')}]]", "type = TCPClientInterface", "enabled = Yes", f"target_host = {h}", f"target_port = {p}", "bootstrap_only = Yes"]
        d.mkdir(parents=True, exist_ok=True); (d / "config").write_text("\n".join(c) + "\n")

    def rescue(self, rns):
        """Nothing connected: try the starter nodes we have not used yet."""
        if not self.spare: self.spare = self.starters[:]; random.shuffle(self.spare)
        names = {i.name for i in RNS.Transport.interfaces}
        for _ in range(min(2, len(self.spare))):
            n = self.spare.pop(0); h, p = n.rsplit(":", 1)
            if f"Start {n}" in names: continue
            try: connect_tcp(rns, f"Start {n}", h, p, temporary=True)
            except Exception as e: RNS.log(f"Could not add {n}: {e}", RNS.LOG_WARNING)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a): return None


def ask_host(address):
    """Ask an Art Sign website how to reach its copy. Returns (ip, port, node). Never contacts private addresses."""
    if not (ENTRANCE.fullmatch(address) or FAST): raise ValueError("address")
    u = urllib.parse.urlsplit(address)
    found = [x[4][0] for x in socket.getaddrinfo(u.hostname, u.port or 443, proto=socket.IPPROTO_TCP)]
    if not FAST and not all(ipaddress.ip_address(x).is_global for x in found): raise ValueError("private address")
    op = urllib.request.build_opener(NoRedirect, urllib.request.HTTPSHandler(context=TLS))
    d = json.loads(op.open(address + "/node", timeout=10).read(2000))
    if d.get("app") != "artsign" or not re.fullmatch(r"[0-9a-f]{32}", d["node"]) or not isinstance(d["port"], int) or not 0 < d["port"] < 65536: raise ValueError("answer")
    return ([x for x in found if ":" not in x] or found)[0], d["port"], d["node"]


class Mesh:
    aspect_filter = "artsign.node.v1"

    def __init__(self, home, store, web=False, entrance=None, own=None, port=None):
        """entrance: the website to connect to. own and port: set when this copy is itself a website."""
        self.entrance, self.own, self.port, self.linked, self.hosts_path = entrance, own, port, {}, home / "hosts.json"
        try: self.hosts = json.loads(self.hosts_path.read_text())
        except Exception: self.hosts = {}
        self.web, self.web_peers, self.holders, self.synced, self.published = web, set(), {}, {}, 0
        self.store, self.nodes, self.peers_path = store, Nodes(home), home / "peers.json"
        try: self.peers = json.loads(self.peers_path.read_text())
        except Exception: self.peers = {}
        self.nodes.write_config(home / "reticulum", port if web else None, web)
        self.rns = RNS.Reticulum(str(home / "reticulum"))
        idp = home / "node-identity"                            # random, not linked to any artist key
        ident = RNS.Identity.from_file(str(idp)) if idp.exists() else None
        if not ident: ident = RNS.Identity(); ident.to_file(str(idp))
        self.dest = RNS.Destination(ident, RNS.Destination.IN, RNS.Destination.SINGLE, "artsign", "node", "v1")
        for path, fn in (("/sum", self.r_sum), ("/ids", self.r_ids), ("/get", self.r_get), ("/who", self.r_who), ("/put", self.r_put), ("/works", self.r_works), ("/work", self.r_work), ("/offer", self.r_offer), ("/pwork", self.r_pwork), ("/hosts", self.r_hosts)):
            self.dest.register_request_handler(path, response_generator=self.guard(fn), allow=RNS.Destination.ALLOW_ALL)
        RNS.Transport.register_announce_handler(self)
        self.visited = float("-inf"); self.used, self.urgent, self.wake, self.last_sync, self.busy = {}, set(), threading.Event(), 0, threading.Semaphore(6)
        for t in (self.upkeep, self.syncer, self.host_keeper): threading.Thread(target=t, daemon=True).start()

    def near(self):
        """Copies we compared records with in the last 15 minutes."""
        recent = time.monotonic() - 900
        return sum(t > recent for t in self.synced.values()) or int(self.visited > recent)

    def online(self): return [i for i in RNS.Transport.interfaces if getattr(i, "online", False) and not getattr(i, "parent_interface", None) and (getattr(i, "target_ip", None) or type(i).__name__ == "AutoInterfacePeer")]

    # ---- answering other copies
    def guard(self, fn):
        def handler(path, data, request_id, link_id, remote_identity, requested_at):
            now = time.time(); self.used = {k: v for k, v in self.used.items() if v[1] > now - 3600} if len(self.used) > 500 else self.used
            c = self.used.setdefault(link_id, [0, now]); c[0] += 1
            if c[0] > 120: return None
            try: return fn(data)
            except Exception as e: RNS.log(f"Bad request {path}: {e!r}", RNS.LOG_DEBUG); return None
        return handler
    def r_sum(self, d): self.visited = time.monotonic(); return summary(self.store.ids())
    def r_ids(self, d): want = {int(x) for x in d[:BUCKETS]}; return [i for i in self.store.ids() if bucket(i) in want][:4000]
    def r_get(self, d): return self.store.pack([i for i in d[:400] if isinstance(i, str) and re.fullmatch(r"K[01][0-9a-f]{64}|L[0-9a-f]{64}\d{10}|V[0-9a-f]{128}", i)])
    def r_who(self, d): return self.store.about([f for f in d[:10] if isinstance(f, str) and FPR.fullmatch(f)], limit=10)
    def r_put(self, d): return self.store.add(d["keys"][:40], d["vouches"][:60], d.get("listings", [])[:40])

    def r_hosts(self, d): return [a for a in dict.fromkeys([self.own, self.entrance] + sorted(self.hosts, key=lambda a: -self.hosts[a]["worked"])) if a and (a == self.own or self.hosts.get(a, {}).get("worked"))][:20]
    def r_works(self, d): return self.store.works()
    def r_work(self, d):
        w = self.store.work(d) if isinstance(d, str) and WORK_ID.fullmatch(d) else None
        return {"asc": w[0], "preview": w[1], "key": self.store.key(w[2])} if w else {}
    def r_offer(self, d): return [x for x in d[:400] if self.store.wants_work(x)][:60]
    def r_pwork(self, d): return bool(self.store.add([d["key"]]) + 1 and self.store.add_work(d["asc"], d["preview"]))

    # ---- asking other copies
    def received_announce(self, destination_hash, announced_identity, app_data):
        h = destination_hash.hex()
        if h == self.dest.hash.hex(): return
        if app_data == b"web" and len(self.web_peers) < 20: self.web_peers.add(h)
        new = h not in self.peers; self.peers[h] = time.time()
        if len(self.peers) > 2000: self.peers = dict(sorted(self.peers.items(), key=lambda x: -x[1])[:1500])
        if new: self.urgent.add(h); self.wake.set()

    def connect(self, h, wait=12):
        """Open a link. A route that fails is dropped and looked up again, because nodes come and go."""
        raw, end = bytes.fromhex(h), time.monotonic() + wait
        while time.monotonic() < end:
            asked = float("-inf")
            while not (RNS.Transport.has_path(raw) and RNS.Identity.recall(raw)):
                if time.monotonic() > end: return None
                if time.monotonic() - asked > 4: asked = time.monotonic(); RNS.Transport.request_path(raw)   # the first one is lost if we were still connecting
                time.sleep(.1)
            link, part = RNS.Link(RNS.Destination(RNS.Identity.recall(raw), RNS.Destination.OUT, RNS.Destination.SINGLE, "artsign", "node", "v1")), min(end, time.monotonic() + max(4, wait / 2))
            while link.status != RNS.Link.ACTIVE and link.status != RNS.Link.CLOSED and time.monotonic() < part: time.sleep(.05)
            if link.status == RNS.Link.ACTIVE: return link
            link.teardown(); RNS.Transport.expire_path(raw)
        return None

    def ask(self, link, path, data, wait=60):
        done, box = threading.Event(), []
        r = link.request(path, data=data, response_callback=lambda x: (box.append(x.response), done.set()), failed_callback=lambda x: done.set(), timeout=wait)
        if r is False: return None
        done.wait(wait + 5)
        if not box: RNS.Transport.expire_path(link.destination.hash)
        return box[0] if box else None

    def sync(self, h):
        link = self.connect(h, 20)
        if not link: return False
        begun = time.monotonic()
        try:
            s = self.ask(link, "/sum", None)
            if not isinstance(s, list) or len(s) != BUCKETS: return False
            mine = self.store.ids(); diff = [n for n, x in enumerate(summary(mine)) if x != s[n]]; random.shuffle(diff); diff = diff[:16]
            if diff:
                theirs = self.ask(link, "/ids", diff)
                if not isinstance(theirs, list): return False
                theirs = [i for i in theirs[:4000] if isinstance(i, str)]; have = set(theirs)
                need = sorted(i for i in theirs if self.store.wants(i))
                for n in range(0, min(len(need), 400), 20):
                    r = self.ask(link, "/get", need[n:n + 20])
                    if not isinstance(r, dict): break
                    self.store.add(r.get("keys", [])[:20], r.get("vouches", [])[:20], r.get("listings", [])[:20])
                give = sorted(i for i in mine if bucket(i) in diff and i not in have and not (i[0] == "K" and "K1" + i[2:] in have))
                for n in range(0, min(len(give), 200), 20): self.ask(link, "/put", self.store.pack(give[n:n + 20]))
            self.synced[h] = begun; self.sync_works(link, h)
            for a in (self.ask(link, "/hosts", None) or [])[:20]:
                if isinstance(a, str) and len(a) <= 100 and (ENTRANCE.fullmatch(a) or FAST) and a != self.own and len(self.hosts) < 100: self.hosts.setdefault(a, {"worked": 0})
            self.last_sync = time.time(); return True
        finally: link.teardown()

    def sync_works(self, link, h):
        theirs = self.ask(link, "/works", None)
        if not isinstance(theirs, list): return
        theirs = [x for x in theirs[:4000] if isinstance(x, str)]; have = set(theirs)
        for x in have: self.holders.setdefault(x[:52], set()).add(h)
        for x in [x for x in theirs if self.store.wants_work(x)][:60]:
            w = self.ask(link, "/work", x[:52])
            if not isinstance(w, dict) or "asc" not in w: break
            self.store.add([w["key"]]); self.store.add_work(w["asc"], w["preview"])
        give = [x for x in self.store.works() if x not in have][:400]
        wanted = self.ask(link, "/offer", give) if give else []
        for x in (wanted or [])[:60]:
            w = self.store.work(x[:52]) if x in give else None
            if w and self.ask(link, "/pwork", {"asc": w[0], "preview": w[1], "key": self.store.key(w[2])}): self.holders.setdefault(x[:52], set()).add(h)

    def find_work(self, i, wait=10):
        """Look for one artwork in a few other copies. It is checked, but only kept if we follow the artist."""
        found, done = [], threading.Event()
        known = [h for h in self.holders.get(i, ()) if h in self.peers]
        rest = [h for h in sorted(self.peers, key=lambda h: -self.peers[h])[:30] if h not in known]; web = [h for h in rest if h in self.web_peers]
        peers = list(dict.fromkeys(known[:2] + random.sample(web, min(3, len(web))) + random.sample(rest, min(4, len(rest)))))[:6]
        def one(h):
            link = self.connect(h, wait - 2)
            if not link: return
            try:
                w = self.ask(link, "/work", i, wait)
                if isinstance(w, dict) and w.get("asc"):
                    self.store.add([w["key"]]); got, fpr = read_work(w["asc"], w["preview"], lambda f: self.store.key(f) or w["key"])
                    if got == i: self.store.add_work(w["asc"], w["preview"]); found.append((w["asc"], w["preview"], fpr)); done.set()
            except Exception as e: RNS.log(f"Artwork lookup: {e!r}", RNS.LOG_DEBUG)
            finally: link.teardown()
        ts = [threading.Thread(target=one, args=(h,), daemon=True) for h in peers]
        for t in ts: t.start()
        end = time.monotonic() + wait
        while not done.is_set() and any(t.is_alive() for t in ts) and time.monotonic() < end: done.wait(.1)
        return found[0] if found else None

    def who(self, fprs, wait=10):
        """Ask a few other copies about these artists. Returns how many answered."""
        got, peers = [], sorted(self.peers, key=lambda h: -self.peers[h])[:20]
        peers = random.sample(peers, min(4, len(peers)))
        def one(h):
            link = self.connect(h, wait - 2)
            if not link: return
            try:
                r = self.ask(link, "/who", fprs[:10], wait)
                if isinstance(r, dict): self.store.add(r.get("keys", [])[:120], r.get("vouches", [])[:120], r.get("listings", [])[:10]); got.append(h)
            finally: link.teardown()
        ts = [threading.Thread(target=one, args=(h,), daemon=True) for h in peers]; end = time.monotonic() + wait
        for t in ts: t.start()
        for t in ts: t.join(max(0, end - time.monotonic()))
        return len(got)

    def spread(self):
        web = [h for h in self.web_peers if h in self.peers]
        self.urgent.update(random.sample(web, min(3, len(web))) + random.sample(list(self.peers), min(4, len(self.peers)))); self.wake.set()

    # ---- background work
    def host_keeper(self):
        """Connect straight to Art Sign websites. Waiting to hear of each other over the public network is slow and can fail."""
        tried, pick = {}, []
        while True:
            try:
                good = sorted((a for a in self.hosts if a != self.entrance), key=lambda a: -self.hosts[a]["worked"])[:10]
                pick = [a for a in pick if a in self.hosts and a != self.entrance][:2]
                pick += random.sample([a for a in good if a not in pick], min(2 - len(pick), len([a for a in good if a not in pick])))
                for a in [self.entrance] + pick:
                    now = time.monotonic()
                    if not a or a == self.own: continue
                    if a in self.linked:
                        node, due = self.linked[a]
                        if now >= due: self.linked[a][1] = now + (HOST_EVERY if node in self.synced else min(HOST_EVERY, 25)); self.urgent.add(node); self.wake.set()
                        if self.synced.get(node, -1e9) > now - 3 * HOST_EVERY: self.hosts.setdefault(a, {})["worked"] = time.time()
                        elif now - tried[a] > (20 if FAST else 900): del self.linked[a]   # no luck for a while: ask its address again
                        continue
                    if now - tried.get(a, -1e9) < (3 if FAST else 60): continue
                    tried[a] = now
                    try: ip, port, node = ask_host(a)
                    except Exception as e: RNS.log(f"{a} does not answer: {e}", RNS.LOG_NOTICE); a in pick and not self.hosts[a]["worked"] and self.hosts.pop(a); continue
                    if node == self.dest.hash.hex(): self.own = a; continue
                    name = f"Website {ip} {port}"
                    if name not in {i.name for i in RNS.Transport.interfaces}:
                        connect_tcp(self.rns, name, ip, port)
                    self.linked[a] = [node, now]; self.peers[node] = time.time(); self.web_peers.add(node)
                    RNS.log(f"Connecting to {a} on port {port}", RNS.LOG_NOTICE)
                self.hosts_path.write_text(json.dumps(self.hosts))
            except Exception as e: RNS.log(f"Websites: {e!r}", RNS.LOG_WARNING)
            time.sleep(1 if FAST else 5)

    def report(self):
        n = lambda t: self.store.q(f"SELECT count(*) FROM {t}")[0][0]
        RNS.log(f"Status: {len(self.online())} Reticulum connections, {len(self.peers)} copies known, {self.near()} compared in the last 15 minutes, {n('keys')} artists, {n('works')} signed pictures", RNS.LOG_NOTICE)

    def syncer(self):
        nxt = time.monotonic() + SYNC_EVERY
        while True:
            self.wake.wait(max(.5, nxt - time.monotonic())); self.wake.clear()
            todo, self.urgent = list(self.urgent), set()
            if time.monotonic() >= nxt:
                nxt = time.monotonic() + SYNC_EVERY * random.uniform(.8, 1.2)
                if self.peers: todo.append(random.choice(sorted(self.peers, key=lambda h: -self.peers[h])[:50]))
            for h in dict.fromkeys(todo):
                try: self.sync(h)
                except Exception as e: RNS.log(f"Sync failed: {e!r}", RNS.LOG_DEBUG)

    def upkeep(self):
        announced, seen, down, tick = float('-inf'), set(), time.monotonic(), 0
        while True:
            time.sleep(1 if FAST else 5); now = time.monotonic(); tick += 1
            try:
                up = {str(i) for i in self.online()}
                if up: down = now
                elif now - down > (6 if FAST else 45): down = now; self.nodes.rescue(self.rns)
                if up and (now - announced > (ANNOUNCE_EVERY if self.near() else min(ANNOUNCE_EVERY, 1800)) or (up - seen and now - announced > (3 if FAST else 600))): announced = now; self.dest.announce(app_data=b"web" if self.web else None)
                seen = up
                if tick in (12, 24) or tick % 120 == 0: self.report()
                if tick % 12 == 0: self.nodes.learn(); self.peers_path.write_text(json.dumps(self.peers))
            except Exception as e: RNS.log(f"Upkeep: {e!r}", RNS.LOG_WARNING)


# ---------------------------------------------------------------- the page on this computer

class Web(BaseHTTPRequestHandler):
    mesh = store = page = entrance = None; last = time.monotonic(); server_version = "ArtSign"; sys_version = ""
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass

    def reply(self, code, body, kind="application/json", referrer="no-referrer"):
        b = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code); self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(b)))
        for k, v in (("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"), ("Referrer-Policy", referrer), ("Cross-Origin-Resource-Policy", "same-origin"), ("Cross-Origin-Opener-Policy", "same-origin")): self.send_header(k, v)
        self.end_headers(); self.wfile.write(b)

    def allowed(self, api):
        """Stops other websites from talking to this program, including by DNS rebinding."""
        me = f"127.0.0.1:{self.server.server_port}"
        if self.headers.get("Host") != me: return False
        if not api: return True
        return self.headers.get("X-Art-Sign") == "1" and self.headers.get("Origin", f"http://{me}") == f"http://{me}"

    def do_GET(self):
        Web.last = time.monotonic()
        if not self.allowed(self.path.startswith("/api/")): return self.reply(403, {"error": "forbidden"})
        if self.path == "/": return self.reply(200, self.page.replace(b"__ENTRANCE__", self.entrance.encode()), "text/html; charset=utf-8")
        if self.path == "/api/status": return self.reply(200, {"app": "artsign", "connected": bool(self.mesh.online()), "copies": len(self.mesh.peers), "near": self.mesh.near(), "reached": sum(t > self.mesh.published for t in self.mesh.synced.values())})
        self.reply(404, {"error": "not found"})

    def do_POST(self):
        Web.last = time.monotonic()
        try: n = int(self.headers.get("Content-Length", -1))
        except ValueError: n = -1
        if not self.allowed(True) or not 0 <= n <= 4_000_000: self.close_connection = True; return self.reply(403, {"error": "forbidden"})
        raw = self.rfile.read(n)
        try:
            if b"PRIVATE KEY" in raw: raise ValueError("private key refused")
            d = json.loads(raw)
            if self.path == "/api/publish":
                new = self.store.add(d["keys"][:200], d["vouches"][:500], d.get("listings", [])[:1], own=True)
                if new: self.mesh.published = time.monotonic(); self.mesh.spread()
                return self.reply(200, {"new": new})
            if self.path == "/api/lookup":
                f = [x for x in d["artists"][:500] if FPR.fullmatch(x)]; t = {x for x in d.get("trusted", [])[:2000] if FPR.fullmatch(x)}
                self.store.pin(f); self.store.follow(t); asked = self.mesh.who(f) if d.get("ask") else 0
                return self.reply(200, {**self.store.about(f, t), "asked": asked})
            if self.path == "/api/directory":
                i = self.store.artist_id(str(d.get("text", "")))
                if len(i) == 64 and d.get("ask") and not self.store.q("SELECT 1 FROM listings WHERE fpr=?", i): self.mesh.who([i])
                return self.reply(200, self.store.directory(str(d.get("text", "")), {x for x in d.get("trusted", [])[:2000] if FPR.fullmatch(x)}))
            if self.path == "/api/entrance":
                e = str(d["address"]).strip().lower().rstrip("/")
                if not ENTRANCE.fullmatch(e): raise ValueError("address")
                (data_dir() / "entrance.txt").write_text(e + "\n"); Web.entrance = self.mesh.entrance = e; return self.reply(200, {"address": e})
            if self.path == "/api/hide" and FPR.fullmatch(d["artist"]):
                self.store.q("INSERT OR IGNORE INTO hidden VALUES(?)", d["artist"]); return self.reply(200, {})
            if self.path == "/api/unhide": self.store.q("DELETE FROM hidden"); return self.reply(200, {})
            if self.path == "/api/publish-work":
                pic = base64.b64decode(d["preview"], validate=True); self.store.add([d["key"]], own=True)
                self.store.follow([read_work(d["asc"], pic, self.store.key)[1]]); i = self.store.add_work(d["asc"], pic)
                if i: self.mesh.spread()
                return self.reply(200, {"id": i})
            if self.path == "/api/work-status" and WORK_ID.fullmatch(d["id"]):
                ok = False
                try: ok = urllib.request.urlopen(f"{self.entrance}/r/{d['id']}", timeout=6, context=TLS if self.entrance.startswith("https") else None).status == 200
                except Exception: pass
                n = len(self.mesh.holders.get(d["id"], ()))
                if not ok: self.mesh.spread()
                return self.reply(200, {"website": ok, "copies": n})
            if self.path == "/api/work" and WORK_ID.fullmatch(d["id"]):
                t = {x for x in d.get("trusted", [])[:2000] if FPR.fullmatch(x)}
                w = self.store.work(d["id"]) or self.mesh.find_work(d["id"])
                if not w: return self.reply(200, {})
                self.store.pin([w[2]]); asked = self.mesh.who([w[2]], 6)
                return self.reply(200, {**work_json(self.store, w, t), "asked": asked})
        except Exception as e: return self.reply(400, {"error": str(e)})
        self.reply(404, {"error": "not found"})


def work_json(store, w, trusted=None):
    return {"asc": w[0], "preview": base64.b64encode(w[1]).decode(), **store.about([w[2]], trusted)}


class Entrance(Web):
    """The public side of a website: answers scanned codes, read only. It shows art only by artists it follows."""
    scan = artists = b""; looking = threading.Semaphore(4); missing = {}
    site_key = os.environ.get("TURNSTILE_SITE_KEY", "").strip(); secret = os.environ.get("TURNSTILE_SECRET", "").strip()
    verify_url = os.environ.get("ARTSIGN_TEST_VERIFY") if FAST else None
    passes, lock = {}, threading.Lock()
    PASS_TIME, PASS_USES = 15 * 60, 60                         # one check is good for this long, or this many searches

    def person(self, token):
        """Ask Cloudflare whether this token came from a person, on this website, for this page."""
        if not isinstance(token, str) or not 0 < len(token) <= 2048: return False
        data = urllib.parse.urlencode({"secret": self.secret, "response": token}).encode()
        try: r = json.load(urllib.request.urlopen(self.verify_url or "https://challenges.cloudflare.com/turnstile/v0/siteverify", data, timeout=10, context=None if self.verify_url else TLS))
        except Exception as e: RNS.log(f"Could not reach Cloudflare: {e!r}", RNS.LOG_WARNING); return False
        return r.get("success") is True and r.get("action") == "directory" and r.get("hostname") == self.headers.get("Host", "").split(":")[0]

    def do_POST(self):
        """The directory. It stays off unless both Turnstile keys are set."""
        host = self.headers.get("Host", "")
        try: n = int(self.headers.get("Content-Length", -1))
        except ValueError: n = -1
        if not 0 <= n <= 4096 or self.path not in ("/d/open", "/d/search") or not (self.site_key and self.secret) or self.headers.get("Origin") not in (f"https://{host}", f"http://{host}" if FAST else None):
            self.close_connection = True; return self.reply(403, {"error": "forbidden"})
        try: d = json.loads(self.rfile.read(n)); assert isinstance(d, dict)
        except Exception: return self.reply(400, {"error": "bad request"})
        now = time.monotonic()
        if self.path == "/d/open":
            if not self.person(d.get("token")): return self.reply(403, {"error": "check failed"})
            p = secrets.token_urlsafe(24)
            with self.lock:
                for k in [k for k, v in self.passes.items() if v[0] < now]: del self.passes[k]
                if len(self.passes) > 20000: self.passes.clear()
                self.passes[p] = [now + self.PASS_TIME, self.PASS_USES]
            return self.reply(200, {"pass": p})
        with self.lock:
            v = self.passes.get(d.get("pass")) if isinstance(d.get("pass"), str) else None
            if not v or v[0] < now or v[1] <= 0: return self.reply(403, {"error": "check again"})
            v[1] -= 1
        roots = [f for f in self.store.roots if self.store.q("SELECT 1 FROM keys WHERE fpr=? AND revoked=0", f)]
        self.reply(200, {**self.store.directory(str(d.get("text", ""))[:200], set(roots), 40, known_only=True), "hidden": 0, "roots": roots, "root_keys": [k for k in map(self.store.key, roots) if k]})

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/" or re.fullmatch(r"/q/[a-z2-7]{52}", path, re.I): return self.reply(200, self.scan, "text/html; charset=utf-8")
        if path == "/node": return self.reply(200, {"app": "artsign", "version": VERSION, "node": self.mesh.dest.hash.hex(), "port": self.mesh.port, "connections": len(self.mesh.online()), "copies": self.mesh.near()})
        if path == "/artists": return self.reply(200, self.artists, "text/html; charset=utf-8", "strict-origin")   # Cloudflare needs to see the website's name
        m = re.fullmatch(r"/r/([A-Z2-7]{52})", path)
        if not m: return self.reply(404, {"error": "not found"})
        i, now = m[1], time.monotonic(); w = self.store.work(i)
        if not w and now - self.missing.get(i, -999) > 60 and self.looking.acquire(blocking=False):
            try: self.mesh.find_work(i, 8)
            finally: self.looking.release()
            w = self.store.work(i)                             # kept only if we follow the artist
            if not w:
                if len(self.missing) > 5000: self.missing.clear()
                self.missing[i] = now
        if not w or not self.store.follows(w[2]): return self.reply(404, {"error": "not found"})
        self.reply(200, {**work_json(self.store, w, set(self.store.roots)), "roots": self.store.roots, "root_keys": [k for k in map(self.store.key, self.store.roots) if k]})


def check(nodes):
    for n in dict.fromkeys(nodes.starters + list(nodes.learned)):
        h, p = n.rsplit(":", 1)
        try: socket.create_connection((h, int(p)), 6).close(); print("reachable   ", n)
        except OSError as e: print("unreachable ", n, f"({e})")


def main():
    a = argparse.ArgumentParser(description="Art Sign companion app")
    a.add_argument("--node", action="store_true", help="run without a page, for a computer that stays on")
    a.add_argument("--check", action="store_true", help="test the starter nodes and exit")
    a.add_argument("--web", metavar="ADDRESS:PORT", help="with --node: answer scanned codes here, behind a web server")
    a.add_argument("--port", type=int, default=4242, help="with --web: the port other copies connect to (default 4242)")
    a.add_argument("--no-browser", action="store_true", help=argparse.SUPPRESS)
    o = a.parse_args(); home = data_dir(); home.mkdir(parents=True, exist_ok=True)
    if sys.platform != "win32": os.chmod(home, 0o700)
    if o.check: return check(Nodes(home))
    url, srv = f"http://127.0.0.1:{PORT}/", None
    if not o.node:
        try:                                                   # already running? just show the page
            r = urllib.request.urlopen(urllib.request.Request(url + "api/status", headers={"X-Art-Sign": "1"}), timeout=2)
            if json.load(r).get("app") == "artsign": o.no_browser or webbrowser.open(url); return
        except Exception: pass
        class Server(ThreadingHTTPServer): daemon_threads = True; allow_reuse_address = sys.platform != "win32"
        try: srv = Server(("127.0.0.1", PORT), Web)
        except OSError: srv = Server(("127.0.0.1", 0), Web)
        url = f"http://127.0.0.1:{srv.server_port}/"
    store = Store(home / "records.db")
    if o.web:
        try: store.roots = list(dict.fromkeys(m.lower() for m in re.findall(r"^([0-9a-fA-F]{64})\b", re.sub(r"(?<=[0-9a-fA-F]) (?=[0-9a-fA-F]{4}\b)", "", (home / "artists.txt").read_text()), re.M)))
        except FileNotFoundError: pass
        if not store.roots: sys.exit(f"Put your artist code in {home / 'artists.txt'} first. The website shows your art and art by artists you confirmed.")
        store.pin(store.roots)
    custom = home / "entrance.txt"; entrance = (custom if custom.exists() else HERE / "entrance.txt").read_text().strip().rstrip("/")
    if not (ENTRANCE.fullmatch(entrance) or FAST): sys.exit("entrance.txt must look like https://art.example.com")
    own = home / "address.txt"; own = own.read_text().strip().rstrip("/") if o.web and own.exists() else None
    mesh = Mesh(home, store, web=bool(o.web), entrance=entrance, own=own, port=o.port if o.web else None)
    if o.web:
        host, port = o.web.rsplit(":", 1); Entrance.mesh, Entrance.store, Entrance.scan = mesh, store, (HERE / "scan.html").read_bytes()
        on = bool(Entrance.site_key and Entrance.secret)
        if on and not re.fullmatch(r"[A-Za-z0-9_-]{10,100}", Entrance.site_key): sys.exit("TURNSTILE_SITE_KEY does not look right.")
        Entrance.artists = (HERE / "artists.html").read_bytes().replace(b"__SITE_KEY__", Entrance.site_key.encode() if on else b"")
        RNS.log("Website directory " + ("on" if on else "off: set TURNSTILE_SITE_KEY and TURNSTILE_SECRET to turn it on"), RNS.LOG_NOTICE)
        class Public(ThreadingHTTPServer): daemon_threads = True
        threading.Thread(target=Public((host, int(port)), Entrance).serve_forever, daemon=True).start()
    if srv:
        Web.entrance = entrance
        Web.mesh, Web.store, Web.page, Web.last = mesh, store, (HERE / "page.html").read_bytes(), time.monotonic()
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        if not o.no_browser: webbrowser.open(url)
    try:
        while o.node or time.monotonic() - Web.last < IDLE_EXIT: time.sleep(1)
    except KeyboardInterrupt: pass
    RNS.exit(0)


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()                          # needed by the packaged Windows app
    main()
