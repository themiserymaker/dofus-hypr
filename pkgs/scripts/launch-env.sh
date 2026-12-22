# Run the Ankama Launcher (or any command) with what Dofus clients need:
#
#   dofus-launch-env <command>...
#
# - NVIDIA: hidden XWayland clients (every group tab but the front one) stall
#   waiting on a buffer release they never get; dropping explicit sync for the
#   process fixes it, and every client inherits it.
# - A shader cache on disk, so clients don't recompile on every start.
# - No core dumps: eight clients crashing at once wrote ~4 GB.
# - ankama-memwatch warns before the OOM killer takes every client at once.
# - Ganymède's update check, in the background.
export __NV_DISABLE_EXPLICIT_SYNC=1
export __GL_SHADER_DISK_CACHE=1
export __GL_SHADER_DISK_CACHE_PATH="${XDG_CACHE_HOME:-$HOME/.cache}/ankama-launcher"
mkdir -p "$__GL_SHADER_DISK_CACHE_PATH"
ulimit -c 0

ankama-memwatch $$ &
ganymede check &

exec "$@"
