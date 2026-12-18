#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Round-trip test for the bundled QR encoder: encode with qr.py, decode with zxing-cpp.
Usage: python test_qr.py   (needs: pip install zxing-cpp)"""
import os
import sys
import tempfile

import zxingcpp
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qr  # noqa: E402
from deck_config import URLS  # noqa: E402

CASES = ["HELLO", "https://example.com/", URLS["code"], URLS["dashboard"],
         "x" * 200]  # last one forces version >= 7 (version-info blocks)

fails = 0
with tempfile.TemporaryDirectory() as d:
    for text in CASES:
        for ecc in "LMQH":
            try:
                ver, _ = qr.render_png(text, os.path.join(d, "t.png"), ecc=ecc, scale=8, border=4)
            except ValueError:
                continue  # too long for versions 1..10 at this ECC level
            got = [r.text for r in zxingcpp.read_barcodes(Image.open(os.path.join(d, "t.png")).convert("L"))]
            ok = got == [text]
            fails += not ok
            print(f"{'ok  ' if ok else 'FAIL'} v{ver:<2} {ecc} {text[:50]!r} -> {got[:1]}")
print("OK: all QR round-trips decoded" if not fails else f"{fails} QR round-trip(s) failed")
sys.exit(1 if fails else 0)
