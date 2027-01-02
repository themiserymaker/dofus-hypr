-- Dofus on Hyprland. Load with `require("dofus")` from hyprland.lua; the
-- settings module is written by the Home Manager module.
local settings = require("dofus.settings")
local api = require("dofus.api")
local binds = require("dofus.binds")
local common = require("dofus.common")
local companions = require("dofus.companions")
local launch = require("dofus.launch")
local panels = require("dofus.panels")
local swap = require("dofus.swap")
local team = require("dofus.team")
local ganymede = require("dofus.ganymede")
require("dofus.rules")
if settings.audio.follow_focus then
  require("dofus.audio")
end

local keys = settings.binds

for i, key in ipairs(keys.members) do
  binds.client(key, function()
    team.activate(i)
  end, "Dofus: team member " .. i)
end
for _, key in ipairs(keys.next) do
  binds.client(key, function()
    team.iterate(false)
  end, "Dofus: next team member")
end
for _, key in ipairs(keys.previous) do
  binds.client(key, function()
    team.iterate(true)
  end, "Dofus: previous team member")
end

-- Unity types a bare Super press into the chat as "Ķ".
if keys.swallow_super then
  hl.bind(keys.super .. " + Super_L", function() end, { description = "Dofus: swallow bare Super" })
end

-- Middle click: an extra module's action on a client, paste into the
-- launcher's overlay, passed on everywhere else.
hl.bind("mouse:274", function()
  local w = hl.get_active_window()
  if common.is_client(w) and api.middle_click then
    api.middle_click()
  elseif w and w.class == "Ankama Launcher" and w.title == "overlay" then
    hl.dispatch(hl.dsp.send_shortcut({ mods = "CTRL", key = "v", window = "activewindow" }))
  else
    hl.dispatch(hl.dsp.pass({ window = "activewindow" }))
  end
end, { description = "Dofus: middle click", non_consuming = true })

local function panel(name)
  return function()
    panels.toggle(name)
  end
end

binds.leader("d", "Name clients as they launch", launch.toggle)
if settings.launcher then
  binds.leader("a", "Ankama Launcher", function()
    companions.focus_or_launch(settings.launcher)
  end)
end
if settings.browser then
  binds.leader("b", "Dofus browser", function()
    companions.focus_or_launch(settings.browser)
  end)
end
binds.leader("t", "Team manager", panel("teamManager"))
binds.leader("l", "Classes", panel("classAssigner"))
binds.leader("n", "Name clients", panel("teamManager"))
binds.leader("g", "Show or hide Ganymède", ganymede.toggle)
binds.leader("h", "Treasure hunt", function()
  companions.focus_or_launch(settings.hunt)
end)
binds.leader("m", "Gathering route", function()
  companions.focus_or_launch(settings.route)
end)
binds.leader("r", "Guide resources for the team", function()
  companions.focus_or_launch(settings.resources)
end)
binds.leader("semicolon", "Close the focused client", function()
  hl.dispatch(hl.dsp.window.close())
end)
if settings.copy_settings then
  binds.leader("p", "Copy settings to every account", function()
    hl.exec_cmd(settings.copy_settings.command)
  end)
end
if settings.swap.enable then
  -- Picking the name region and learning characters stay out of the menu: a
  -- stray key must not cost the turn calibration.
  binds.leader("s", "Turn swap on/off", swap.toggle)
  binds.leader("f", "Fight markers", nil, {
    { key = "s", desc = "Mark fight start (Choose Challenges)", action = function() swap.mark("start") end },
    { key = "e", desc = "Mark fight end (Fight Over)", action = function() swap.mark("end") end },
    { key = "i", desc = "Check the markers against the screen", action = swap.check },
    { key = "t", desc = "Hide Ganymède in fights on/off", action = swap.toggle_fight },
    { key = "c", desc = "Clear fight markers", action = swap.unmark },
  })
end

for _, module in ipairs(settings.extra_modules) do
  require(module)
end

binds.install_leader(keys.leader)

hl.on("hyprland.start", function()
  if settings.panels.enable then
    panels.start()
  end
end)

return api
