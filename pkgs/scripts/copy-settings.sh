# Copy one character's Dofus client settings to every account and character.
#
#   dofus-copy-settings [-r|--release] [-b|--beta] [-e|--experimental] [-a|--all]
#                       [account_id] [character_dir]
#
# Source: RELEASE/Accounts/<account>/Characters/<character> plus RELEASE/Shared.
# Targets: every account and character, and Shared, of the chosen channels
# (default RELEASE; --all = BETA + EXPERIMENTAL). The source comes from the
# arguments or DOFUS_SETTINGS_ACCOUNT / DOFUS_SETTINGS_CHARACTER. Only the
# client's JSON settings are touched, never the game itself.

usage() {
    echo "usage: dofus-copy-settings [-r|--release] [-b|--beta] [-e|--experimental] [-a|--all] [account_id] [character_dir]" >&2
    exit 1
}

ARGS=()
TARGET_CHANNELS=()
while [[ $# -gt 0 ]]; do
    case "$1" in
    -b | --beta) TARGET_CHANNELS+=("BETA") ;;
    -e | --experimental) TARGET_CHANNELS+=("EXPERIMENTAL") ;;
    -r | --release) TARGET_CHANNELS+=("RELEASE") ;;
    -a | --all) TARGET_CHANNELS+=("BETA" "EXPERIMENTAL") ;;
    -h | --help) usage ;;
    *) ARGS+=("$1") ;;
    esac
    shift
done
[[ ${#TARGET_CHANNELS[@]} -gt 0 ]] || TARGET_CHANNELS=("RELEASE")

SRC_ID="${ARGS[0]:-${DOFUS_SETTINGS_ACCOUNT:-}}"
SRC_CHAR="${ARGS[1]:-${DOFUS_SETTINGS_CHARACTER:-}}"
if [[ -z $SRC_ID || -z $SRC_CHAR ]]; then
    echo "dofus-copy-settings: no source account/character (arguments or DOFUS_SETTINGS_*)" >&2
    exit 1
fi

ROOT="$HOME/.config/unity3d/Ankama/Dofus"
SRC="$ROOT/RELEASE/Accounts/$SRC_ID"
SRC_SHARED="$ROOT/RELEASE/Shared"
SRC_CHAR_DIR="$SRC/Characters/$SRC_CHAR"

echo "Source:  RELEASE/$SRC_ID/$SRC_CHAR"
echo "Targets: ${TARGET_CHANNELS[*]} (all accounts/characters + Shared)"

for f in "$SRC/dofus.json" "$SRC/preset.json" "$SRC_CHAR_DIR/dofus.json" \
    "$SRC_SHARED/dofus.json" "$SRC_SHARED/preset.json"; do
    [[ -f $f ]] || {
        echo "Missing source file: $f" >&2
        exit 1
    }
done

copy_to_channel() {
    local channel=$1
    local target_base="$ROOT/$channel/Accounts"
    local target_shared="$ROOT/$channel/Shared"

    [[ -d $target_base ]] || {
        echo "warn: $target_base not found, skipping $channel"
        return 0
    }
    echo "== $channel =="

    if [[ $channel != RELEASE ]]; then
        if [[ -d $target_shared ]]; then
            echo "Shared: dofus.json + preset.json"
            cp -f "$SRC_SHARED/dofus.json" "$SRC_SHARED/preset.json" "$target_shared/"
        else
            echo "warn: $target_shared not found, skipping"
        fi
    fi

    local dir acc
    for dir in "$target_base"/*/; do
        acc=$(basename "$dir")
        [[ $acc =~ ^[0-9]+$ ]] || continue
        [[ $channel == RELEASE && $acc == "$SRC_ID" ]] && continue
        echo "Account $acc: dofus.json + preset.json"
        cp -f "$SRC/dofus.json" "$SRC/preset.json" "$dir"
    done

    local char_dir
    while IFS= read -r -d '' char_dir; do
        [[ $channel == RELEASE && $char_dir == "$SRC_CHAR_DIR" ]] && continue
        echo "Character ${char_dir#"$ROOT"/}"
        cp -f "$SRC_CHAR_DIR/dofus.json" "$char_dir/dofus.json"
    done < <(find "$target_base" -mindepth 3 -maxdepth 3 -type d -path "*/Characters/*" -print0)
}

for channel in "${TARGET_CHANNELS[@]}"; do
    copy_to_channel "$channel"
done
notify-send -a Dofus "Dofus settings copied" "${TARGET_CHANNELS[*]}" || true
