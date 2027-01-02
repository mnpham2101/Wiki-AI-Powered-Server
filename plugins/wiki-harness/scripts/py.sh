#!/bin/sh
# usage: py.sh <script.py> [args...]
root=$(git rev-parse --show-toplevel 2>/dev/null)
script="$(dirname "$0")/$1"
shift
export PYTHONUTF8=1   # Windows defaults to cp1252, which crashes on these documents
for p in "$root/AI-Harness/.venv/Scripts/python.exe" "$root/AI-Harness/.venv/bin/python"; do
  [ -x "$p" ] && exec "$p" "$script" "$@"
done
# Any Python 3 will do, so that a missing .venv blocks code commits and not every git command.
for p in python3 python py; do
  "$p" -c 'import sys; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1 && exec "$p" "$script" "$@"
done
echo "wiki-harness: no Python found; create AI-Harness/.venv (see AI-Harness/README.md)" >&2
exit 2
