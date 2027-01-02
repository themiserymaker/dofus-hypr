{
  description = "Dofus multi-account desktop on Hyprland: team naming, focus, audio, turn swap";

  inputs = {
    nixpkgs.url = "github:nixos/nixpkgs/nixos-unstable";

    # Pinned: the group patch below is written against this commit.
    hyprland = {
      url = "git+https://github.com/hyprwm/Hyprland?submodules=1&rev=289e195da8428929037bb4de75e394ff3b2d7a4e";
      inputs.nixpkgs.follows = "nixpkgs";
    };
  };

  outputs =
    {
      self,
      nixpkgs,
      hyprland,
    }:
    let
      inherit (nixpkgs) lib;
      systems = [ "x86_64-linux" ];
      forSystems = f: lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});
    in
    {
      packages = forSystems (
        pkgs:
        import ./pkgs {
          inherit pkgs;
          hyprland = hyprland.packages.${pkgs.stdenv.hostPlatform.system}.hyprland;
        }
      );

      checks = forSystems (pkgs: {
        # The Lua module under a stub `hl`: loads, groups, focuses, passes keys on.
        smoke = pkgs.runCommand "dofus-hypr-smoke" { nativeBuildInputs = [ pkgs.lua5_4 ]; } ''
          lua ${./tests/smoke.lua} ${./lua} > $out
        '';
        # The turn detector's fight handling and its questions, without a screen.
        swap =
          pkgs.runCommand "dofus-hypr-swap"
            {
              nativeBuildInputs = [
                (pkgs.python3.withPackages (p: [
                  p.imagehash
                  p.pillow
                ]))
              ];
            }
            ''
              python ${./tests/swap_test.py} ${./pkgs/swap/dofus_swap.py} > $out
            '';
        # The waybar roster's text and tooltip against a fake hyprctl.
        roster = pkgs.runCommand "dofus-hypr-roster" { nativeBuildInputs = [ pkgs.python3 ]; } ''
          python ${./tests/roster_test.py} ${./pkgs/roster/dofus_roster.py} > $out
        '';
        # The guide resource list against a made-up Ganymède directory.
        resources = pkgs.runCommand "dofus-hypr-resources" { nativeBuildInputs = [ pkgs.python3 ]; } ''
          python ${./tests/resources_test.py} ${./pkgs/scripts}/dofus-resources.py > $out
        '';
        # Hunt and gathering route against a made-up DofusDB.
        route = pkgs.runCommand "dofus-hypr-route" { nativeBuildInputs = [ pkgs.python3 ]; } ''
          python ${./tests/route_test.py} ${./pkgs/scripts} > $out
        '';
      });

      homeManagerModules.default = import ./modules/home-manager.nix self;

      formatter = forSystems (pkgs: pkgs.nixfmt-tree);
    };
}
