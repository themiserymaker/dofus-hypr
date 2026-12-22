-- Only the focused client is heard: every client plays each sound itself, so
-- a full team plays it eight times. Focus leaving Dofus changes nothing.
local common = require("dofus.common")
local settings = require("dofus.settings")

local M = {}

---@type integer? pid of the client last made audible
M.audible = nil

hl.on("window.active", function(w)
  if not common.is_client(w) or not w.pid or w.pid == M.audible then
    return
  end
  M.audible = w.pid
  hl.exec_cmd(("%s %d"):format(settings.bin.dofus_audio, w.pid))
end)

-- A new client starts unmuted: forget who is audible, so the next focus
-- applies the rule even to the client already in front.
hl.on("window.open", function(w)
  if common.is_client(w) then
    M.audible = nil
  end
end)

return M
