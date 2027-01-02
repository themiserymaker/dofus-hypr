-- Window rules: clients on the Dofus workspace, rendering behind the front
-- tab (team.lua groups them); the launcher's overlay, the browser and
-- the terminal helpers beside them.
local common = require("dofus.common")
local settings = require("dofus.settings")

local ws = "name:" .. settings.workspace

hl.window_rule({
  match = { initial_class = common.CLASS },
  workspace = ws,
  content = "game",
  opacity = "1.0 override",
  no_anim = true,
  render_unfocused = true,
  suppress_event = "fullscreen",
})

hl.window_rule({
  match = { class = "Ankama Launcher", title = "overlay" },
  workspace = ws,
  float = true,
  center = true,
  group = "barred",
})

if settings.browser then
  hl.window_rule({
    match = { initial_class = settings.browser.class },
    workspace = ws,
    group = "barred",
  })
end

-- Narrow columns beside the game, sized by the monitor so they fit a laptop.
for _, app in ipairs({ settings.hunt, settings.route, settings.resources }) do
  hl.window_rule({
    match = { class = app.class },
    float = true,
    size = { "monitor_w * 0.18", "monitor_h * 0.6" },
  })
end

-- Ganymède and its popups (same class) float over the group; the guide itself
-- never takes focus on open, a popup must, to be typed into.
local GANYMEDE = "(?i)ganymede|com\\.ganymede\\.ganymede-app"
hl.window_rule({
  match = { class = GANYMEDE },
  workspace = ws,
  float = true,
  opacity = "1.0 override",
  no_anim = true,
})
hl.window_rule({
  match = { class = GANYMEDE, title = "Ganymède" },
  no_initial_focus = true,
})

-- dofus-swap's question before it replaces turn calibration.
hl.window_rule({
  match = { class = "(?i).*zenity", title = "Dofus turn swap" },
  float = true,
  center = true,
  group = "barred",
})

if settings.monitor then
  hl.workspace_rule({ workspace = ws, monitor = settings.monitor })
end
