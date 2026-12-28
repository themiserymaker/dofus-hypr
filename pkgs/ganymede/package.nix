# Ganymède, the Dofus quest-guide overlay: upstream's AppImage, pinned in
# ./source.json (update-ganymede rewrites it). Upstream's licence is not free;
# nothing here redistributes the app, Nix fetches it from their releases.
{
  lib,
  appimageTools,
  fetchurl,
  makeDesktopItem,
  symlinkJoin,
  writeShellApplication,
}:
let
  source = lib.importJSON ./source.json;
  pname = "ganymede-app";
  inherit (source) version;

  contents = appimageTools.extract {
    inherit pname version;
    src = fetchurl {
      url = "https://github.com/GanymedeTeam/ganymede-app/releases/download/${version}/Ganymede_amd64.AppImage";
      inherit (source) hash;
    };
    # On every start the app makes itself the ganymede:// handler, which
    # replaces Home Manager's mimeapps.list with a plain file. The desktop item
    # below declares the handler, so only that call is dropped.
    postExtract = ''
      chmod u+w $out/usr/bin
      mv $out/usr/bin/xdg-mime $out/usr/bin/.xdg-mime-real
      cp ${./xdg-mime.sh} $out/usr/bin/xdg-mime
      chmod 755 $out/usr/bin/xdg-mime
    '';
  };

  app = appimageTools.wrapAppImage {
    inherit pname version;
    src = contents;
  };

  launcher = writeShellApplication {
    name = "ganymede";
    # No core dumps: it can crash alongside a Dofus client pile-up.
    text = ''
      ulimit -c 0
      exec ${lib.getExe' app "ganymede-app"} "$@"
    '';
  };

  # Not ganymede-handler.desktop: the app writes that name to ~/.local/share,
  # where it would win over this one.
  desktopItem = makeDesktopItem {
    name = "ganymede";
    desktopName = "Ganymède";
    comment = "Dofus quest guides";
    exec = "ganymede %u";
    icon = "ganymede";
    startupWMClass = "ganymede";
    categories = [ "Game" ];
    mimeTypes = [ "x-scheme-handler/ganymede" ];
  };
in
symlinkJoin {
  name = "ganymede-${version}";
  paths = [
    launcher
    desktopItem
  ];
  postBuild = ''
    install -Dm644 ${contents}/Ganymede.png $out/share/pixmaps/ganymede.png
  '';
  meta.mainProgram = "ganymede";
}
