-- Start and stop the turn detector, and mark the fight screens it watches.
-- It runs detached, logs next to the team state, and reads the roster itself.
local notify = require("dofus.notify")
local settings = require("dofus.settings")
local Store = require("dofus.store")

local M = {}

local LOG = Store.root() .. "/swap.log"
local PATTERN = "dofus_swap\\.py run"

local function running()
  local h = io.popen("pgrep -f '" .. PATTERN .. "' >/dev/null 2>&1; echo $?")
  if not h then
    return false
  end
  local code = h:read("*n")
  h:close()
  return code == 0
end

function M.toggle()
  if running() then
    hl.exec_cmd("pkill -f '" .. PATTERN .. "'")
    notify.send("Turn swap off")
    return
  end
  hl.exec_cmd(("mkdir -p %q; setsid %s run >> %q 2>&1 </dev/null &"):format(Store.root(), settings.bin.dofus_swap, LOG))
  notify.send("Turn swap on")
end

---Drag a box around the fight start or end marker.
---@param kind "start"|"end"
function M.mark(kind)
  hl.exec_cmd(
    ("setsid sh -c '%s mark %s >> %q 2>&1 && notify-send -a Dofus \"Fight %s marked\" || notify-send -a Dofus -u critical \"Marking failed\" \"See swap.log\"' </dev/null &"):format(
      settings.bin.dofus_swap,
      kind,
      LOG,
      kind
    )
  )
end

function M.unmark()
  hl.exec_cmd(("%s unmark all"):format(settings.bin.dofus_swap))
end

return M
