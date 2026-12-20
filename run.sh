#!/bin/sh
# OpenDocket — free legal practice management. Zero-setup: Flask + SQLite only.
set -e
cd "$(dirname "$0")"
python3 -m venv .venv 2>/dev/null || true
.venv/bin/pip install -q -r requirements.txt
.venv/bin/python app.py
