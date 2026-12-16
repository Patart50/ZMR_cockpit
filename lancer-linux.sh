#!/bin/sh
# Lance zmr-cockpit (Linux, macOS, WSL). Le navigateur s'ouvre sur http://127.0.0.1:8075/
cd "$(dirname "$0")" || exit 1
exec python3 zmr_cockpit.py "$@"
