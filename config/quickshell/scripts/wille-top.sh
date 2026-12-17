#!/usr/bin/env bash
# The CPU and memory readings of the bar, with the three busiest programs as the tooltip.
#
#   wille-top.sh cpu      {"text": "CPU  12%", "tooltip": "the three programs using the most CPU"}
#   wille-top.sh mem      the same for memory
#
# Waybar runs it every few seconds (custom/cpu, custom/memory). Environment (tests):
# WILLE_TOP_STAT, WILLE_TOP_MEMINFO, WILLE_TOP_PS = files that replace /proc/stat,
# /proc/meminfo and the output of ps.
set -u

stat_file="${WILLE_TOP_STAT:-/proc/stat}"
meminfo_file="${WILLE_TOP_MEMINFO:-/proc/meminfo}"

# Names go into JSON and Pango markup: keep letters, digits and a few signs only.
clean() { tr -cd 'A-Za-z0-9 ._+/-' <<<"$1"; }

cpu_percent() {
    local a b idle_a total_a idle_b total_b user nice system idle iowait irq softirq steal _
    read -r _ user nice system idle iowait irq softirq steal _ <"$stat_file"
    idle_a=$((idle + iowait)); total_a=$((user + nice + system + idle + iowait + irq + softirq + steal))
    sleep "${WILLE_TOP_SAMPLE:-0.3}"
    read -r _ user nice system idle iowait irq softirq steal _ <"$stat_file"
    idle_b=$((idle + iowait)); total_b=$((user + nice + system + idle + iowait + irq + softirq + steal))
    a=$((total_b - total_a)); b=$((idle_b - idle_a))
    (( a > 0 )) || { echo 0; return; }
    echo $(( (a - b) * 100 / a ))
}

mem_percent() {
    awk '/^MemTotal:/ {t=$2} /^MemAvailable:/ {a=$2} END { if (t > 0) printf "%d\n", (t - a) * 100 / t; else print 0 }' "$meminfo_file"
}

# The three busiest: "name percent" lines, sorted by the column given (3 = CPU, 4 = memory).
busiest() {
    local column="$1" line name value out=""
    while IFS= read -r line; do
        read -r _ name cpu mem <<<"$line"
        value=$cpu; [[ "$column" == mem ]] && value=$mem
        out+="$(clean "$name")  ${value}%\n"
    done < <(
        if [[ -n "${WILLE_TOP_PS:-}" ]]; then cat -- "$WILLE_TOP_PS"; else ps -eo pid=,comm=,pcpu=,pmem= --sort="-p$column"; fi | head -n 3
    )
    printf '%s' "${out%\\n}"
}

case "${1:-}" in
    cpu) text=$(printf 'CPU <span weight="medium">%3d</span>%%' "$(cpu_percent)"); tip=$(busiest cpu) ;;
    mem) text=$(printf 'MEM <span weight="medium">%3d</span>%%' "$(mem_percent)"); tip=$(busiest mem) ;;
    *) printf 'usage: wille-top.sh cpu | mem\n' >&2; exit 2 ;;
esac
printf '{"text": "%s", "tooltip": "%s"}\n' "${text//\"/\\\"}" "$tip"
