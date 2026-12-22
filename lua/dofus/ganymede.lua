-- Ganymède, the quest guide: opens with the first client and closes with the
-- last, remembers where it was left, and hides during fights (the turn
-- detector calls set_hidden). Its popups share its class and are left alone.
local common = require("dofus.common")
local geometry = require("dofus.geometry")
local settings = require("dofus.settings")
local Store = require("dofus.store")

local M = {}

M.TITLE = "Ganymède"
M.DEFAULT_SIZE = { 325, 450 }
M.MARGIN = 20
M.STASH = "special:dofus-stash"

local store = Store.define("ganymede")

---@param w table?
function M.is_ganymede(w)
  return w ~= nil and ((w.class or ""):lower():find("ganymede", 1, true) ~= nil or w.title == M.TITLE)
end

---The guide itself, not one of its popups.
---@param w table?
function M.is_main(w)
  return M.is_ganymede(w) and w.title == M.TITLE
end

local function find_main()
  for _, w in ipairs(hl.get_windows()) do
    if M.is_main(w) then
      return w
    end
  end
  return nil
end

---The saved spot, else the top-right corner of the Dofus workspace's monitor.
local function placement()
  local saved = store:get("geometry")
  local monitors = geometry.monitors()
  if saved and monitors[saved.monitor] then
    return saved
  end
  local ws = hl.get_workspace("name:" .. settings.workspace)
  local mon = ws and ws.monitor and monitors[ws.monitor.name]
  if not mon then
    return nil
  end
  local size = (saved and saved.size) or M.DEFAULT_SIZE
  return { size = size, at = { mon.x + mon.w - size[1] - M.MARGIN, mon.y + M.MARGIN } }
end

local function restore(w)
  local g = placement()
  if g then
    geometry.apply(w, g)
  end
end

local function save(w)
  local g = geometry.of(w)
  if g then
    store:set({ geometry = g })
  end
end

---Hide (true) or show (false) the guide; idempotent.
---@param want boolean
function M.set_hidden(want)
  local w = find_main()
  if not w then
    return nil
  end
  local hidden = w.workspace ~= nil and w.workspace.name == M.STASH
  if hidden == want then
    return "unchanged"
  end
  if want then
    save(w)
    hl.dispatch(hl.dsp.window.move({ window = "address:" .. w.address, workspace = M.STASH, follow = false }))
    return "hidden"
  end
  hl.dispatch(hl.dsp.window.move({ window = "address:" .. w.address, workspace = "name:" .. settings.workspace, follow = false }))
  restore(w)
  return "shown"
end

function M.toggle()
  local w = find_main()
  if w then
    M.set_hidden(not (w.workspace ~= nil and w.workspace.name == M.STASH))
  end
end

local function client_count()
  return #hl.get_windows({ class = common.CLASS })
end

hl.on("window.open", function(w)
  if M.is_main(w) then
    restore(w)
  elseif settings.ganymede.follow_clients and common.is_client(w) and client_count() == 1 and not find_main() then
    hl.exec_cmd(settings.bin.ganymede .. " run")
  end
end)

hl.on("window.close", function(w)
  if M.is_main(w) then
    save(w)
  elseif settings.ganymede.follow_clients and common.is_client(w) then
    -- The closing client may still be listed.
    if client_count() <= 1 then
      for _, g in ipairs(hl.get_windows()) do
        if M.is_ganymede(g) then
          hl.dispatch(hl.dsp.window.close({ window = "address:" .. g.address }))
        end
      end
    end
  end
end)

return M
