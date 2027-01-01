# dofus-hypr

Playing several Dofus accounts at once on Hyprland: the clients as one tab
group, keys to reach each character, only the focused client audible, and
turn swapping for Dofus's Linux client, which never asks for focus itself.

A proof of concept, packaged as a flake with a Home Manager module.

**Not affiliated with Ankama.** It manages windows, audio streams and the
client's own settings files. It does not read or change the game's memory,
network traffic or files beyond those settings, sends no game input, and
nothing acts without you pressing a key.

## What it does

- **One group.** Clients open on a `dofus` workspace as one tab group, in
  team order: the second client seeds it and later ones join at their
  character's place, wherever focus is. Other windows stay out of it. A
  patched Hyprland keeps the hidden tabs rendering, so clients behind the
  front one keep running.
- **Names.** Arm launch naming, start the team from the Ankama Launcher, and
  each client is titled after its team slot (`Dofus <name>`), by process start
  order rather than the order windows appear.
- **Keys.** F1–F8 focus the first eight members that have a client;
  next/previous cycle them. On any other window these keys pass through
  unchanged. A bare Super press is swallowed (the client types it into chat).
- **Audio.** Only the focused client is heard.
- **Turn swap.** `dofus-swap` recognises the "current actor" popup by a
  perceptual hash and focuses that character's client. It only focuses. It
  can also hide Ganymède during fights (see below).
- **Companions.** Ganymède opens with the first client and closes with the
  last, and remembers where you left it. The flake installs it; a daily
  workflow pins new releases. A treasure hunt helper
  (`dofus-hunt`, DofusDB) and a Dofus browser sit one key away.
- **Guide resources.** `dofus-resources` lists every item the open Ganymède
  guide asks for, times the size of the selected team (see below).
- **Panels.** A team manager and a class assigner (Quickshell) with the class
  emblems (`quickshell/assets/classes`, `panels.classIcons`; the emblems are
  Ankama's work, see the NOTICE there), and a waybar module for the team.
- **Launch wrapper.** `dofus-launch-env` for NVIDIA (hidden clients stall
  without it), no core dumps, and a warning before the OOM killer would take
  every client at once.
- **Settings copy.** One character's client settings to every account.

## Use

```nix
# flake.nix
inputs.dofus-hypr.url = "github:themiserymaker/dofus-hypr";

# Home Manager
imports = [ inputs.dofus-hypr.homeManagerModules.default ];
programs.dofus-hypr = {
  enable = true;
  teams.main = {
    members = [ "Iop" "Eniripsa" "Cra" ];
    main = "Cra";
  };
  selected = "main";
  classes = { Iop = "iop"; Eniripsa = "eniripsa"; Cra = "cra"; };
};
```

Run Hyprland from `packages.<system>.hyprland` (it carries the patch) and
load the module from `hyprland.lua`:

```lua
require("dofus")
```

Put the roster in waybar with
`"custom/dofus" = config.programs.dofus-hypr.waybarModule;`.

Start the launcher through `dofus-launch-env`.

### Keys

| Key | Action |
|---|---|
| F1–F8 | focus team member 1–8 |
| F22, F24 / F23 | next / previous member |
| Super+d | Dofus menu: launch naming (`d`), launcher (`a`), browser (`b`), team manager (`t`), classes (`l`), Ganymède (`g`), hunt (`h`), guide resources (`r`), turn swap (`s`), fight markers (`f`, then `s` start, `e` end, `i` check, `t` on/off, `c` clear), settings copy (`p`), close client (`;`) |

All of them are options under `programs.dofus-hypr.binds`.

### Turn swap

1. Start a fight. When the "current actor" popup shows, pick the name region
   (waybar module: left click, or `dofus-swap calibrate`).
2. Learn each character while its popup shows: focus its client and right
   click the module, or `dofus-swap learn <name>`.
3. Turn it on: middle click, `Super+d s`, or `dofus-swap run`.

Picking a new region clears every learned character, so it asks first, as does
learning a character again. Neither is in the menu.

### Hide Ganymède in fights

The detector compares two screen regions with pictures of them you took once
(a perceptual hash, no text recognition):

1. In the placement phase, `Super+d f s` and drag a tight box around the
   "Choose Challenges" button. Ganymède hides when it appears.
2. On the end screen, `Super+d f e` and box the "Fight Over" banner. Ganymède
   comes back when it appears.
3. `Super+d f i` while either is showing tells whether it is recognised.

It runs inside the turn detector, so turn that on (`Super+d s`); the name
region and learned characters are not needed for it. `Super+d f t` switches
the hiding off and on and keeps the markers. Mark both again after changing
resolution or UI scale.

### Run something at fight start and end

The same markers can start shell commands of your own, for example to switch a
keyboard layer or pause music:

```nix
programs.dofus-hypr.swap = {
  onFightStart = "playerctl pause";
  onFightEnd = "playerctl play";
};
```

A command gets 10 seconds, and its failure is only logged. The end command also
runs when the detector stops or the markers go during a fight.

Switching the hiding off (`Super+d f t`) also stops these.

### Guide resources

`Super+d r` opens a searchable list for the guide you last used in Ganymède:
each item's total for the team and the amount per character. Enter copies the
item's name for the market search, `ctrl-o` opens it on DofusDB, `ctrl-s`
switches between the whole guide and the step you are on, `ctrl-r` reads again
after you move on in Ganymède. Without the picker:

```
dofus-resources                  # whole guide
dofus-resources --step           # current step, per quest
dofus-resources --guide turquoise --count 4
```

It reads the guides and progress Ganymède keeps in
`~/.config/com.ganymede.ganymede-app`; no screen capture, no requests, and it
changes nothing there. The whole-guide list comes from the blocks where a guide
says what to prepare. Guides without one only work per step. It assumes every
character needs the full amount, and "or" marks an alternative to the item
before it.

### Team state

Teams live in `$XDG_STATE_HOME/dofus-hypr/team.json`. Each Home Manager
switch writes the declared teams into it; the team manager can change them
until the next switch.

### Extending

`programs.dofus-hypr.extraModules` loads your own Lua files, which build on
`require("dofus.api")`: the team, its main character, the clients, Dofus-only
keys and menu entries.

## Checks

`nix flake check` runs the Lua module under a stub Hyprland and the waybar
module against a fake `hyprctl`, the detector's fight handling against
scripted frames, and the resource list against a made-up guide.
