#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Automated acceptance checks on the final deck PDF.
Usage:  python check_deck.py [path_to_pdf]   (default: ../crime_in_europe.pdf)
Exit 0 if every check passes, 1 otherwise (one 'FAIL: ...' line per problem)."""
import os
import re
import subprocess
import sys

from pypdf import PdfReader

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from deck_config import STUDENT, URLS  # noqa: E402

ROOT = os.path.dirname(HERE)
PDF = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "crime_in_europe.pdf")
CC_BY = "https://creativecommons.org/licenses/by/4.0/"

fails = []


def check(ok, msg):
    if not ok:
        fails.append(msg)


reader = PdfReader(PDF)

# --- geometry ---
check(len(reader.pages) == 11, f"page count {len(reader.pages)} != 11")
sizes = {(float(p.mediabox.width), float(p.mediabox.height)) for p in reader.pages}
check(sizes == {(1280.0, 720.0)}, f"page sizes {sizes} != {{(1280, 720)}}")

# --- text (pdftotext, whitespace normalised) ---
raw_text = subprocess.run(["pdftotext", "-enc", "UTF-8", PDF, "-"],
                          capture_output=True, text=True, check=True).stdout
text = re.sub(r"\s+", " ", raw_text)
for bad in ["PLACEHOLDER", "[ Full name ]", "[ Student ID ]", "name@email.com"]:
    check(bad not in text, f"placeholder text present: {bad!r}")
for k, v in STUDENT.items():
    check(v in text, f"student {k} {v!r} missing from text")
check("47× spread across 35" in text, "'47× spread across 35' missing (decision T1)")
check("falling for a decade" not in text, "'falling for a decade' still present (T2)")
check("Baltics highest in the EU" in text, "'Baltics highest in the EU' missing (slide 7 scope)")
check("(Italy, Spain) lowest" not in text, "'(Italy, Spain) lowest' still present (slide 7)")
check("2008–2024 — why" not in text, "cover subtitle still joined by an em-dash (slide 1)")
check("Why “is crime rising?” has no single answer." in text, "cover subtitle second line missing (slide 1)")
check("each gridline is ×10" in text and "theft is 21× larger" in text, "log-scale reading guide missing (slide 6)")
check("For policymakers and journalists" in text, "'so what' line missing (slide 10)")

# --- link annotations ---
uris = set()
for page in reader.pages:
    for a in page.get("/Annots") or []:
        action = a.get_object().get("/A")
        if action and "/URI" in action:
            uris.add(str(action["/URI"]))
expected = {URLS["code"], URLS["dashboard"], CC_BY}
check(uris == expected, f"URIs {sorted(uris)} != {sorted(expected)}")

# --- fonts embedded ---
out = subprocess.run(["pdffonts", PDF], capture_output=True, text=True, check=True).stdout
rows = out.splitlines()[2:]
check(rows, "pdffonts listed no fonts")
for row in rows:
    # columns: name type encoding emb sub uni objID gen — read emb from the right
    cols = row.split()
    emb = cols[-5]
    check(emb == "yes", f"font not embedded: {row.strip()}")

# --- QR codes decode to the right URLs (slide 4: code; 7: dashboard; 10: dashboard + code) ---
import tempfile  # noqa: E402
import zxingcpp  # noqa: E402
from PIL import Image  # noqa: E402

QR_EXPECTED = {4: {URLS["code"]}, 7: {URLS["dashboard"]}, 10: {URLS["dashboard"], URLS["code"]}}
with tempfile.TemporaryDirectory() as d:
    for page, want in QR_EXPECTED.items():
        prefix = os.path.join(d, f"p{page}")
        subprocess.run(["pdftoppm", "-r", "200", "-png", "-singlefile",
                        "-f", str(page), "-l", str(page), PDF, prefix], check=True)
        got = {r.text for r in zxingcpp.read_barcodes(Image.open(prefix + ".png").convert("L"))}
        check(got == want, f"slide {page} QR decode {sorted(got)} != {sorted(want)}")

# --- metadata ---
meta = reader.metadata or {}
for key in ("/Producer", "/Creator", "/Author"):
    check(not meta.get(key), f"metadata {key} not empty: {meta.get(key)!r}")

for f in fails:
    print("FAIL:", f)
print("OK: all checks passed" if not fails else f"{len(fails)} check(s) failed")
sys.exit(1 if fails else 0)
