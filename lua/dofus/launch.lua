-- Name clients after the selected team as they open. Clients map in the order
-- Unity finishes starting, not spawn order, so dofus-name ranks them by
-- process start time among those started since naming was armed.
local common = require("dofus.common")
local notify = require("dofus.notify")
local settings = require("dofus.settings")

local M = {}

M.armed = false
M.named = 0
---@type integer centiseconds since boot when naming was armed
M.since = 0

local function uptime_cs()
  local f = io.open("/proc/uptime", "r")
  local line = f and f:read("*l") or ""
  if f then
    f:close()
  end
  local s, cs = line:match("^(%d+)%.(%d%d)")
  return s and tonumber(s) * 100 + tonumber(cs) or 0
end

local function quote(s)
  return "'" .. s:gsub("'", "'\\''") .. "'"
end

function M.toggle()
  M.armed = not M.armed
  M.named = 0
  M.since = uptime_cs()
  notify.send(M.armed and "Dofus launch naming on" or "Dofus launch naming off", common.selected())
end

hl.on("window.open", function(w)
  if not M.armed or not common.is_client(w) then
    return
  end
  local team = common.team()
  local names = {}
  for i, name in ipairs(team) do
    names[i] = quote(name)
  end
  hl.exec_cmd(("%s %d %d %s"):format(settings.bin.dofus_name, w.pid, M.since, table.concat(names, " ")))
  M.named = M.named + 1
  if M.named >= #team then
    M.toggle()
  end
end)

return M
