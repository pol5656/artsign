"""Builds the double-click app for the system it runs on. Needs: pip install -r requirements.txt pyinstaller"""
import hashlib, os, pathlib, sys
import PyInstaller.__main__
s = os.pathsep
PyInstaller.__main__.run(["artsign.py", "--name", "ArtSign", "--onefile", "--noconfirm", "--clean", "--collect-all", "RNS", "--collect-all", "pysequoia", "--copy-metadata", "rns",
                          "--add-data", f"page.html{s}.", "--add-data", f"starter-nodes.txt{s}.", "--add-data", f"scan.html{s}.", "--add-data", f"artists.html{s}.", "--add-data", f"entrance.txt{s}."] + (["--noconsole"] if sys.platform in ("win32", "darwin") else []))
for f in pathlib.Path("dist").iterdir():
    if f.is_file(): print(hashlib.sha512(f.read_bytes()).hexdigest(), f.name)
