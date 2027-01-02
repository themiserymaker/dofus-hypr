-- The Dofus browser and the terminal helpers (treasure hunt, gathering route,
-- resource list): one window each, focused where it is or started when missing.
-- The helpers remember their geometry.
local geometry = require("dofus.geometry")
local settings = require("dofus.settings")
local Store = require("dofus.store")

local M = {}

-- Window class -> where its geometry is kept.
local stores = {
  [settings.hunt.class] = Store.define("hunt"),
  [settings.route.class] = Store.define("route_window"),
  [settings.resources.class] = Store.define("resources"),
}

-- The filter compares the whole class; unlike a window rule's it is no regex.
local function find(class)
  return hl.get_windows({ class = class })[1]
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
  local store = stores[w.class]
  if not store then
    return
  end
  local saved = store:get("geometry")
  if saved and geometry.monitors()[saved.monitor] then
    geometry.apply(w, saved)
  end
end)

hl.on("window.close", function(w)
  local store = stores[w.class]
  if store then
    local g = geometry.of(w)
    if g then
      store:set({ geometry = g })
    end
  end
end)

return M
