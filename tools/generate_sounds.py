#!/usr/bin/env python3
"""Generate Wille's interface tones. Run from the repository root:

    python3 tools/generate_sounds.py

Output: config/quickshell/sounds/priority.wav and flash.wav, 16-bit mono.
Plain sine tones with short fades, so there are no clicks. Deterministic.
"""
from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

RATE = 44100
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "config/quickshell/sounds"


def tone(freq: float, ms: int, volume: float = 0.30) -> list[int]:
    n = int(RATE * ms / 1000)
    fade = int(RATE * 0.006)
    samples = []
    for i in range(n):
        env = min(1.0, i / fade, (n - 1 - i) / fade)
        samples.append(int(32767 * volume * env * math.sin(2 * math.pi * freq * i / RATE)))
    return samples


def silence(ms: int) -> list[int]:
    return [0] * int(RATE * ms / 1000)


def write(name: str, samples: list[int]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with wave.open(str(OUT / f"{name}.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", s) for s in samples))


if __name__ == "__main__":
    # PRIORITY: one short blip.
    write("priority", tone(1046.5, 70))
    # FLASH: three alternating pulses.
    flash: list[int] = []
    for freq in (1568.0, 1174.7, 1568.0):
        flash += tone(freq, 90, 0.34) + silence(45)
    write("flash", flash)
    print("wrote priority.wav, flash.wav")
