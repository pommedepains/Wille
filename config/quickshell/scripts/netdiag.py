#!/usr/bin/env python3
"""Why is the network slow or gone? A few quick measurements, in the order a person would try them.

  netdiag.py run       JSON: Wi-Fi signal, the router, the internet, the name lookup, and a verdict
  netdiag.py speed     JSON: the download speed (10 MB from speed.cloudflare.com, 8 s at most)

`run` sends three small pings to the router and three to 1.1.1.1 and looks one name up; it takes
about five seconds and downloads nothing. `speed` is separate because it uses data.
Environment (tests): WILLE_NETDIAG_BIN=dir (fake ip, ping, nmcli, getent), WILLE_SPEED_URL=url
"""

import json
import os
import re
import subprocess
import sys
import time
import urllib.request

SPEED_URL = "https://speed.cloudflare.com/__down?bytes=10000000"
INTERNET_HOST = "1.1.1.1"
LOOKUP_NAME = "archlinux.org"


def tool(name):
    folder = os.environ.get("WILLE_NETDIAG_BIN")
    return os.path.join(folder, name) if folder else name


def run(args, timeout=12):
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout if result.returncode == 0 else (result.stdout or "")


def gateway():
    out = run([tool("ip"), "-j", "route", "show", "default"])
    try:
        routes = json.loads(out) if out else []
    except ValueError:
        return None
    for route in routes:
        address = route.get("gateway")
        if isinstance(address, str) and re.fullmatch(r"[0-9a-fA-F:.]+", address):
            return address
    return None


def ping(host):
    """(average ms or None, packets lost out of 3)."""
    out = run([tool("ping"), "-n", "-c", "3", "-W", "1", "-i", "0.2", host], timeout=10) or ""
    lost = re.search(r"(\d+(?:\.\d+)?)% packet loss", out)
    average = re.search(r"= [\d.]+/([\d.]+)/", out)
    loss = round(float(lost.group(1)) * 3 / 100) if lost else 3
    return (float(average.group(1)) if average else None), loss


def wifi_signal():
    out = run([tool("nmcli"), "-t", "-f", "ACTIVE,SSID,SIGNAL", "dev", "wifi"]) or ""
    for line in out.splitlines():
        parts = line.split(":")
        if parts and parts[0] == "yes" and parts[-1].isdigit():
            return int(parts[-1]), ":".join(parts[1:-1])
    return None, ""


def lookup_ms():
    start = time.monotonic()
    out = run([tool("getent"), "hosts", LOOKUP_NAME], timeout=6)
    if not out or not out.strip():
        return None
    return round((time.monotonic() - start) * 1000)


def verdict(info):
    if info["gateway"] is None:
        return "NO ROUTE · the machine is not connected to a network"
    if info["wifi"] is not None and info["wifi"] < 30:
        return "WEAK WI-FI · move closer to the router or use a cable"
    if info["router"]["ms"] is None:
        return "ROUTER SILENT · the connection to the router is down"
    if info["router"]["lost"] > 0 or (info["router"]["ms"] or 0) > 80:
        return "LOCAL LINK POOR · the problem is between this machine and the router"
    if info["internet"]["ms"] is None:
        return "NO INTERNET · the router answers, the internet does not (check the box or the provider)"
    if info["dns"] is None:
        return "NAMES FAIL · the internet answers but names do not resolve (try another DNS)"
    if info["internet"]["lost"] > 0 or info["internet"]["ms"] > 150:
        return "SLOW INTERNET · the router is fine, the line to the internet is not"
    return "ALL GOOD"


def diagnose():
    signal, ssid = wifi_signal()
    router = gateway()
    info = {"wifi": signal, "ssid": ssid, "gateway": router,
            "router": {"ms": None, "lost": 3}, "internet": {"ms": None, "lost": 3}, "dns": None}
    if router:
        ms, lost = ping(router)
        info["router"] = {"ms": ms, "lost": lost}
        ms, lost = ping(INTERNET_HOST)
        info["internet"] = {"ms": ms, "lost": lost}
        info["dns"] = lookup_ms()
    info["verdict"] = verdict(info)
    return info


def speed():
    url = os.environ.get("WILLE_SPEED_URL", SPEED_URL)
    start = time.monotonic()
    total = 0
    try:
        with urllib.request.urlopen(url, timeout=8) as response:
            while time.monotonic() - start < 8:
                chunk = response.read(65536)
                if not chunk:
                    break
                total += len(chunk)
    except Exception as error:  # a speed test failing is an answer, not a crash
        return {"ok": False, "error": str(error)[:80]}
    seconds = max(time.monotonic() - start, 0.001)
    return {"ok": total > 0, "mbit": round(total * 8 / seconds / 1e6, 1), "bytes": total}


def main(argv):
    command = argv[1] if len(argv) > 1 else ""
    if command == "run":
        print(json.dumps(diagnose()))
        return 0
    if command == "speed":
        print(json.dumps(speed()))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
