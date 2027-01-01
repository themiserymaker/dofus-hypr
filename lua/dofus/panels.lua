-- The Quickshell panels: started with Hyprland, and again by a toggle that
-- finds none running. Quickshell finds an instance by its config path, a store
-- path that changes with every update, so after a rebuild the one still
-- running cannot be reached until it is replaced.
local settings = require("dofus.settings")
local Store = require("dofus.store")

local M = {}

---Shell lines that start the panels, stopping those of an earlier build.
local function start_lines()
  return ([[
mkdir -p %q; cd %q || exit 1
old=$(cat panels.cmd 2>/dev/null)
if [ -n "$old" ] && [ "$old" != %q ]; then $old kill >/dev/null 2>&1; fi
printf '%%s' %q > panels.cmd
%s --no-duplicate --daemonize >> panels.log 2>&1 </dev/null]]):format(
    Store.root(),
    Store.root(),
    settings.panels.qs,
    settings.panels.qs,
    settings.panels.start
  )
end

function M.start()
  hl.exec_cmd(start_lines())
end

---@param name string the panel's IPC target
function M.toggle(name)
  local call = ("%s ipc call %s toggle"):format(settings.panels.qs, name)
  if not settings.panels.enable then
    hl.exec_cmd(call)
    return
  end
  hl.exec_cmd(([[
%s >/dev/null 2>&1 && exit
%s
for _ in 1 2 3 4 5 6 7 8 9 10; do
  %s >/dev/null 2>&1 && exit
  sleep 0.3
done
notify-send -a Dofus -u critical "Panels did not start" "See panels.log in %s"]]):format(call, start_lines(), call, Store.root()))
end

return M
