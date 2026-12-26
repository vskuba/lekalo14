#!/usr/bin/env bash
# The analyzer page of a project: page.sh ROOT [--language py]
# The map is written by `lekalo14 map --html` first, when there is none yet.
set -e
export PYTHONPATH="$(cd "$(dirname "$0")/.." && pwd)${PYTHONPATH:+:$PYTHONPATH}"
exec python3 -m lekalo14_analyzer "$@"
