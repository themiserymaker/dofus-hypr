#!/bin/sh
# Drops `xdg-mime default ...`; everything else goes to the bundled xdg-mime.
[ "$1" = default ] && exit 0
exec "$(dirname "$(readlink -f "$0")")/.xdg-mime-real" "$@"
