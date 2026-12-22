# Everything the flake builds. The helpers are listed in ./scripts.nix.
{ pkgs, hyprland }:
let
  patched = hyprland.overrideAttrs (old: {
    patches = (old.patches or [ ]) ++ [ ../patches/render-unfocused-group-tabs.patch ];
  });
  scripts = import ./scripts.nix {
    inherit pkgs;
    hyprland = patched;
  };
in
scripts
// {
  # Hidden group tabs keep getting frame events, so Dofus clients behind the
  # front tab keep running instead of stalling.
  hyprland = patched;
}
