#!/usr/bin/env python3
"""Brings every colour of the desktop onto Wille's one palette (see docs/style.md).

Greys go to the nearest of seven steps by brightness, cyans to the accent or its light
version, the orange stays the alert. Run it after adding a colour by hand:

    tools/normalize_palette.py            # rewrite the files
    tools/normalize_palette.py --check    # list what is off the palette, change nothing
"""
from __future__ import annotations

import colorsys
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# name -> hex. Theme.qml carries the same values; tests compare them.
PALETTE = {
    "black": "#000000", "bg": "#0a0a0a", "surface": "#151515", "line": "#262627",
    "dim": "#555c63", "muted": "#969ca2", "fg": "#e8e8e8",
    "a1": "#1ec8f0", "a1hi": "#81daf1", "alert": "#ff8a1f",
}
# The light version of the same names (Theme.qml, config/waybar/palette-light.css).
LIGHT = {
    "black": "#ffffff", "bg": "#f2f2f2", "surface": "#e6e6e6", "line": "#cfcfd0",
    "dim": "#8a9096", "muted": "#5c6268", "fg": "#0a0a0a",
    "a1": "#0a7d9a", "a1hi": "#0a6a84", "alert": "#c25a00",
}
NAME_OF = {value: name for name, value in PALETTE.items()}
GREYS = ["black", "bg", "surface", "line", "dim", "muted", "fg"]
SUFFIXES = {".qml", ".css", ".theme", ".conf", ".py", ".jsonc", ".js", ".lua", ".sh"}
SKIP = {"tools/normalize_palette.py", "config/quickshell/theme/Theme.qml", "config/waybar/palette-light.css"}
HEX6 = re.compile(r"#([0-9a-fA-F]{6})(?![0-9a-fA-F])")
HYPR = re.compile(r"rgba\(([0-9a-fA-F]{6})([0-9a-fA-F]{2})\)")           # Hyprland: rgba(RRGGBBAA)
TRIPLE = re.compile(r"rgba\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,")  # CSS: rgba(r, g, b, a)
HEX8 = re.compile(r"#([0-9a-fA-F]{2})([0-9a-fA-F]{6})(?![0-9a-fA-F])")


def luma(rgb: str) -> float:
    r, g, b = (int(rgb[i:i + 2], 16) for i in (0, 2, 4))
    return 0.299 * r + 0.587 * g + 0.114 * b


LIGHT_VALUES = {value[1:] for value in LIGHT.values()}


def snap(rgb: str) -> str:
    """The palette colour (without #) that a colour belongs to; unknown hues stay as they are.
    A value of the light palette is on the palette too."""
    if rgb.lower() in LIGHT_VALUES:
        return rgb.lower()
    r, g, b = (int(rgb[i:i + 2], 16) / 255 for i in (0, 2, 4))
    hue, light, sat = colorsys.rgb_to_hls(r, g, b)
    degrees = hue * 360
    if sat < 0.18 or max(r, g, b) - min(r, g, b) < 0.12:
        y = luma(rgb)
        best = min(GREYS, key=lambda name: abs(luma(PALETTE[name][1:]) - y))
        return PALETTE[best][1:]
    if 165 <= degrees <= 215:
        return PALETTE["a1hi" if light >= 0.6 else "a1"][1:]
    if 15 <= degrees <= 40:
        return PALETTE["alert"][1:]
    return rgb.lower()


def tracked() -> list[Path]:
    names = subprocess.run(["git", "ls-files", "config", "assets"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
    return [ROOT / n for n in names if n and (ROOT / n).suffix in SUFFIXES and n not in SKIP]


def triple(match: re.Match[str]) -> str:
    r, g, b = (min(255, int(match.group(i))) for i in (1, 2, 3))
    snapped = snap(f"{r:02x}{g:02x}{b:02x}")
    return "rgba(%d, %d, %d," % tuple(int(snapped[i:i + 2], 16) for i in (0, 2, 4))


def rewrite(text: str) -> str:
    text = HYPR.sub(lambda m: "rgba(" + snap(m.group(1)) + m.group(2) + ")", text)
    text = TRIPLE.sub(triple, text)
    text = HEX8.sub(lambda m: "#" + m.group(1) + snap(m.group(2)) if m.group(1).lower() != "00" or m.group(2) != "000000" else m.group(0), text)
    return HEX6.sub(lambda m: "#" + snap(m.group(1)), text)


def main() -> int:
    check = "--check" in sys.argv
    off = 0
    for path in tracked():
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        new = rewrite(text)
        if new != text:
            off += 1
            print(("off the palette: " if check else "rewritten: ") + str(path.relative_to(ROOT)))
            if not check:
                path.write_text(new, encoding="utf-8")
    return 1 if check and off else 0


if __name__ == "__main__":
    sys.exit(main())
