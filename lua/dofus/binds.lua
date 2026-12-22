-- Keys that act only on a Dofus client and reach any other window unchanged,
-- and the leader menu for management actions.
local common = require("dofus.common")

local M = {}

---@type { key: string, desc: string, action: function, entries?: table }[]
M.entries = {}

---A key that runs `action` on a Dofus client and is passed through anywhere
---else, so other apps never notice it.
---@param key string e.g. "F1", "SUPER + F10", "mouse:274"
---@param action fun()
---@param desc string
---@param opts? { mods?: string, send_key?: string, mouse?: boolean }
function M.client(key, action, desc, opts)
  opts = opts or {}
  return hl.bind(key, function()
    if common.on_client() then
      action()
    elseif opts.mouse then
      hl.dispatch(hl.dsp.pass({ window = "activewindow" }))
    else
      hl.dispatch(hl.dsp.send_shortcut({
        mods = opts.mods or "",
        key = opts.send_key or key,
        window = "activewindow",
      }))
    end
  end, { description = desc, non_consuming = opts.mouse })
end

---Add an entry to the leader menu. `entries` makes it a nested menu.
---@param key string
---@param desc string
---@param action? fun()
---@param entries? table[]
function M.leader(key, desc, action, entries)
  table.insert(M.entries, { key = key, desc = desc, action = action, entries = entries })
end

local function define(name, entries)
  hl.define_submap(name, "reset", function()
    for _, e in ipairs(entries) do
      if e.entries then
        local child = name .. "-" .. e.key
        define(child, e.entries)
        hl.bind(e.key, function()
          hl.dispatch(hl.dsp.submap(child))
        end, { description = e.desc .. "…" })
      else
        hl.bind(e.key, function()
          hl.dispatch(hl.dsp.submap("reset"))
          e.action()
        end, { description = e.desc })
      end
    end
    hl.bind("escape", function()
      hl.dispatch(hl.dsp.submap("reset"))
    end, { description = "Leave" })
  end)
end

---Create the leader menu from every registered entry; called once, last.
---@param leader string the key that opens it
function M.install_leader(leader)
  define("dofus", M.entries)
  hl.bind(leader, function()
    hl.dispatch(hl.dsp.submap("dofus"))
  end, { description = "Dofus…" })
end

return M
