#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regenerate the deck QR codes from the URLs in deck_config.py.
Uses the bundled offline encoder (qr.py) — no external packages, no network."""
import os
import qr
from deck_config import URLS

_HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(_HERE) if os.path.basename(_HERE) == "scripts" else _HERE
OUT = os.path.join(ROOT, "assets")
os.makedirs(OUT, exist_ok=True)
INK = (27, 27, 37)   # deck ink colour

targets = {
    "qr_code.png":      URLS["code"],
    "qr_dashboard.png": URLS["dashboard"],
}
for fname, url in targets.items():
    ver, n = qr.render_png(url, os.path.join(OUT, fname),
                           ecc="M", scale=8, border=4, dark=INK)
    print(f"{fname:18s} <- {url}  (QR v{ver}, {n}x{n} modules)")

print("\nDone. Now rerun:  python3 build_deck_v2.py   to embed the new QR codes.")
