# -*- coding: utf-8 -*-
"""Locate the Liberation / DejaVu TTF files on Linux (Colab) or macOS (Homebrew casks)."""
import os

SEARCH_DIRS = [
    "/usr/share/fonts/truetype/liberation",
    "/usr/share/fonts/truetype/dejavu",
    os.path.expanduser("~/Library/Fonts"),
    "/Library/Fonts",
]


def find_font(filename: str) -> str:
    """Absolute path of the first `filename` found in SEARCH_DIRS."""
    for d in SEARCH_DIRS:
        p = os.path.join(d, filename)
        if os.path.isfile(p):
            return p
    raise FileNotFoundError(
        f"{filename} not found in: {', '.join(SEARCH_DIRS)}. "
        "On macOS: brew install --cask font-liberation font-dejavu")
