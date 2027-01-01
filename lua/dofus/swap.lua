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

---Run a dofus-swap command detached, log it, and notify with what it said.
---@param args string
---@param title string
---@param full? boolean show all of its output, not only the last line
---@param note? string added below the output
local function report(args, title, full, note)
  local script = ([[out=$(%s %s 2>&1); code=$?; printf "%%s\n" "$out" >> "$1"
%s
if [ $code = 3 ]; then exit 0; fi # cancelled
if [ $code = 0 ]; then notify-send -a Dofus "$2" "$out$3"
else notify-send -a Dofus -u critical "$2 failed" "$out"; fi]]):format(
    settings.bin.dofus_swap,
    args,
    full and "" or [[out=$(printf "%s\n" "$out" | tail -n 1)]]
  )
  hl.exec_cmd(
    ("mkdir -p %q; setsid sh -c '%s' _ %q %q '%s' </dev/null &"):format(
      Store.root(),
      script,
      LOG,
      title,
      note and "\n" .. note or ""
    )
  )
end

---Drag a box around the fight start or end marker.
---@param kind "start"|"end"
function M.mark(kind)
  report("mark " .. kind, "Fight " .. kind .. " marker")
end

function M.unmark()
  report("unmark all", "Fight markers")
end

---Switch hiding Ganymède in fights, keeping the markers.
function M.toggle_fight()
  report("fight toggle", "Fight markers")
end

---Is a marker on screen right now, and is anything watching for it?
function M.check()
  report("check", "Fight markers", true, "Detector: " .. (running() and "running" or "stopped, start it with turn swap"))
end

return M
