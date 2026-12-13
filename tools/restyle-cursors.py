#!/usr/bin/env python3
"""Turn an existing Xcursor theme into the Wille palette with sharp, bevelled shapes.

    python3 tools/restyle-cursors.py SOURCE_THEME_DIR [OUTPUT_DIR]

SOURCE_THEME_DIR is a built theme (the folder that holds `cursors/`), for example
NieR-Cursors by Beinsezii (MIT licence, https://github.com/Beinsezii/NieR-Cursors), as
unpacked from its release archive or installed in ~/.icons or /usr/share/icons. The
default output is assets/cursors/Wille-Angular.

What it does to every cursor and every animation frame:
  1. Colours: dark pixels become near-black (#0a0a0a), light pixels white (#e8e8e8) and
     the tones in between cyan (#1ec8f0).
  2. Shapes: each colour area is traced and replaced by a polygon with straight sides,
     so circles become many-sided figures and rounded corners become bevels. Nothing is
     left round.
  3. A thin white outline is put around the whole silhouette so the cursor stays visible
     on dark windows.
The links between cursor names (symlinks) are written to `aliases`, which install.sh
turns back into links.

The original licence must stay with the files: pass --notice FILE (the theme's LICENSE)
and it is copied next to the result as NOTICE-<theme name>. Needs Pillow, numpy and
OpenCV (python-pillow, python-numpy, python-opencv).
"""
import argparse
import os
import shutil
import struct
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

INK = (10, 10, 10, 255)
PAPER = (232, 232, 232, 255)
CYAN = (30, 200, 240, 255)
SIZES = (24, 32, 48, 64, 96)
SUPER = 6
DARK_BELOW = 0.36          # luminance limits between ink, cyan and white
LIGHT_ABOVE = 0.64
HALO = 0.9                 # outline width, in units of 1/32 of the cursor
MIN_AREA = 5.0             # smaller pieces (at 128 px) are dust
CHUNK_IMAGE = 0xFFFD0002


# ── Xcursor files ────────────────────────────────────────────────────────

def read_xcursor(path):
    """Every image of a cursor file: dicts with size, hotspot, delay and an RGBA image."""
    with open(path, "rb") as handle:
        data = handle.read()
    magic, header, _version, count = struct.unpack("<4sIII", data[:16])
    if magic != b"Xcur":
        raise ValueError("not an Xcursor file")
    frames = []
    for i in range(count):
        kind, nominal, offset = struct.unpack("<III", data[header + 12 * i:header + 12 * i + 12])
        if kind != CHUNK_IMAGE:
            continue
        _h, _k, _s, _v, width, height, xhot, yhot, delay = struct.unpack("<9I", data[offset:offset + 36])
        raw = np.frombuffer(data[offset + 36:offset + 36 + 4 * width * height], dtype="<u4")
        a = (raw >> 24) & 255
        r, g, b = (raw >> 16) & 255, (raw >> 8) & 255, raw & 255
        scale = np.where(a > 0, 255.0 / np.maximum(a, 1), 0)          # un-premultiply
        rgba = np.stack([np.minimum(r * scale, 255), np.minimum(g * scale, 255),
                         np.minimum(b * scale, 255), a], axis=-1).astype(np.uint8)
        frames.append({"size": nominal, "w": width, "h": height, "xhot": xhot, "yhot": yhot,
                       "delay": delay, "img": rgba.reshape(height, width, 4)})
    return frames


def write_xcursor(path, images):
    """images: [(size, xhot, yhot, delay, PIL RGBA image)], written in the given order."""
    out = bytearray(struct.pack("<4sIII", b"Xcur", 16, 0x10000, len(images)))
    offset = 16 + 12 * len(images)
    chunks = bytearray()
    for size, xhot, yhot, delay, img in images:
        out += struct.pack("<III", CHUNK_IMAGE, size, offset + len(chunks))
        chunks += struct.pack("<9I", 36, CHUNK_IMAGE, size, 1, img.width, img.height, xhot, yhot, delay)
        raw = img.tobytes()
        for i in range(0, len(raw), 4):
            r, g, b, a = raw[i:i + 4]
            chunks += struct.pack("<I", (a << 24) | ((r * a // 255) << 16) | ((g * a // 255) << 8) | (b * a // 255))
    with open(path, "wb") as f:
        f.write(out + chunks)


# ── Colours and shapes ───────────────────────────────────────────────────

def classify(rgba):
    """0 = nothing, 1 = ink, 2 = cyan, 3 = white, from the brightness of each pixel."""
    alpha = rgba[..., 3] >= 128
    lum = (0.299 * rgba[..., 0] + 0.587 * rgba[..., 1] + 0.114 * rgba[..., 2]) / 255.0
    labels = np.zeros(lum.shape, np.uint8)
    labels[alpha] = 2
    labels[alpha & (lum < DARK_BELOW)] = 1
    labels[alpha & (lum > LIGHT_ABOVE)] = 3
    # The soft edge between a dark and a light area is "in between" for a pixel or two:
    # that is not a cyan area. Keep cyan only where it is a real surface.
    cyan = (labels == 2).astype(np.uint8)
    keep = cv2.morphologyEx(cyan, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    stray = (cyan == 1) & (keep == 0)
    labels[stray] = np.where(lum[stray] < 0.5, 1, 3)
    return labels


def polygons(mask, base, fine=1.0):
    """Straight-sided outlines (outer, holes) of a binary mask, in units of the base size."""
    mask = cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    found, hierarchy = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    outers, holes = [], []
    if hierarchy is None:
        return outers, holes
    k = 128.0 / base
    for contour, info in zip(found, hierarchy[0]):
        area = abs(cv2.contourArea(contour)) * k * k
        if area < MIN_AREA:
            continue
        perimeter = cv2.arcLength(contour, True)
        # Coarser for big round shapes (a circle becomes an octagon), finer for small parts.
        epsilon = max(1.0 / k, 0.016 * fine * perimeter)
        approx = cv2.approxPolyDP(contour, epsilon, True)[:, 0, :].astype(float)
        if len(approx) < 3:
            continue
        points = [(x / base, y / base) for x, y in approx]
        (holes if info[3] >= 0 else outers).append(points)
    return outers, holes


def build(frame):
    """The shapes of one frame, as polygons in 0..1 coordinates: silhouette, cyan, ink."""
    base = frame["w"]
    labels = classify(frame["img"])
    shape = {}
    shape["body"] = polygons(labels > 0, base)
    shape["cyan"] = polygons(labels == 2, base)
    shape["ink"] = polygons(labels == 1, base, fine=0.6)   # thin outlines keep their detail
    return shape


def render(shape, size):
    big = size * SUPER

    def draw(layer, color, parts):
        outers, holes = parts
        d = ImageDraw.Draw(layer)
        for pts in outers:
            d.polygon([(x * big, y * big) for x, y in pts], fill=color)
        for pts in holes:
            d.polygon([(x * big, y * big) for x, y in pts], fill=(0, 0, 0, 0))

    body = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw(body, PAPER, shape["body"])
    halo_px = max(1, round(HALO * big / 32))
    grown = body.getchannel("A").filter(ImageFilter.MaxFilter(2 * halo_px + 1))
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    img.paste(Image.new("RGBA", (big, big), PAPER), mask=grown)
    for color, key in ((CYAN, "cyan"), (INK, "ink")):
        layer = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        draw(layer, color, shape[key])
        img.alpha_composite(layer)
    # Between the white outline and the ink there is the traced silhouette in white.
    img = Image.alpha_composite(img, Image.new("RGBA", (big, big), (0, 0, 0, 0)))
    return img.resize((size, size), Image.LANCZOS)


def restyle(frames):
    """All frames of one cursor, restyled at every output size."""
    biggest = max(f["size"] for f in frames)
    base_frames = [f for f in frames if f["size"] == biggest]
    out = []
    shapes = [build(f) for f in base_frames]
    for size in SIZES:
        for frame, shape in zip(base_frames, shapes):
            xhot = round(frame["xhot"] * size / frame["w"])
            yhot = round(frame["yhot"] * size / frame["h"])
            out.append((size, min(xhot, size - 1), min(yhot, size - 1), frame["delay"] or 50,
                        render(shape, size)))
    return out


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source")
    parser.add_argument("output", nargs="?", default=os.path.join(here, "..", "assets", "cursors", "Wille-Angular"))
    parser.add_argument("--notice", help="the source theme's licence file, copied to NOTICE-<name>")
    parser.add_argument("--name", default=None, help="name of the source theme, for the notice file")
    args = parser.parse_args()

    cursors = os.path.join(args.source, "cursors")
    if not os.path.isdir(cursors):
        sys.exit(f"{cursors} is not a folder: give the theme folder that contains cursors/")
    out_cursors = os.path.join(args.output, "cursors")
    shutil.rmtree(out_cursors, ignore_errors=True)
    os.makedirs(out_cursors)

    aliases, done, failed = {}, 0, []
    for name in sorted(os.listdir(cursors)):
        path = os.path.join(cursors, name)
        if os.path.islink(path):
            target = os.path.basename(os.readlink(path))
            if target != name:
                aliases[name] = target
            continue
        try:
            images = restyle(read_xcursor(path))
        except Exception as error:      # a file that is not a cursor is skipped, not fatal
            failed.append(f"{name}: {error}")
            continue
        write_xcursor(os.path.join(out_cursors, name), images)
        done += 1
    for name, target in list(aliases.items()):
        if not os.path.exists(os.path.join(out_cursors, target)):
            del aliases[name]
    with open(os.path.join(args.output, "aliases"), "w") as f:
        for name in sorted(aliases):
            f.write(f"{name} {aliases[name]}\n")
    with open(os.path.join(args.output, "index.theme"), "w") as f:
        f.write("[Icon Theme]\nName=Wille-Angular\nComment=Sharp, bevelled cursors for Wille\n")
    if args.notice:
        label = args.name or os.path.basename(os.path.normpath(args.source))
        shutil.copyfile(args.notice, os.path.join(args.output, f"NOTICE-{label}"))
    print(f"{done} cursors restyled, {len(aliases)} aliases, {len(failed)} skipped -> {os.path.normpath(args.output)}")
    for line in failed:
        print("  skipped", line)


if __name__ == "__main__":
    main()
