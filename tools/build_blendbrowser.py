# Build the BlendBrowser add-on zip from blendbrowser/__init__.py.
# Usage: python tools/build_blendbrowser.py [out_dir]   (plain Python, no Blender needed; default: addon/)
import os, re, sys, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "blendbrowser", "__init__.py")
code = open(SRC, encoding="utf-8").read()
ver = ".".join(re.search(r"^VERSION = \((\d+), (\d+), (\d+)\)", code, re.M).groups())

MANIFEST = '''schema_version = "1.0.0"

id = "blendbrowser"
version = "%s"
name = "BlendBrowser"
tagline = "A real web browser inside Blender: docs, forums and YouTube tutorials"
maintainer = "monkibizniz"
website = "https://superhivemarket.com/creators/monkibizniz"
type = "add-on"
tags = ["User Interface"]
blender_version_min = "4.2.0"
license = ["SPDX:GPL-3.0-or-later"]
platforms = ["windows-x64", "windows-arm64"]

[permissions]
network = "Shows web pages in a real browser (Chrome or Edge on this computer) inside a Blender area"
files = "Keeps the browser's own profile in Blender's settings folder, separate from your everyday browser"
''' % ver

out_dir = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "addon")
os.makedirs(out_dir, exist_ok=True)
out = os.path.join(out_dir, "blendbrowser_%s.zip" % ver)
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr("blendbrowser/blender_manifest.toml", MANIFEST)
    z.writestr("blendbrowser/__init__.py", code)
    z.write(os.path.join(ROOT, "LICENSE"), "blendbrowser/LICENSE.txt")   # the full GPL-3.0 text
print(out)
