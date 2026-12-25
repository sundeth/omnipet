#!/usr/bin/env bash
# Drop the cached pygame of a buildozer folder when it was not built by the
# recipe beside this script, so that the next build compiles it. p4a keeps a
# library it has already built whatever its recipe says now.
#
#   bash refresh.sh <build folder, the one with buildozer.spec>
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
P=${1:?build folder}/.buildozer/android/platform
[ -d "$P" ] || exit 0                       # nothing built yet
APP=$(sed -n 's/^package.name = *//p' "$1/buildozer.spec" | tr -d '\r ')
[ -n "$APP" ] || { echo "[p4a-recipes] no package.name in $1/buildozer.spec"; exit 1; }
WANT=$(sha256sum "$HERE/pygame/__init__.py" | cut -d' ' -f1)
# One mark for the library, one for the app put together from it
if [ "$(cat "$P/omnipet_pygame_recipe" 2>/dev/null || true)" != "$WANT" ]; then
    echo "[p4a-recipes] pygame will be rebuilt"
    rm -rf "$P"/build-*/build/other_builds/pygame
    echo "$WANT" > "$P/omnipet_pygame_recipe"
fi
if [ "$(cat "$P/omnipet_pygame_recipe.$APP" 2>/dev/null || true)" != "$WANT" ]; then
    echo "[p4a-recipes] $APP will be put together again"
    rm -rf "$P"/build-*/build/python-installs/"$APP" "$P"/build-*/dists/"$APP"
    echo "$WANT" > "$P/omnipet_pygame_recipe.$APP"
fi
