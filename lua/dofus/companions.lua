-- The Dofus browser and the treasure hunt: one window each, focused where it
-- is or started when missing. The hunt window remembers its geometry.
local geometry = require("dofus.geometry")
local settings = require("dofus.settings")
local Store = require("dofus.store")

local M = {}

local hunt_store = Store.define("hunt")

local function find(class)
  return hl.get_windows({ class = "^" .. class .. "$" })[1]
end

---Focus the app's window, or start it.
---@param app { command: string, class: string }
function M.focus_or_launch(app)
  local w = find(app.class)
  if w then
    hl.dispatch(hl.dsp.focus({ window = "address:" .. w.address }))
  else
    hl.exec_cmd(app.command)
  end
end

hl.on("window.open", function(w)
  if w.class ~= settings.hunt.class then
    return
  end
  local saved = hunt_store:get("geometry")
  if saved and geometry.monitors()[saved.monitor] then
    geometry.apply(w, saved)
  end
end)

hl.on("window.close", function(w)
  if w.class == settings.hunt.class then
    local g = geometry.of(w)
    if g then
      hunt_store:set({ geometry = g })
    end
  end
end)

return M
