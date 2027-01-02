# The command-line helpers, each with the tools it calls on its PATH.
{ pkgs, hyprland }:
let
  inherit (pkgs) lib;

  shell =
    name: file: runtimeInputs:
    pkgs.writeShellApplication {
      inherit name runtimeInputs;
      text = builtins.readFile file;
    };

  python =
    name: file: libraries: runtimeInputs:
    let
      env = pkgs.python3.withPackages libraries;
    in
    pkgs.writeShellApplication {
      inherit name runtimeInputs;
      text = ''exec ${lib.getExe env} ${file} "$@"'';
    };
in
rec {
  dofus-swap =
    python "dofus-swap" ./swap/dofus_swap.py
      (p: [
        p.imagehash
        p.pillow
      ])
      [
        pkgs.grim
        pkgs.slurp
        pkgs.zenity
        pkgs.coreutils # timeout, for the fight hooks
        hyprland
      ];

  dofus-roster = python "dofus-roster" ./roster/dofus_roster.py (_: [ ]) [
    hyprland
    dofus-swap
    pkgs.procps
    pkgs.libnotify
  ];

  dofus-name = shell "dofus-name" ./scripts/dofus-name.sh [
    pkgs.coreutils
    pkgs.gawk
    pkgs.xdotool
  ];

  dofus-audio = shell "dofus-audio" ./scripts/dofus-audio.sh [
    pkgs.pulseaudio
    pkgs.jq
  ];

  # These import dofus_terminal.py from beside them, so the directory goes along.
  dofus-hunt = python "dofus-hunt" "${./scripts}/dofus-hunt.py" (_: [ ]) [
    pkgs.fzf
    pkgs.wl-clipboard
  ];

  dofus-route = python "dofus-route" "${./scripts}/dofus-route.py" (_: [ ]) [
    pkgs.fzf
    pkgs.wl-clipboard
  ];

  dofus-resources = python "dofus-resources" "${./scripts}/dofus-resources.py" (_: [ ]) [
    pkgs.fzf
    pkgs.wl-clipboard
    pkgs.xdg-utils
  ];

  dofus-copy-settings = shell "dofus-copy-settings" ./scripts/copy-settings.sh [
    pkgs.coreutils
    pkgs.findutils
    pkgs.gnused
    pkgs.libnotify
  ];

  ganymede = pkgs.callPackage ./ganymede/package.nix { };

  update-ganymede = shell "update-ganymede" ./scripts/update-ganymede.sh [
    pkgs.coreutils
    pkgs.curl
    pkgs.jq
    pkgs.openssl
  ];

  ankama-memwatch = shell "ankama-memwatch" ./scripts/ankama-memwatch.sh [
    pkgs.coreutils
    pkgs.gawk
    pkgs.procps
    pkgs.libnotify
  ];

  dofus-launch-env = shell "dofus-launch-env" ./scripts/launch-env.sh [
    pkgs.coreutils
    ankama-memwatch
  ];
}
