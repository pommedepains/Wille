#!/usr/bin/env python3
"""Cuts a rectangle out of a screenshot (used by wille-shot.sh).

    shot_crop.py SOURCE OUTPUT X Y WIDTH HEIGHT [--ocr]

The rectangle is in the pixels of SOURCE and is clipped to it. With --ocr the cut is also made
easier to read for a text recognizer: grey, twice as large, contrast stretched.
Exit codes: 0 done, 1 nothing to cut, 2 bad arguments.
"""
from __future__ import annotations

import sys

from PIL import Image, ImageOps


def main(argv: list[str]) -> int:
    args = [a for a in argv[1:] if a != "--ocr"]
    ocr = "--ocr" in argv[1:]
    if len(args) != 6:
        print(__doc__, file=sys.stderr)
        return 2
    source, output = args[0], args[1]
    try:
        x, y, w, h = (int(v) for v in args[2:])
    except ValueError:
        print("shot_crop: the rectangle must be four whole numbers", file=sys.stderr)
        return 2
    try:
        with Image.open(source) as picture:
            picture.load()
            x0, y0 = max(0, x), max(0, y)
            x1, y1 = min(picture.width, x + w), min(picture.height, y + h)
            if x1 - x0 < 1 or y1 - y0 < 1:
                print("shot_crop: the rectangle is outside the picture", file=sys.stderr)
                return 1
            piece = picture.convert("RGB").crop((x0, y0, x1, y1))
    except OSError as error:
        print(f"shot_crop: {error}", file=sys.stderr)
        return 1
    if ocr:
        piece = ImageOps.autocontrast(ImageOps.grayscale(piece))
        piece = piece.resize((piece.width * 2, piece.height * 2), Image.LANCZOS)
        # Light text on a dark ground reads worse than the opposite: turn it round.
        if piece.resize((1, 1), Image.BOX).getpixel((0, 0)) < 110:
            piece = ImageOps.invert(piece)
    piece.save(output, "PNG")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
