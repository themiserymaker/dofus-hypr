# Everything the flake builds.
{ pkgs, hyprland }:
{
  # Hidden group tabs keep getting frame events, so Dofus clients behind the
  # front tab keep running instead of stalling.
  hyprland = hyprland.overrideAttrs (old: {
    patches = (old.patches or [ ]) ++ [ ../patches/render-unfocused-group-tabs.patch ];
  });
}
