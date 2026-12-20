#!/usr/bin/env python3
"""Wille preflight: does this configuration start, before it is the one you log in with.

    preflight.py [--root DIR] [--only NAME,NAME] [--list]

DIR holds hypr/ and quickshell/ (default: ~/.config; in the repository: config/). Nothing is
started and nothing is changed. Output, as in selftest.py:

    [ OK ] name     what was found
    [WARN] name     works, but look at it
    [ KO ] name     would not start
    [SKIP] name     could not be tested here, and why

Checks: shell (bash -n on every script), python (every script compiles), lua (hyprland.lua
syntax, then a dry run with a stand-in for Hyprland: it records the binds and the programs
started, so a typo or a nil call shows up here), binds (the same key twice), commands (every
Wille script a bind or the autostart calls exists), qml (qmldir files exist, relative imports
resolve, qmllint finds no syntax error), json. Exit status 1 when any check is KO.
Standard library only (and lua5.4, luac and qmllint when they are installed).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS: list[tuple[str, str, str]] = []


def record(status: str, name: str, detail: str) -> None:
    RESULTS.append((status, name, detail))


def files(base: Path, pattern: str) -> list[Path]:
    if not base.is_dir():
        return []
    return sorted(p for p in base.rglob(pattern) if "__pycache__" not in p.parts)


def run(args: list[str], timeout: int = 60, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout, env=env, check=False)


def check_shell(root: Path) -> None:
    scripts = files(root / "quickshell", "*.sh")
    bashrc = root / "bash" / ".bashrc"
    if bashrc.is_file():
        scripts.append(bashrc)
    broken = []
    for script in scripts:
        done = run(["bash", "-n", str(script)])
        if done.returncode != 0:
            broken.append(f"{script.name}: {done.stderr.strip().splitlines()[-1] if done.stderr.strip() else 'error'}")
    if not scripts:
        record("SKIP", "shell", "no script found")
    elif broken:
        record("KO", "shell", "; ".join(broken))
    else:
        record("OK", "shell", f"{len(scripts)} scripts parse")


def check_python(root: Path) -> None:
    scripts = files(root / "quickshell", "*.py")
    broken = []
    for script in scripts:
        try:
            compile(script.read_text(encoding="utf-8"), str(script), "exec")
        except (SyntaxError, ValueError, UnicodeDecodeError) as error:
            broken.append(f"{script.name}: {error}")
    if not scripts:
        record("SKIP", "python", "no script found")
    elif broken:
        record("KO", "python", "; ".join(broken))
    else:
        record("OK", "python", f"{len(scripts)} scripts compile")


LUA_RESULT: dict = {}


def lua_interpreter() -> str | None:
    for name in ("lua5.4", "lua"):
        if shutil.which(name):
            return name
    return None


def check_lua(root: Path) -> None:
    config = root / "hypr" / "hyprland.lua"
    if not config.is_file():
        record("SKIP", "lua", "no hypr/hyprland.lua")
        return
    luac = shutil.which("luac5.4") or shutil.which("luac")
    if luac:
        done = run([luac, "-p", *map(str, files(root / "hypr", "*.lua"))])
        if done.returncode != 0:
            record("KO", "lua", f"syntax: {done.stderr.strip().splitlines()[0] if done.stderr.strip() else 'error'}")
            return
    interpreter = lua_interpreter()
    if not interpreter:
        record("SKIP", "lua", "syntax checked; no lua interpreter for the dry run")
        return
    with_home = dict(os.environ)
    with_home.setdefault("HOME", str(Path.home()))
    with_home["XDG_CONFIG_HOME"] = str(root)
    done = run([interpreter, str(HERE / "preflight-hyprland.lua"), str(root / "hypr")], env=with_home)
    lines = [line.split("\t") for line in done.stdout.splitlines()]
    errors = [line[1] for line in lines if line[0] == "ERROR" and len(line) > 1]
    if done.returncode != 0 or errors or not any(line[0] == "OK" for line in lines):
        message = errors[0] if errors else (done.stderr.strip().splitlines() or ["did not finish"])[-1]
        record("KO", "lua", f"dry run: {message}")
        return
    LUA_RESULT["binds"] = [(l[1], len(l) > 2 and l[2] == "locked") for l in lines if l[0] == "BIND" and len(l) > 1]
    LUA_RESULT["exec"] = [l[1] for l in lines if l[0] == "EXEC" and len(l) > 1]
    LUA_RESULT["rules"] = [l[1] for l in lines if l[0] == "RULE" and len(l) > 1]
    record("OK", "lua", f"dry run: {len(LUA_RESULT['binds'])} binds, {len(LUA_RESULT['rules'])} window rules, "
                        f"{len(LUA_RESULT['exec'])} programs started")


def normalise(keys: str) -> str:
    parts = [part.strip().lower() for part in keys.split("+")]
    return " + ".join(sorted(parts[:-1]) + parts[-1:])


def check_binds() -> None:
    if "binds" not in LUA_RESULT:
        record("SKIP", "binds", "no dry run")
        return
    seen: dict[str, str] = {}
    twice = []
    for keys, locked in LUA_RESULT["binds"]:
        key = normalise(keys) + ("|locked" if locked else "")
        if key in seen:
            twice.append(keys)
        seen[key] = keys
    if twice:
        record("WARN", "binds", "bound twice, the last one wins: " + ", ".join(sorted(set(twice))))
    else:
        record("OK", "binds", f"{len(seen)} different key combinations")


def check_commands(root: Path) -> None:
    if "exec" not in LUA_RESULT:
        record("SKIP", "commands", "no dry run")
        return
    pattern = re.compile(r"'(" + re.escape(str(root)) + r"/quickshell/[^']+)'")
    missing = []
    for command in LUA_RESULT["exec"]:
        for path in pattern.findall(command):
            if not Path(path).exists():
                missing.append(Path(path).name)
    # The binds' scripts are in hyprland.lua itself: look for the same paths there.
    text = (root / "hypr" / "hyprland.lua").read_text(encoding="utf-8")
    for name in re.findall(r'quickshell_script\("([^"]+)"\)', text):
        if not (root / "quickshell" / name).exists():
            missing.append(name)
    if missing:
        record("KO", "commands", "called but not there: " + ", ".join(sorted(set(missing))))
    else:
        record("OK", "commands", "every script that a bind or the autostart calls exists")


def qmllint() -> str | None:
    return shutil.which("qmllint") or (str(p) if (p := Path("/usr/lib/qt6/bin/qmllint")).exists() else None)


def check_qml(root: Path) -> None:
    base = root / "quickshell"
    qml_files = files(base, "*.qml")
    if not qml_files:
        record("SKIP", "qml", "no QML found")
        return
    problems = []
    for qmldir in files(base, "qmldir"):
        for line in qmldir.read_text(encoding="utf-8").splitlines():
            words = line.split()
            if len(words) >= 3 and words[-1].endswith((".qml", ".js")):
                if not (qmldir.parent / words[-1]).is_file():
                    problems.append(f"{qmldir.relative_to(base)}: {words[-1]} is listed but missing")
    for qml in qml_files:
        for target in re.findall(r'(?m)^import\s+"([^"]+)"', qml.read_text(encoding="utf-8")):
            if not (qml.parent / target).exists():
                problems.append(f"{qml.relative_to(base)}: import \"{target}\" does not exist")
    lint = qmllint()
    note = ""
    if lint:
        done = run([lint, *map(str, qml_files)], timeout=120)
        syntax = [l for l in (done.stdout + done.stderr).splitlines() if re.search(r"syntax", l, re.I)]
        problems.extend(syntax[:5])
    else:
        note = " (qmllint not installed: syntax not checked)"
    if problems:
        record("KO", "qml", "; ".join(problems[:6]) + (f" (+{len(problems) - 6})" if len(problems) > 6 else ""))
    elif note:
        record("WARN", "qml", f"{len(qml_files)} files, imports resolve{note}")
    else:
        record("OK", "qml", f"{len(qml_files)} files, imports resolve, no syntax error")


def check_json(root: Path) -> None:
    paths = files(root / "quickshell", "*.json")
    broken = []
    for path in paths:
        try:
            json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, UnicodeDecodeError) as error:
            broken.append(f"{path.name}: {error}")
    if not paths:
        record("SKIP", "json", "no .json file")
    elif broken:
        record("KO", "json", "; ".join(broken))
    else:
        record("OK", "json", f"{len(paths)} files parse")


def main(argv: list[str]) -> int:
    root = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    only: set[str] = set()
    args = iter(argv[1:])
    for arg in args:
        if arg == "--root":
            root = Path(next(args, ""))
        elif arg == "--only":
            only = set(next(args, "").split(","))
        elif arg == "--list":
            print("shell python lua binds commands qml json")
            return 0
        else:
            print(__doc__, file=sys.stderr)
            return 2
    root = root.resolve()
    if not (root / "quickshell").is_dir():
        print(f"preflight: no quickshell/ in {root}", file=sys.stderr)
        return 2
    checks = [("shell", lambda: check_shell(root)), ("python", lambda: check_python(root)),
              ("lua", lambda: check_lua(root)), ("binds", check_binds),
              ("commands", lambda: check_commands(root)), ("qml", lambda: check_qml(root)),
              ("json", lambda: check_json(root))]
    for name, function in checks:
        if only and name not in only:
            continue
        try:
            function()
        except Exception as error:  # a broken check must not hide the others
            record("KO", name, f"the check itself failed: {error}")
    labels = {"OK": "[ OK ]", "WARN": "[WARN]", "KO": "[ KO ]", "SKIP": "[SKIP]"}
    for status, name, detail in RESULTS:
        print(f"{labels[status]} {name:<9} {detail}")
    failed = sum(1 for status, _, _ in RESULTS if status == "KO")
    print(f"PREFLIGHT {'FAILED' if failed else 'PASSED'}: {failed} to fix, "
          f"{sum(1 for s, _, _ in RESULTS if s == 'WARN')} to look at")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
