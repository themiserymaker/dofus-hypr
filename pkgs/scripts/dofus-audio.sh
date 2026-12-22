# Let one Dofus client be heard: unmute <pid>'s audio stream, mute every
# other Dofus.x64 stream.
#
#   dofus-audio <pid>
#
# Each client plays through its own PipeWire stream ("FMOD Audio"), so eight
# clients play every sound eight times. On Windows the game keeps one client
# audible itself; on Linux this does it per stream, by process id.
#
# DOFUS_AUDIO_PACTL replaces pactl in tests.
set -euo pipefail

pid=$1
pactl=${DOFUS_AUDIO_PACTL:-pactl}

"$pactl" -f json list sink-inputs |
    jq -r --arg pid "$pid" '.[]
        | select(.properties["application.process.binary"] == "Dofus.x64")
        | "\(.index) \(if .properties["application.process.id"] == $pid then 0 else 1 end)"' |
    while read -r index mute; do
        "$pactl" set-sink-input-mute "$index" "$mute"
    done
