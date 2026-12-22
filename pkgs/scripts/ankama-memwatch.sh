# ankama-memwatch <watch-pid> — warn before oomd kills the whole Ankama scope.
#
# systemd-oomd's ManagedOOMSwap rule kills the WHOLE
# scope the launcher runs in (launcher + every Dofus.x64
# client) once system-wide memory used% AND swap used% both cross 90%. By
# then there is no warning left to act on, so this polls the same signal
# early and lets the user close clients before oomd closes all of them.
#
# Started by dofus-launch-env right before its exec, passed that shell's
# PID ($$, which exec preserves) as <watch-pid>. Being forked into the same
# scope, this process dies with it on the oomd kill or a normal exit; the
# `kill -0` loop below is the other half, so it also exits on its own once
# <watch-pid> is gone for any other reason (launcher closed, scope torn
# down without killing this subshell first).
#
# Swap used% is the chosen signal (not mem used%) because RAM is already
# full by the time swap starts filling -- it is the later, more specific
# warning of the two oomd conditions. System-wide figures come from
# /proc/meminfo (oomd's own criterion is system-wide, not per-scope); the
# scope's own memory.current/memory.swap.current and a Dofus.x64 process
# count are read only to put a useful number in the notification body.
#
# Thresholds are overridable (tests and taste):
#   ANKAMA_MEMWATCH_WARN     swap used% that triggers the first (normal) notice
#   ANKAMA_MEMWATCH_CRIT     swap used% that triggers the second (critical) notice
#   ANKAMA_MEMWATCH_REARM    swap used% that must be dropped below to re-arm
#   ANKAMA_MEMWATCH_INTERVAL poll period in seconds
#   ANKAMA_MEMWATCH_MEMINFO  /proc/meminfo path override (tests)
#   ANKAMA_MEMWATCH_NOTIFY   notify-send override (tests)
#
# `--once <state>` runs a single decide-and-notify pass against a given prior
# state ("none"|"warn"|"crit") and prints the next state, with no polling and
# no watch-pid required -- this is the testable core; the loop below is a
# thin driver around it.
set -euo pipefail

WARN=${ANKAMA_MEMWATCH_WARN:-60}
CRIT=${ANKAMA_MEMWATCH_CRIT:-80}
REARM=${ANKAMA_MEMWATCH_REARM:-50}
INTERVAL=${ANKAMA_MEMWATCH_INTERVAL:-15}
MEMINFO=${ANKAMA_MEMWATCH_MEMINFO:-/proc/meminfo}
NOTIFY=${ANKAMA_MEMWATCH_NOTIFY:-notify-send}

# Reads a `Key:   N kB` line's value out of a meminfo-shaped file.
meminfo_kb() {
    local key=$1 file=$2
    awk -v k="$key" '$1 == k":" { print $2; exit }' "$file"
}

# System-wide swap used%, 0 when there is no swap at all (nothing to warn on).
swap_used_pct() {
    local file=$1 total free
    total=$(meminfo_kb SwapTotal "$file")
    free=$(meminfo_kb SwapFree "$file")
    if [ -z "$total" ] || [ "$total" -eq 0 ]; then
        echo 0
        return
    fi
    echo $(((total - free) * 100 / total))
}

# This scope's own RAM/swap bytes, from its cgroup -- empty when <pid> or its
# cgroup is already gone (racing the scope's own teardown).
scope_usage() {
    local pid=$1 cg mem swap
    cg=$(cut -d: -f3 "/proc/$pid/cgroup" 2>/dev/null) || return 0
    [ -n "$cg" ] || return 0
    mem=$(cat "/sys/fs/cgroup$cg/memory.current" 2>/dev/null) || return 0
    swap=$(cat "/sys/fs/cgroup$cg/memory.swap.current" 2>/dev/null) || return 0
    printf '%s %s\n' "$mem" "$swap"
}

# Bytes -> "N.NG", for the notification body.
to_gib() {
    awk -v b="$1" 'BEGIN { printf "%.1fG", b / 1073741824 }'
}

# Pure decision: given the prior armed state and the current swap used%,
# returns the next state and, on a crossing, the urgency to notify at.
# Next state is one of none|warn|crit; "none" is also the re-armed state.
decide() {
    local state=$1 pct=$2
    if [ "$pct" -ge "$CRIT" ]; then
        if [ "$state" != "crit" ]; then
            echo "crit critical"
        else
            echo "crit"
        fi
    elif [ "$pct" -ge "$WARN" ]; then
        # Already past crit stays crit: dipping just under CRIT and back must
        # not re-send the critical notice. Only REARM resets it.
        if [ "$state" = "none" ]; then
            echo "warn normal"
        else
            echo "$state"
        fi
    elif [ "$pct" -lt "$REARM" ]; then
        echo "none"
    else
        echo "$state"
    fi
}

notify_pressure() {
    local urgency=$1 pct=$2 pid=$3
    local dofus_count=0 body mem_g="?" swap_g="?" usage
    dofus_count=$(pgrep -c -x Dofus.x64 || true)
    if usage=$(scope_usage "$pid"); then
        mem_g=$(to_gib "${usage% *}")
        swap_g=$(to_gib "${usage#* }")
    fi
    body="Dofus: $dofus_count clients, scope $mem_g RAM + $swap_g swap; swap ${pct}% used. oomd kills ALL clients at 90% -- close some."
    "$NOTIFY" -a "Ankama" -u "$urgency" "Ankama memory pressure" "$body"
}

run_once() {
    local state=$1 pid=${2:-$$}
    local pct result next urgency
    pct=$(swap_used_pct "$MEMINFO")
    result=$(decide "$state" "$pct")
    next=${result%% *}
    urgency=${result#* }
    [ "$urgency" = "$next" ] && urgency=""
    if [ -n "$urgency" ]; then
        notify_pressure "$urgency" "$pct" "$pid"
    fi
    echo "$next"
}

usage() {
    printf 'usage: ankama-memwatch <watch-pid>\n       ankama-memwatch --once <state> [watch-pid]\n' >&2
    exit 1
}

main() {
    if [ "${1:-}" = "--once" ]; then
        [ $# -ge 2 ] || usage
        run_once "$2" "${3:-$$}"
        return
    fi

    [ $# -ge 1 ] || usage
    local watch_pid=$1 state=none next
    while kill -0 "$watch_pid" 2>/dev/null; do
        # A failed pass (notify daemon down, racing teardown) keeps the old
        # state rather than ending the watch under set -e.
        if next=$(run_once "$state" "$watch_pid"); then
            state=$next
        fi
        sleep "$INTERVAL"
    done
}

main "$@"
