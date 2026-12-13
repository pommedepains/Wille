#!/usr/bin/env python3
"""Draw the Wille-Angular cursor theme: sharp corners, bevelled edges, no curves.

    python3 tools/make-cursors.py [OUTPUT_DIR]

The default output is assets/cursors/Wille-Angular. Only the cursors that have a shape of
their own are written; `aliases` lists the other names (one "name target" per line) and
the installer links them. Needs Pillow. The generated files are committed, so this is
only for changing the shapes.

Colours: near-black fill, white outline, one cyan bevel face (the Wille palette).
Every shape is drawn on a 32-unit grid and written at 24, 32, 48 and 64 pixels.
"""
import math
import os
import struct
import sys

from PIL import Image, ImageDraw, ImageFilter

INK = (10, 10, 10, 255)
PAPER = (232, 232, 232, 255)
CYAN = (30, 200, 240, 255)
SIZES = (24, 32, 48, 64)
SUPER = 8          # supersampling, for clean edges on the diagonals
GRID = 32.0


def rotate(points, degrees, centre=(16.0, 16.0)):
    a = math.radians(degrees)
    c, s = math.cos(a), math.sin(a)
    out = []
    for x, y in points:
        dx, dy = x - centre[0], y - centre[1]
        out.append((centre[0] + dx * c - dy * s, centre[1] + dx * s + dy * c))
    return out


def rect(x0, y0, x1, y1, cut=0.0):
    """A rectangle with its four corners chamfered by `cut`."""
    if cut <= 0:
        return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    return [(x0 + cut, y0), (x1 - cut, y0), (x1, y0 + cut), (x1, y1 - cut),
            (x1 - cut, y1), (x0 + cut, y1), (x0, y1 - cut), (x0, y0 + cut)]


def octagon(cx, cy, r):
    k = r * 0.4142
    return [(cx - k, cy - r), (cx + k, cy - r), (cx + r, cy - k), (cx + r, cy + k),
            (cx + k, cy + r), (cx - k, cy + r), (cx - r, cy + k), (cx - r, cy - k)]


class Shape:
    """Ink polygons with a white outline, plus optional cyan faces on top.

    Bodies, holes and bars are painted in the order they were added, so a hole only
    cuts what came before it.
    """

    def __init__(self, hotspot):
        self.hot = hotspot
        self.steps = []      # ("body" | "hole", points) or ("bar", points, width)
        self.faces = []      # polygons filled with cyan

    @property
    def bodies(self):
        return [step for step in self.steps if step[0] == "body"]

    def body(self, pts):
        self.steps.append(("body", pts))
        return self

    def hole(self, pts):
        self.steps.append(("hole", pts))
        return self

    def bar(self, pts, width):
        self.steps.append(("bar", pts, width))
        return self

    def face(self, pts):
        self.faces.append(pts)
        return self

    def render(self, size):
        big = int(size * SUPER)
        k = big / GRID
        outline = max(1, round(1.4 * k))

        def scaled(pts):
            return [(x * k, y * k) for x, y in pts]

        mask = Image.new("L", (big, big), 0)
        md = ImageDraw.Draw(mask)
        for step in self.steps:
            if step[0] == "body":
                md.polygon(scaled(step[1]), fill=255)
            elif step[0] == "hole":
                md.polygon(scaled(step[1]), fill=0)
            else:
                md.line(scaled(step[1]), fill=255, width=max(1, round(step[2] * k)), joint="curve")

        # The outline is the shape grown by a square step, so corners stay sharp.
        grown = mask.filter(ImageFilter.MaxFilter(2 * outline + 1))
        img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        img.paste(Image.new("RGBA", (big, big), PAPER), mask=grown)
        img.paste(Image.new("RGBA", (big, big), INK), mask=mask)
        fd = ImageDraw.Draw(img)
        for pts in self.faces:
            fd.polygon(scaled(pts), fill=CYAN)
        return img.resize((size, size), Image.LANCZOS)

    def hotspot(self, size):
        return round(self.hot[0] * size / GRID), round(self.hot[1] * size / GRID)


# ── The shapes ───────────────────────────────────────────────────────────

def arrow(scale=1.0, dx=0.0, dy=0.0):
    def t(pts):
        return [(x * scale + dx, y * scale + dy) for x, y in pts]
    s = Shape((2.5 * scale + dx, 2.0 * scale + dy))
    s.body(t([(2.5, 2), (2.5, 25), (8, 19.5), (12, 28.5), (16, 26.5), (12, 18), (20, 18)]))
    s.face(t([(3.8, 5.4), (3.8, 21.6), (8.2, 17.2), (8.2, 10.2)]))
    return s


def hand():
    s = Shape((13, 2.5))
    s.body([(10, 5), (12, 2.5), (14, 2.5), (16, 5), (16, 12), (19, 11), (21, 12.5), (24, 12.5),
            (26.5, 15), (26.5, 22), (22.5, 28.5), (11.5, 28.5), (6.5, 21.5), (6.5, 18),
            (8.5, 16), (10, 18)])
    s.face([(11.2, 6), (12.4, 4.4), (13.6, 4.4), (14.8, 6), (14.8, 19), (11.2, 19)])
    return s


def fist(open_top):
    s = Shape((16, 14))
    if open_top:
        s.body([(7, 14), (9, 10), (11.5, 10), (12.5, 8), (15, 8), (16, 9), (18, 8), (20.5, 8),
                (21.5, 10), (24, 10), (26, 13), (26, 22), (22, 28), (11, 28), (6, 22)])
    else:
        s.body([(7, 15), (9, 13), (24, 13), (26, 15), (26, 22), (22, 28), (11, 28), (6, 22)])
    s.face([(8.4, 17), (13, 17), (13, 24), (9.4, 22)])
    return s


def ibeam():
    s = Shape((16, 16))
    s.body(rect(9, 2.5, 23, 6, 1.0))
    s.body(rect(14, 5, 18, 27))
    s.body(rect(9, 26, 23, 29.5, 1.0))
    s.face([(14.8, 7.5), (16.4, 7.5), (16.4, 24.5), (14.8, 24.5)])
    return s


def crosshair():
    s = Shape((16, 16))
    s.body([(2.5, 14.8), (12, 14.8), (12, 17.2), (2.5, 17.2)])
    s.body([(20, 14.8), (29.5, 14.8), (29.5, 17.2), (20, 17.2)])
    s.body([(14.8, 2.5), (17.2, 2.5), (17.2, 12), (14.8, 12)])
    s.body([(14.8, 20), (17.2, 20), (17.2, 29.5), (14.8, 29.5)])
    s.body([(16, 13), (19, 16), (16, 19), (13, 16)])
    s.face([(16, 14.4), (17.6, 16), (16, 17.6), (14.4, 16)])
    return s


def hourglass(scale=1.0, dx=0.0, dy=0.0, hot=(16, 16)):
    def t(pts):
        return [(x * scale + dx, y * scale + dy) for x, y in pts]
    s = Shape(hot)
    s.body(t([(8, 3), (24, 3), (24, 5), (17.2, 15), (17.2, 17), (24, 27), (24, 29),
              (8, 29), (8, 27), (14.8, 17), (14.8, 15), (8, 5)]))
    s.face(t([(11.5, 24.5), (20.5, 24.5), (17.5, 20), (14.5, 20)]))
    return s


def progress():
    s = arrow(0.82)
    mini = hourglass(0.42, 17.5, 16.5)
    s.steps += mini.steps
    s.faces += mini.faces
    return s


def question():
    s = arrow(0.82)
    s.bar([(19, 18.5), (23, 18.5), (25.5, 21), (25.5, 23), (22.5, 25.5), (22.5, 27)], 2.2)
    s.body(rect(21.4, 28.2, 23.8, 30.6))
    return s


def forbidden():
    s = Shape((16, 16))
    s.body(octagon(16, 16, 13))
    s.hole(octagon(16, 16, 9.2))
    s.body(rotate(rect(14.4, 5, 17.6, 27), -45))
    s.face(rotate(rect(15.2, 6.5, 16.8, 25.5), -45))
    return s


def move():
    s = Shape((16, 16))
    s.body([(16, 2), (21, 8), (17.2, 8), (17.2, 14.8), (24, 14.8), (24, 11), (30, 16), (24, 21),
            (24, 17.2), (17.2, 17.2), (17.2, 24), (21, 24), (16, 30), (11, 24), (14.8, 24),
            (14.8, 17.2), (8, 17.2), (8, 21), (2, 16), (8, 11), (8, 14.8), (14.8, 14.8),
            (14.8, 8), (11, 8)])
    s.face([(16, 5.2), (18.6, 8.2), (16, 8.2)])
    return s


def double_arrow(degrees):
    pts = [(2, 16), (9.5, 8.5), (9.5, 14.4), (22.5, 14.4), (22.5, 8.5), (30, 16),
           (22.5, 23.5), (22.5, 17.6), (9.5, 17.6), (9.5, 23.5)]
    face = [(4.8, 16), (9, 11.8), (9, 20.2)]
    s = Shape((16, 16))
    s.body(rotate(pts, degrees))
    s.face(rotate(face, degrees))
    return s


def split(degrees):
    """Column / row resize: a double arrow with a bar across the middle."""
    s = double_arrow(degrees)
    s.body(rotate(rect(14.6, 6, 17.4, 26), degrees))
    return s


SHAPES = {
    "left_ptr": arrow,
    "pointer": hand,
    "text": ibeam,
    "crosshair": crosshair,
    "wait": hourglass,
    "progress": progress,
    "help": question,
    "not-allowed": forbidden,
    "move": move,
    "grab": lambda: fist(True),
    "grabbing": lambda: fist(False),
    "ew-resize": lambda: double_arrow(0),
    "ns-resize": lambda: double_arrow(90),
    "nesw-resize": lambda: double_arrow(-45),
    "nwse-resize": lambda: double_arrow(45),
    "col-resize": lambda: split(0),
    "row-resize": lambda: split(90),
}

# Other names that point at one of the shapes above (CSS names, then the old X11 names).
ALIASES = {
    "default": "left_ptr", "arrow": "left_ptr", "top_left_arrow": "left_ptr",
    "context-menu": "left_ptr", "alias": "left_ptr", "copy": "left_ptr",
    "dnd-ask": "left_ptr", "dnd-copy": "left_ptr", "dnd-link": "left_ptr",
    "dnd-move": "left_ptr", "dnd-none": "not-allowed", "zoom-in": "crosshair",
    "zoom-out": "crosshair",
    "hand": "pointer", "hand1": "pointer", "hand2": "pointer",
    "xterm": "text", "ibeam": "text", "vertical-text": "text",
    "cross": "crosshair", "tcross": "crosshair", "cell": "crosshair",
    "watch": "wait", "left_ptr_watch": "progress", "half-busy": "progress",
    "question_arrow": "help", "whats_this": "help",
    "crossed_circle": "not-allowed", "no-drop": "not-allowed", "forbidden": "not-allowed",
    "fleur": "move", "all-scroll": "move", "size_all": "move", "grabbing_hand": "grabbing",
    "openhand": "grab", "closedhand": "grabbing", "dnd_no_drop": "not-allowed",
    "e-resize": "ew-resize", "w-resize": "ew-resize", "sb_h_double_arrow": "ew-resize",
    "h_double_arrow": "ew-resize", "size_hor": "ew-resize", "left_side": "ew-resize",
    "right_side": "ew-resize", "double_arrow": "ns-resize",
    "n-resize": "ns-resize", "s-resize": "ns-resize", "sb_v_double_arrow": "ns-resize",
    "v_double_arrow": "ns-resize", "size_ver": "ns-resize", "top_side": "ns-resize",
    "bottom_side": "ns-resize",
    "ne-resize": "nesw-resize", "sw-resize": "nesw-resize", "size_bdiag": "nesw-resize",
    "top_right_corner": "nesw-resize", "bottom_left_corner": "nesw-resize",
    "nw-resize": "nwse-resize", "se-resize": "nwse-resize", "size_fdiag": "nwse-resize",
    "top_left_corner": "nwse-resize", "bottom_right_corner": "nwse-resize",
    "split_h": "col-resize", "split_v": "row-resize",
    "sb_left_arrow": "ew-resize", "sb_right_arrow": "ew-resize",
    "sb_up_arrow": "ns-resize", "sb_down_arrow": "ns-resize",
}


def xcursor(shape):
    """The Xcursor file for a shape: one image per size, premultiplied ARGB, little endian."""
    images = []
    for size in SIZES:
        img = shape.render(size)
        hx, hy = shape.hotspot(size)
        pixels = bytearray()
        raw = img.tobytes()
        for i in range(0, len(raw), 4):
            r, g, b, a = raw[i:i + 4]
            pixels += struct.pack("<I", (a << 24) | ((r * a // 255) << 16)
                                  | ((g * a // 255) << 8) | (b * a // 255))
        images.append((size, hx, hy, bytes(pixels)))
    header_size = 16
    toc_size = 12 * len(images)
    offset = header_size + toc_size
    out = bytearray(struct.pack("<4sIII", b"Xcur", header_size, 0x10000, len(images)))
    chunks = bytearray()
    for size, hx, hy, pixels in images:
        out += struct.pack("<III", 0xFFFD0002, size, offset + len(chunks))
        chunks += struct.pack("<IIIIIIIII", 36, 0xFFFD0002, size, 1, size, size, hx, hy, 50)
        chunks += pixels
    return bytes(out + chunks)


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "..", "assets", "cursors", "Wille-Angular")
    cursors = os.path.join(out, "cursors")
    os.makedirs(cursors, exist_ok=True)
    for name, build in SHAPES.items():
        with open(os.path.join(cursors, name), "wb") as f:
            f.write(xcursor(build()))
    with open(os.path.join(out, "aliases"), "w") as f:
        for name in sorted(ALIASES):
            f.write(f"{name} {ALIASES[name]}\n")
    with open(os.path.join(out, "index.theme"), "w") as f:
        f.write("[Icon Theme]\nName=Wille-Angular\nComment=Sharp, bevelled cursors for Wille\n")
    # A picture of every shape, for the docs and a quick look.
    sheet = Image.new("RGBA", (len(SHAPES) * 72, 80), (40, 40, 44, 255))
    for i, (name, build) in enumerate(SHAPES.items()):
        sheet.alpha_composite(build().render(64), (i * 72 + 4, 8))
    sheet.save(os.path.join(out, "preview.png"))
    print(f"{len(SHAPES)} shapes, {len(ALIASES)} aliases -> {os.path.normpath(out)}")


if __name__ == "__main__":
    main()
