# ganymede [install|check|run] — Ganymède, the Dofus quest-guide overlay.
#
# Tauri app shipped only as a Linux AppImage (no package), so it lives in a
# fixed directory and runs through appimage-run, with no core dumps for a
# game-adjacent process that can crash alongside a Dofus client pile-up.
#
# install — downloads the latest release's `Ganymede_amd64.AppImage` (stable
#           asset name; GanymedeTeam/ganymede-app) into $GAMES_DIR, chmod +x.
#           Prefers `gh release download` (handles auth/rate-limits); falls
#           back to a plain curl against the GitHub "latest" redirect when
#           `gh` is not installed or not authenticated.
#           Records the installed release tag in $VERSION_FILE.
# check   — compares that tag with the latest release and sends one
#           `ganymede-update` notification when they differ (or when nothing
#           records what is installed). Silent when current or offline.
#           dofus-launch-env runs it in the background on every launch.
# run / (no args) — exec's the installed AppImage.
set -euo pipefail

REPO="GanymedeTeam/ganymede-app"
ASSET="Ganymede_amd64.AppImage"
GAMES_DIR="${GANYMEDE_DIR:-$HOME/Games/ganymede}"
BIN="$GAMES_DIR/$ASSET"
VERSION_FILE="$GAMES_DIR/VERSION"
NOTIFY=${GANYMEDE_NOTIFY:-notify-send}

# The latest release's tag, read off GitHub's "latest" redirect: no API token
# or rate-limited endpoint, just the Location header. Empty when offline.
latest_tag() {
    curl -fsSI --max-time 10 "https://github.com/$REPO/releases/latest" |
        awk -F/ 'tolower($1) ~ /^location:/ { gsub(/\r/, "", $NF); print $NF }'
}

install() {
    mkdir -p "$GAMES_DIR"
    if command -v gh >/dev/null 2>&1; then
        gh release download --repo "$REPO" --pattern "$ASSET" --dir "$GAMES_DIR" --clobber
    else
        curl -fL -o "$BIN" "https://github.com/$REPO/releases/latest/download/$ASSET"
    fi
    chmod +x "$BIN"
    local tag
    tag=$(latest_tag) || tag=""
    if [ -n "$tag" ]; then
        printf '%s\n' "$tag" >"$VERSION_FILE"
        echo "Ganymède $tag -> $BIN"
    else
        echo "Ganymède installed -> $BIN (version unknown: release lookup failed)"
    fi
}

check() {
    local latest installed
    latest=$(latest_tag) || return 0
    [ -n "$latest" ] || return 0
    installed=$(cat "$VERSION_FILE" 2>/dev/null || true)
    if [ ! -x "$BIN" ]; then
        "$NOTIFY" -a Ganymède "Ganymède is not installed" "Run ganymede install to get $latest."
    elif [ -z "$installed" ]; then
        "$NOTIFY" -a Ganymède "Ganymède version unknown" "Latest is $latest. Run ganymede install to update and record it."
    elif [ "$installed" != "$latest" ]; then
        "$NOTIFY" -a Ganymède "Ganymède $latest available" "Installed: $installed. Run ganymede install."
    fi
}

run() {
    cd "$GAMES_DIR"
    ulimit -c 0
    exec appimage-run "./$ASSET"
}

case "${1:-run}" in
install) install ;;
check) check ;;
run) run ;;
*)
    echo "usage: ganymede [install|check|run]" >&2
    exit 1
    ;;
esac
