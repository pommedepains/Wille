#!/usr/bin/env python3
"""Speaking, listening, the wake word and the free voices (piper) of the assistant.
"""

from __future__ import annotations

import array
import contextlib
import hashlib
import json
import os
import re
import select
import shlex
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import wave

from assistant_base import AssistantError, HERE, SELF, config, run, runtime_dir, tool_available, voices_dir, write_private

def whisper_model() -> str:
    override = os.environ.get("WILLE_WHISPER_MODEL")
    if override:
        return override
    folder = voices_dir()
    with contextlib.suppress(OSError):
        names = sorted(n for n in os.listdir(folder) if n.startswith("ggml-") and n.endswith(".bin"))
        if names:
            return os.path.join(folder, names[0])
    return ""


def whisper_program() -> str:
    return os.environ.get("WILLE_WHISPER") or next(
        (p for p in ("whisper-cli", "whisper-cpp", "whisper.cpp") if shutil.which(p)), "")


def piper_voice() -> str:
    folder = voices_dir()
    lang = (os.environ.get("LANG") or "en")[:2]
    with contextlib.suppress(OSError):
        names = sorted(n for n in os.listdir(folder) if n.endswith(".onnx"))
        preferred = [n for n in names if n.startswith(lang)]
        if preferred or names:
            return os.path.join(folder, (preferred or names)[0])
    return ""


def piper_program() -> str:
    """The AUR package of the newer piper installs its program as piper-tts (the name piper belongs
    to another package of the official repositories), so both names are looked for."""
    return next((p for p in ("piper", "piper-tts") if tool_available(p)), "")


def speaker() -> str:
    if os.environ.get("WILLE_AI_SPEAKER"):
        return "custom"
    if piper_program() and piper_voice():
        return "piper"
    for name in ("espeak-ng", "spd-say"):
        if tool_available(name):
            return name
    return ""


# ── Voice out ────────────────────────────────────────────────────────────────────────────────


def speech_pid_file() -> str:
    return os.path.join(runtime_dir(), "speech.pid")


def stop_speaking() -> None:
    with contextlib.suppress(OSError, ValueError):
        with open(speech_pid_file(), encoding="utf-8") as handle:
            pid = int(handle.read().strip())
        os.killpg(pid, signal.SIGTERM)
    with contextlib.suppress(OSError):
        os.unlink(speech_pid_file())


def speak(text: str) -> int:
    stop_speaking()
    text = re.sub(r"\s+", " ", text).strip()[:800]
    if not text:
        return 0
    engine = speaker()
    lang = (os.environ.get("LANG") or "en")[:2] or "en"
    if engine == "custom":
        argv = shlex.split(os.environ["WILLE_AI_SPEAKER"]) + [text]
    elif engine == "piper":
        voice = piper_voice()
        rate = 22050
        with contextlib.suppress(OSError, ValueError, KeyError):
            with open(voice + ".json", encoding="utf-8") as handle:
                rate = int(json.load(handle)["audio"]["sample_rate"])
        player = "aplay -q -r %d -f S16_LE -t raw -" % rate if tool_available("aplay") else \
            "pw-play --rate %d --format s16 --channels 1 -" % rate
        argv = ["sh", "-c", 'printf %s "$1" | "$3" --model "$2" --output-raw | ' + player, "sh", text, voice,
                piper_program()]
    elif engine == "espeak-ng":
        argv = ["espeak-ng", "-v", lang, "--", text]
    elif engine == "spd-say":
        argv = ["spd-say", "-l", lang, "--", text]
    else:
        print(json.dumps({"ok": False, "error": "no voice installed"}))
        return 1
    process = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, start_new_session=True)
    write_private(speech_pid_file(), str(process.pid))
    print(json.dumps({"ok": True, "engine": engine}))
    return 0


# ── Voice in ─────────────────────────────────────────────────────────────────────────────────

RATE = 16000
CHUNK = 1600                 # samples: 100 ms
CHUNK_BYTES = CHUNK * 2


def level(data: bytes) -> float:
    samples = array.array("h")
    samples.frombytes(data[: len(data) // 2 * 2])
    if sys.byteorder == "big":
        samples.byteswap()
    if not samples:
        return 0.0
    return (sum(s * s for s in samples) / len(samples)) ** 0.5


class Segmenter:
    """Cuts a stream of 100 ms chunks into what was said: a start when the level rises above the
    noise, an end after `silence` seconds of quiet. Pure logic, no clock: time is counted in chunks."""

    def __init__(self, silence: float = 1.0, longest: float = 20.0, wait: float | None = 8.0):
        self.silence_chunks = int(silence * 10)
        self.longest = int(longest * 10)
        self.wait = None if wait is None else int(wait * 10)
        self.noise = []
        self.preroll = []
        self.frames = []
        self.loud = 0
        self.quiet = 0
        self.seen = 0
        self.speaking = False

    def threshold(self) -> float:
        # The floor is capped: someone who starts talking at once must not raise the bar above their voice.
        floor = min(statistics.median(self.noise), 600.0) if self.noise else 0.0
        return max(450.0, floor * 3.0)

    def feed(self, chunk: bytes):
        """None while nothing is finished; b"" when nothing was said in time; else the audio."""
        value = level(chunk)
        self.seen += 1
        if len(self.noise) < 3 and not self.speaking:
            self.noise.append(value)
        loud = value > self.threshold()
        if not self.speaking:
            self.preroll = (self.preroll + [chunk])[-3:]
            self.loud = self.loud + 1 if loud else 0
            if self.loud >= 2:
                self.speaking = True
                self.frames = list(self.preroll)
                self.quiet = 0
            elif self.wait is not None and self.seen >= self.wait:
                return b""
            return None
        self.frames.append(chunk)
        self.quiet = 0 if loud else self.quiet + 1
        if self.quiet >= self.silence_chunks or len(self.frames) >= self.longest:
            audio = b"".join(self.frames)
            self.speaking = False
            self.frames, self.preroll, self.loud, self.quiet = [], [], 0, 0
            return audio if len(audio) >= RATE * 2 * 0.5 else None
        return None


def recorder_command() -> list:
    override = os.environ.get("WILLE_AI_RECORDER")
    if override:
        return shlex.split(override)
    if tool_available("parecord"):
        return ["parecord", "--raw", "--rate=%d" % RATE, "--channels=1", "--format=s16le"]
    if tool_available("arecord"):
        return ["arecord", "-q", "-f", "S16_LE", "-r", str(RATE), "-c", "1", "-t", "raw"]
    raise AssistantError("No recorder: install pipewire-pulse (parecord) or alsa-utils (arecord).")


def read_chunks(process):
    """100 ms chunks from the recorder; stops at its end, or when it has been silent for 5 s."""
    fd = process.stdout.fileno()
    buffer = b""
    while True:
        ready, _, _ = select.select([fd], [], [], 5.0)
        if not ready:
            return
        data = os.read(fd, 65536)
        if not data:
            return
        buffer += data
        while len(buffer) >= CHUNK_BYTES:
            yield buffer[:CHUNK_BYTES]
            buffer = buffer[CHUNK_BYTES:]


def transcribe(audio: bytes) -> str:
    program, model = whisper_program(), whisper_model()
    if not program:
        raise AssistantError("No speech recognition: install whisper.cpp (whisper-cli).")
    if not model:
        raise AssistantError("No speech model: put a ggml-*.bin file in %s." % voices_dir())
    fd, wav_path = tempfile.mkstemp(dir=runtime_dir(), suffix=".wav")
    try:
        with os.fdopen(fd, "wb") as raw, wave.open(raw, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(RATE)
            wav.writeframes(audio)
        result = run(shlex.split(program) + ["-m", model, "-f", wav_path, "-nt", "-np", "-l", "auto"], timeout=120)
    finally:
        with contextlib.suppress(OSError):
            os.unlink(wav_path)
    if result is None or result.returncode != 0:
        raise AssistantError("Speech recognition failed.")
    text = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", result.stdout)
    return re.sub(r"\s+", " ", text).strip()


def listen_once(process, wait: float | None = 8.0) -> str:
    segmenter = Segmenter(wait=wait)
    for chunk in read_chunks(process):
        audio = segmenter.feed(chunk)
        if audio is None:
            continue
        return transcribe(audio) if audio else ""
    return ""


def cmd_listen() -> int:
    try:
        process = subprocess.Popen(recorder_command(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                   stdin=subprocess.DEVNULL)
    except (OSError, AssistantError) as error:
        print(json.dumps({"type": "error", "text": str(error)}))
        return 1
    try:
        text = listen_once(process)
    except AssistantError as error:
        print(json.dumps({"type": "error", "text": str(error)}))
        return 1
    finally:
        process.kill()
        process.wait()
    print(json.dumps({"type": "heard", "text": text}, ensure_ascii=False))
    return 0


WAKE = re.compile(r"^\W*(?:(?:hey|ok|okay|h\u00e9|dis|salut)\W+)?(?:wille|willie|will|wily|willy|ouille|vil)\b\W*(.*)$",
                  re.IGNORECASE | re.DOTALL)


def wake_text(heard: str):
    """None when the wake word was not said, else what came after it (possibly nothing)."""
    match = WAKE.match(heard.strip())
    return match.group(1).strip() if match else None


def pid_file() -> str:
    return os.path.join(runtime_dir(), "wake.pid")


def hand_over(text: str) -> None:
    program = os.environ.get("WILLE_QS") or "qs"
    text = text.lstrip("-").strip()
    if text:
        run([program, "ipc", "call", "assistant", "say", text], timeout=10)
    else:
        run([program, "ipc", "call", "assistant", "show"], timeout=10)


def cmd_wake() -> int:
    write_private(pid_file(), str(os.getpid()))
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        while True:
            try:
                process = subprocess.Popen(recorder_command(), stdout=subprocess.PIPE,
                                           stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
            except (OSError, AssistantError):
                time.sleep(30)
                continue
            try:
                segmenter = Segmenter(wait=None)
                for chunk in read_chunks(process):
                    audio = segmenter.feed(chunk)
                    if not audio:
                        continue
                    try:
                        after = wake_text(transcribe(audio))
                    except AssistantError:
                        continue
                    if after is None:
                        continue
                    run([os.path.join(HERE, "wille-sound.sh"), "priority"], timeout=5)
                    if len(after.split()) < 2:
                        try:
                            after = listen_once(process) or after
                        except AssistantError:
                            after = ""
                    hand_over(after)
            finally:
                process.kill()
                process.wait()
            time.sleep(2)
    finally:
        with contextlib.suppress(OSError):
            os.unlink(pid_file())


def running_wake() -> int:
    try:
        with open(pid_file(), encoding="utf-8") as handle:
            pid = int(handle.read().strip())
        with open("/proc/%d/cmdline" % pid, "rb") as handle:
            if b"assistant_ctl" not in handle.read():
                return 0
        return pid
    except (OSError, ValueError):
        return 0


def cmd_wake_apply() -> int:
    cfg = config()
    wanted = cfg["enabled"] and cfg["backend"] != "off" and cfg["mic"] == "wake"
    pid = running_wake()
    if pid and not wanted:
        with contextlib.suppress(OSError):
            os.kill(pid, signal.SIGTERM)
        print(json.dumps({"running": False}))
    elif wanted and not pid:
        subprocess.Popen([sys.executable, "-S", SELF, "wake"], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        print(json.dumps({"running": True}))
    else:
        print(json.dumps({"running": bool(pid)}))
    return 0


# ── Free voices (piper) ──────────────────────────────────────────────────────────────────────

# Voices that may be used and shared freely, each with the exact size and SHA-256 of its model: a
# download that is not exactly that file is thrown away. Every entry says its licence.
VOICES = {
    "fr_FR-siwis-medium": {
        "language": "French", "licence": "CC BY 4.0 (give credit: SIWIS voice, University of Edinburgh)",
        "path": "fr/fr_FR/siwis/medium/", "onnx_size": 63221984,
        "onnx_sha256": "b1d946fd68d0347155fa59bce0a018924abbef3c1561181db45ca463d83963ef",
    },
}
VOICE_BASE = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
VOICE_JSON_MAX = 1_000_000


def fetch_to(url: str, target: str, limit: int) -> str:
    """Download url to target (a new file), at most limit bytes; return its SHA-256. Redirects are
    followed (the files live on a content network); only https, or this computer, is accepted."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" and not (parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost", "::1")):
        raise AssistantError("Refused: voices are downloaded over https only.")
    digest = hashlib.sha256()
    total = 0
    request = urllib.request.Request(url, headers={"User-Agent": "wille-assistant"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response, open(target, "wb") as out:
            while True:
                block = response.read(1 << 20)
                if not block:
                    break
                total += len(block)
                if total > limit:
                    raise AssistantError("The download is larger than expected; stopped.")
                digest.update(block)
                out.write(block)
    except (urllib.error.URLError, OSError, TimeoutError) as error:
        raise AssistantError("Download failed: %s" % getattr(error, "reason", error))
    return digest.hexdigest()


def install_voice(name: str, base: str = VOICE_BASE, table: dict | None = None) -> dict:
    voices = VOICES if table is None else table
    if name not in voices:
        raise AssistantError("Unknown voice %r. Known: %s" % (name, ", ".join(sorted(voices))))
    entry = voices[name]
    folder = voices_dir()
    os.makedirs(folder, mode=0o700, exist_ok=True)
    onnx, config_file = os.path.join(folder, name + ".onnx"), os.path.join(folder, name + ".onnx.json")
    stage = tempfile.mkdtemp(dir=folder, prefix=".download-")
    try:
        got = os.path.join(stage, "model")
        if fetch_to(base + entry["path"] + name + ".onnx", got, entry["onnx_size"]) != entry["onnx_sha256"] \
                or os.path.getsize(got) != entry["onnx_size"]:
            raise AssistantError("The file is not the voice that was expected (size or SHA-256 differs); thrown away.")
        got_json = os.path.join(stage, "config")
        fetch_to(base + entry["path"] + name + ".onnx.json", got_json, VOICE_JSON_MAX)
        try:
            with open(got_json, encoding="utf-8") as handle:
                rate = int(json.load(handle)["audio"]["sample_rate"])
        except (OSError, ValueError, KeyError, TypeError):
            raise AssistantError("The voice description is not valid; thrown away.")
        if not 8000 <= rate <= 48000:
            raise AssistantError("The voice description is not valid; thrown away.")
        os.chmod(got, 0o644)
        os.chmod(got_json, 0o644)
        os.replace(got, onnx)
        os.replace(got_json, config_file)
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    return {"voice": name, "path": onnx, "licence": entry["licence"], "piper": bool(piper_program())}


PIPER_HELP = ("piper is not installed. It is in the AUR (not in the official repositories): "
              "yay -S piper-tts-bin (or piper-tts). Until then espeak-ng speaks.")


def cmd_voice(args: list) -> int:
    if args[:1] == ["install"]:
        name = args[1] if len(args) > 1 else "fr_FR-siwis-medium"
        try:
            done = install_voice(name)
        except AssistantError as error:
            print(str(error), file=sys.stderr)
            return 1
        print("Installed %s in %s" % (done["voice"], os.path.dirname(done["path"])))
        print("Licence: %s" % done["licence"])
        print("Set Settings > ASSISTANT > Spoken answers to ON." if done["piper"] else PIPER_HELP)
        return 0
    folder = voices_dir()
    have = set(os.listdir(folder)) if os.path.isdir(folder) else set()
    for name, entry in sorted(VOICES.items()):
        print("%-22s %-8s %s%s" % (name, entry["language"], entry["licence"],
                                   "  [installed]" if name + ".onnx" in have else ""))
    print("piper: %s" % (piper_program() or "not installed"))
    print("install one with: wille ai voice install [NAME]")
    return 0
