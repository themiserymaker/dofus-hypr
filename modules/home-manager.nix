# programs.dofus-hypr: teams, keys and companions for Dofus on Hyprland.
# Load it from hyprland.lua with `require("dofus")`.
self:
{
  config,
  lib,
  pkgs,
  ...
}:
let
  inherit (lib) mkOption mkEnableOption types;
  cfg = config.programs.dofus-hypr;
  packages = self.packages.${pkgs.stdenv.hostPlatform.system};

  classes = [
    "feca"
    "osamodas"
    "enutrof"
    "sram"
    "xelor"
    "ecaflip"
    "eniripsa"
    "iop"
    "cra"
    "sadida"
    "sacrier"
    "pandawa"
    "rogue"
    "masqueraider"
    "foggernaut"
    "eliotrope"
    "huppermage"
    "ouginak"
    "forgelance"
    "bellaphone"
  ];

  app = types.submodule {
    options = {
      command = mkOption {
        type = types.str;
        description = "Command that starts it.";
      };
      class = mkOption {
        type = types.str;
        description = "Its window class, to find it again.";
      };
    };
  };

  team = types.submodule {
    options = {
      members = mkOption {
        type = types.listOf types.str;
        description = "Characters in turn order: the order of the member keys and of launch naming.";
      };
      main = mkOption {
        type = types.nullOr types.str;
        default = null;
        description = "The character actions return to; the last member when unset.";
      };
    };
  };

  # Declared state, merged into team.json on each switch (see activation).
  declared = {
    title_prefix = cfg.titlePrefix;
    inherit (cfg) selected classes;
    pool = lib.unique (cfg.pool ++ lib.concatMap (t: t.members) (lib.attrValues cfg.teams));
    teams = lib.mapAttrs (_: t: t.members) cfg.teams;
    mains = lib.filterAttrs (_: m: m != null) (lib.mapAttrs (_: t: t.main) cfg.teams);
  };

  qs = "${lib.getExe pkgs.quickshell} -p ${self}/quickshell";
  panelEnv = lib.concatStringsSep " " (
    [
      "DOFUS_PANEL_COLORS=${pkgs.writeText "dofus-panel-colors.json" (builtins.toJSON cfg.panels.colors)}"
    ]
    ++ lib.optional (cfg.panels.classIcons != null) "DOFUS_CLASS_ICONS=${cfg.panels.classIcons}"
    ++ lib.optional (cfg.panels.font != null) "DOFUS_PANEL_FONT=${lib.escapeShellArg cfg.panels.font}"
  );

  # A terminal helper's window: how to start it, and how to find it again.
  helper = name: package: arguments: {
    command = "${cfg.terminal} --class Dofus-${name} --title 'Dofus ${lib.toLower name}' -e ${lib.getExe package} --lang ${cfg.language}${arguments}";
    class = "Dofus-${name}";
  };

  settings = {
    title_prefix = cfg.titlePrefix;
    inherit (cfg) workspace monitor;
    binds = {
      inherit (cfg.binds)
        members
        next
        previous
        leader
        super
        ;
      swallow_super = cfg.binds.swallowSuper;
    };
    inherit (cfg) launcher browser;
    hunt = helper "Hunt" packages.dofus-hunt "";
    route = helper "Route" packages.dofus-route "";
    resources = helper "Resources" packages.dofus-resources " --pick";
    copy_settings =
      if cfg.copySettings == null then
        null
      else
        {
          command = lib.concatStringsSep " " (
            [
              cfg.terminal
              "--title 'Dofus settings copy' --hold -e env"
              "DOFUS_SETTINGS_ACCOUNT=${cfg.copySettings.account}"
              "DOFUS_SETTINGS_CHARACTER=${cfg.copySettings.character}"
              (lib.getExe packages.dofus-copy-settings)
            ]
            ++ map (c: "--" + lib.toLower c) cfg.copySettings.channels
          );
        };
    swap.enable = cfg.swap.enable;
    ganymede.follow_clients = cfg.ganymede.followClients;
    audio.follow_focus = cfg.audio.followFocus;
    panels = {
      inherit (cfg.panels) enable;
      inherit qs;
      start = "env ${panelEnv} ${qs}";
    };
    extra_modules = map (name: "dofus.extra.${name}") (lib.attrNames cfg.extraModules);
    bin = {
      dofus_name = lib.getExe packages.dofus-name;
      dofus_audio = lib.getExe packages.dofus-audio;
      dofus_swap = lib.getExe packages.dofus-swap;
      ganymede = lib.getExe packages.ganymede;
    };
  };
in
{
  options.programs.dofus-hypr = {
    enable = mkEnableOption "Dofus multi-account support on Hyprland";

    teams = mkOption {
      type = types.attrsOf team;
      default = { };
      example = lib.literalExpression ''
        {
          pioneer = {
            members = [ "Iop" "Eniripsa" "Cra" ];
            main = "Cra";
          };
        }
      '';
      description = "Teams by name.";
    };

    selected = mkOption {
      type = types.str;
      description = "The team every action works on. The team manager can switch until the next activation, which keeps its choice while that team still exists.";
    };

    pool = mkOption {
      type = types.listOf types.str;
      default = [ ];
      description = "Characters known besides the team members.";
    };

    classes = mkOption {
      type = types.attrsOf (types.enum classes);
      default = { };
      description = "Each character's class.";
    };

    titlePrefix = mkOption {
      type = types.str;
      default = "Dofus ";
      description = "A named client's window title is this prefix and the character's name.";
    };

    workspace = mkOption {
      type = types.str;
      default = "dofus";
      description = "Named workspace the clients open on.";
    };

    monitor = mkOption {
      type = types.nullOr types.str;
      default = null;
      description = "Output the workspace opens on.";
    };

    binds = {
      members = mkOption {
        type = types.listOf types.str;
        default = map (i: "F${toString i}") (lib.range 1 8);
        description = "Keys that focus the first, second, … team member with a client.";
      };
      next = mkOption {
        type = types.listOf types.str;
        default = [
          "F22"
          "F24"
        ];
        description = "Keys that focus the next member.";
      };
      previous = mkOption {
        type = types.listOf types.str;
        default = [ "F23" ];
        description = "Keys that focus the previous member.";
      };
      leader = mkOption {
        type = types.str;
        default = "SUPER + d";
        description = "Key that opens the Dofus menu.";
      };
      super = mkOption {
        type = types.str;
        default = "SUPER";
        description = "The modifier whose bare press is swallowed on clients.";
      };
      swallowSuper = mkOption {
        type = types.bool;
        default = true;
        description = "Swallow a bare Super press on clients; Unity types it into the chat.";
      };
    };

    terminal = mkOption {
      type = types.str;
      default = "kitty";
      description = "Terminal for the treasure hunt, the gathering route, the resource list and the settings copy log (kitty's flags).";
    };

    setTerminalVariable = mkOption {
      type = types.bool;
      default = true;
      description = "Set TERMINAL to `terminal` for the whole session, unless your configuration sets it elsewhere.";
    };

    language = mkOption {
      type = types.enum [
        "fr"
        "en"
        "de"
        "es"
        "pt"
      ];
      default = "fr";
      description = "Language of the terminal helpers, also set as DOFUS_LANG: clue, resource and area names in all five, their own text in French or English.";
    };

    launcher = mkOption {
      type = types.nullOr app;
      default = null;
      description = "The Ankama Launcher, for the menu's launcher entry.";
    };

    browser = mkOption {
      type = types.nullOr app;
      default = null;
      description = "A browser for Dofus sites, opened beside the clients.";
    };

    copySettings = mkOption {
      type = types.nullOr (
        types.submodule {
          options = {
            account = mkOption {
              type = types.str;
              description = "Account id whose settings are copied.";
            };
            character = mkOption {
              type = types.str;
              description = "Character directory whose settings are copied.";
            };
            channels = mkOption {
              type = types.listOf (
                types.enum [
                  "RELEASE"
                  "BETA"
                  "EXPERIMENTAL"
                ]
              );
              default = [ "RELEASE" ];
              description = "Game channels the settings are copied to.";
            };
          };
        }
      );
      default = null;
      description = "Source of the settings copied to every account.";
    };

    swap = {
      enable = mkOption {
        type = types.bool;
        default = true;
        description = "Menu entries for the turn detector (dofus-swap).";
      };
      onFightStart = mkOption {
        type = types.nullOr types.str;
        default = null;
        example = "playerctl pause";
        description = "Shell command the detector runs when it sees a fight start. Needs both fight markers.";
      };
      onFightEnd = mkOption {
        type = types.nullOr types.str;
        default = null;
        example = "playerctl play";
        description = "Shell command for the end of a fight, also run when the detector stops or the markers go during one.";
      };
    };

    ganymede.followClients = mkOption {
      type = types.bool;
      default = true;
      description = "Open Ganymède with the first client and close it with the last.";
    };

    audio.followFocus = mkOption {
      type = types.bool;
      default = true;
      description = "Only the focused client is heard.";
    };

    panels = {
      enable = mkOption {
        type = types.bool;
        default = true;
        description = "Start the team manager and class panels with Hyprland.";
      };
      colors = mkOption {
        type = types.attrsOf types.str;
        default = { };
        example = lib.literalExpression "config.lib.stylix.colors.withHashtag";
        description = "base16 colours (base00 … base0F, with #) for the panels.";
      };
      font = mkOption {
        type = types.nullOr types.str;
        default = null;
        description = "Font family of the panels.";
      };
      classIcons = mkOption {
        type = types.nullOr types.path;
        default = "${self}/quickshell/assets/classes";
        defaultText = lib.literalExpression ''"''${dofus-hypr}/quickshell/assets/classes"'';
        description = "Directory of <class>.png emblems (feca.png, iop.png, …); the bundled ones by default, null for none.";
      };
    };

    waybarModule = mkOption {
      type = types.attrs;
      readOnly = true;
      description = ''
        A waybar custom module showing the team, the focused client and which
        turn hashes are learned. Clicks: left picks the name region, right
        learns the focused character (both ask before replacing anything),
        middle turns the swap on or off. Use it as `"custom/dofus" = config.programs.dofus-hypr.waybarModule;`.
      '';
    };

    extraModules = mkOption {
      type = types.attrsOf types.path;
      default = { };
      description = ''
        Lua files loaded after the built-in keys, as `dofus.extra.<name>`.
        They build on `require("dofus.api")`.
      '';
    };
  };

  config = lib.mkIf cfg.enable {
    assertions = [
      {
        assertion = cfg.teams ? ${cfg.selected};
        message = "programs.dofus-hypr.selected: no team named ${cfg.selected}";
      }
      {
        assertion = lib.all (t: t.main == null || lib.elem t.main t.members) (lib.attrValues cfg.teams);
        message = "programs.dofus-hypr.teams: a main character must be one of its team's members";
      }
    ];

    programs.dofus-hypr.waybarModule =
      let
        roster = lib.getExe packages.dofus-roster;
      in
      {
        exec = roster;
        return-type = "json";
        escape = false;
        restart-interval = 5;
        on-click = "${roster} calibrate";
        on-click-right = "${roster} learn";
        on-click-middle = "${roster} toggle";
      };

    home.packages = with packages; [
      dofus-roster
      dofus-swap
      dofus-hunt
      dofus-route
      dofus-resources
      dofus-copy-settings
      dofus-launch-env
      ganymede
    ];

    home.sessionVariables = {
      DOFUS_LANG = cfg.language;
    }
    // lib.optionalAttrs cfg.setTerminalVariable { TERMINAL = lib.mkDefault cfg.terminal; };

    # Guide links and the login redirect. Only used with xdg.mimeApps.enable.
    xdg.mimeApps.defaultApplications."x-scheme-handler/ganymede" = "ganymede.desktop";

    xdg.configFile = {
      "hypr/dofus" = {
        source = "${self}/lua/dofus";
        recursive = true;
      };
      "dofus-hypr/fight-hooks.json".text = builtins.toJSON {
        start = cfg.swap.onFightStart;
        end = cfg.swap.onFightEnd;
      };
      "hypr/dofus/settings.lua".text = "return " + lib.generators.toLua { } settings + "\n";
    }
    // lib.mapAttrs' (
      name: file: lib.nameValuePair "hypr/dofus/extra/${name}.lua" { source = file; }
    ) cfg.extraModules;

    # Declared teams, mains, classes and pool replace what the panels changed;
    # the selected team survives while it still exists.
    home.activation.dofusTeams = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
      state="''${XDG_STATE_HOME:-$HOME/.local/state}/dofus-hypr"
      file="$state/team.json"
      run mkdir -p "$state"
      current=$([ -s "$file" ] && cat "$file" || echo '{}')
      merged=$(${lib.getExe pkgs.jq} -n --argjson cur "$current" --slurpfile nix ${pkgs.writeText "dofus-teams.json" (builtins.toJSON declared)} '
        $nix[0] as $n
        | $n + { selected: (if ($n.teams | has($cur.selected // "")) then $cur.selected else $n.selected end) }
      ')
      if [[ ! -v DRY_RUN ]]; then
        printf '%s\n' "$merged" > "$file.tmp" && mv "$file.tmp" "$file"
      fi
    '';
  };
}
