# Ganymède, the Dofus quest-guide overlay: upstream's AppImage, pinned in
# ./source.json (update-ganymede rewrites it). Upstream's licence is not free;
# nothing here redistributes the app, Nix fetches it from their releases.
{
  lib,
  appimageTools,
  fetchurl,
  writeShellApplication,
}:
let
  source = lib.importJSON ./source.json;
  app = appimageTools.wrapType2 {
    pname = "ganymede-app";
    inherit (source) version;
    src = fetchurl {
      url = "https://github.com/GanymedeTeam/ganymede-app/releases/download/${source.version}/Ganymede_amd64.AppImage";
      inherit (source) hash;
    };
  };
in
writeShellApplication {
  name = "ganymede";
  # No core dumps: it can crash alongside a Dofus client pile-up.
  text = ''
    ulimit -c 0
    exec ${lib.getExe' app "ganymede-app"} "$@"
  '';
}
