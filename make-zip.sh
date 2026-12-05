#!/bin/sh
# Builds dist/messenger-catchup-plugin.zip (the plugin folder only) for claude.ai › Customize › Plugins › Add › Upload plugin.
# Works from a clone with any folder name: the files are staged under a folder named messenger-catchup.
# Uses zip, or Python 3 where zip isn't installed.
set -e
root=$(cd "$(dirname "$0")" && pwd)
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/messenger-catchup" "$root/dist"
cp -R "$root/plugin/." "$tmp/messenger-catchup/"
rm -f "$root/dist/messenger-catchup-plugin.zip"
if command -v zip >/dev/null 2>&1; then
  (cd "$tmp" && zip -r -X -q "$root/dist/messenger-catchup-plugin.zip" messenger-catchup -x '*.DS_Store' '*__pycache__*')
else
  # no zip installed (CI's Playwright image has none): the same folders and files with Python's zipfile
  (cd "$tmp" && python3 - "$root/dist/messenger-catchup-plugin.zip" <<'EOF'
import os, sys, zipfile
with zipfile.ZipFile(sys.argv[1], "w", zipfile.ZIP_DEFLATED) as z:
    for d, dirs, files in os.walk("messenger-catchup"):
        dirs[:] = sorted(x for x in dirs if "__pycache__" not in x)
        z.write(d)
        for f in sorted(files):
            if not f.endswith(".DS_Store") and "__pycache__" not in f:
                z.write(os.path.join(d, f))
EOF
  )
fi
echo "built $root/dist/messenger-catchup-plugin.zip"
