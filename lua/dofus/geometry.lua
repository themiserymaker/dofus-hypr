-- Remembered window geometry: saved on close, restored on open while its
-- monitor is still connected.
local M = {}

---{ at, size, monitor } for a live window, or nil.
---@param w table
function M.of(w)
  if not w or not w.at or not w.size or not w.monitor then
    return nil
  end
  local x, y = w.at.x or w.at[1], w.at.y or w.at[2]
  local width, height = w.size.x or w.size[1], w.size.y or w.size[2]
  local monitor = type(w.monitor) == "string" and w.monitor or w.monitor.name
  if not (x and y and width and height and monitor) then
    return nil
  end
  return { at = { x, y }, size = { width, height }, monitor = monitor }
end

---Connected monitors by name, as boxes.
function M.monitors()
  local boxes = {}
  for _, mon in ipairs(hl.get_monitors() or {}) do
    boxes[mon.name] = { x = mon.x or 0, y = mon.y or 0, w = mon.width or 0, h = mon.height or 0 }
  end
  return boxes
end

---Move and resize `w`. Size first: a resize keeps the centre, so resizing
---after the move would shift the corner off the saved spot.
---@param w table
---@param g { at: integer[], size: integer[] }
function M.apply(w, g)
  local target = "address:" .. w.address
  hl.dispatch(hl.dsp.window.resize({ window = target, x = g.size[1], y = g.size[2] }))
  hl.dispatch(hl.dsp.window.move({ window = target, x = g.at[1], y = g.at[2] }))
end

return M
