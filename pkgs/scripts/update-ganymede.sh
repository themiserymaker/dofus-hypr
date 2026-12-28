# update-ganymede — pin the latest Ganymède release in pkgs/ganymede/source.json.
# Run it from the repo root. Does nothing when the pin is current.
file=pkgs/ganymede/source.json
releases=https://github.com/GanymedeTeam/ganymede-app/releases

[ -f "$file" ] || { echo "run this from the dofus-hypr checkout" >&2; exit 1; }

current=$(jq -r .version "$file")
latest=$(curl -fsSL "$releases/latest/download/latest.json" | jq -r .version)
[[ $latest =~ ^[0-9]+(\.[0-9]+)+$ ]] || { echo "unexpected version: $latest" >&2; exit 1; }

if [ "$current" = "$latest" ]; then
  echo "ganymede $current is current"
  exit 0
fi

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
curl -fsSL -o "$tmp/app" "$releases/download/$latest/Ganymede_amd64.AppImage"
hash="sha256-$(openssl dgst -sha256 -binary "$tmp/app" | base64)"
jq -n --arg version "$latest" --arg hash "$hash" '{ version: $version, hash: $hash }' >"$tmp/source.json"
cp "$tmp/source.json" "$file"
echo "ganymede $current -> $latest"
