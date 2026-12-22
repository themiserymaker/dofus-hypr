# Name a freshly mapped Dofus client after its launch slot.
#
#   dofus-name <pid> <since> <name>...
#
# The launcher spawns a team's clients one at a time, in team order, but each
# Unity client takes its own time to start, so they map in a different order.
# The slot is the client's rank by process start time among the Dofus.x64
# processes started at or after <since> (centiseconds since boot, when launch
# naming was enabled): clients from before that aren't part of this launch. A
# later spawn always starts later, so a rank never changes once it is taken.
# Both sides are the boot clock: wall-clock start times are only as exact as
# /proc/stat's whole-second btime, which put a client spawned right after
# enabling before it.
#
# DOFUS_NAME_PROC and DOFUS_NAME_XDOTOOL replace /proc and xdotool in tests.
set -euo pipefail

proc=${DOFUS_NAME_PROC:-/proc}
xdotool=${DOFUS_NAME_XDOTOOL:-xdotool}

if [[ $# -lt 3 ]]; then
    echo "usage: dofus-name <pid> <since> <name>..." >&2
    exit 1
fi

pid=$1 since=$2
shift 2
names=("$@")

hz=$(getconf CLK_TCK)

# Start time in clock ticks since boot: stat field 22, counted from the ")"
# that closes comm (comm may contain spaces).
start_ticks() {
    local stat
    stat=$(<"$1/stat") || return 1
    # shellcheck disable=SC2086 # split the fields after comm on purpose
    set -- ${stat##*) }
    echo "${20}"
}

# "<ticks> <pid>" for every Dofus.x64 process of this launch, oldest first.
launch_clients() {
    local dir comm ticks
    for dir in "$proc"/[0-9]*; do
        comm=$(cat "$dir/comm" 2>/dev/null) || continue
        [[ $comm == Dofus.x64 ]] || continue
        ticks=$(start_ticks "$dir" 2>/dev/null) || continue
        ((ticks * 100 / hz >= since)) || continue
        echo "$ticks ${dir##*/}"
    done | sort -n -k1,1 -k2,2
}

rank=$(launch_clients | awk -v pid="$pid" '$2 == pid { print NR; exit }')
if [[ -z $rank ]]; then
    echo "dofus-name: pid $pid is not a Dofus.x64 client of this launch" >&2
    exit 1
fi
if ((rank > ${#names[@]})); then
    echo "dofus-name: pid $pid is client $rank, the team has ${#names[@]}" >&2
    exit 1
fi

name=${names[rank - 1]}
for window in $("$xdotool" search --pid "$pid"); do
    "$xdotool" set_window --name "Dofus $name" "$window"
done
