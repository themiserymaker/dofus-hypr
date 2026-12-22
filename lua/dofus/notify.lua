-- Desktop notifications through notify-send.
local M = {}

---@param title string
---@param body? string
function M.send(title, body)
  hl.exec_cmd(("notify-send -a Dofus %q %q"):format(title, body or ""))
end

return M
