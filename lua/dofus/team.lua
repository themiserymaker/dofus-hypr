-- The clients as one tab group: focus member N, cycle members, and keep the
-- visible client the focused one.
local common = require("dofus.common")

local M = {}

---The Dofus group, read off any client; nil while none is open.
---@return HL.Group?
function M.group()
  for _, w in ipairs(hl.get_windows({ class = common.CLASS })) do
    if w.group then
      return w.group
    end
  end
  return nil
end

---A group's members as a list (Hyprland hands back a bare window for one).
---@param group HL.Group?
---@return HL.Window[]
function M.members(group)
  local members = group and group.members
  if members == nil then
    return {}
  end
  if members.title then
    return { members }
  end
  return members
end

---Titles of the selected team's members that have a client, in turn order.
---@return string[]
function M.present_titles()
  local open = {}
  for _, w in ipairs(hl.get_windows({ class = common.CLASS })) do
    open[w.title] = true
  end
  local titles = {}
  for _, name in ipairs(common.team()) do
    local title = common.title_of(name)
    if open[title] then
      titles[#titles + 1] = title
    end
  end
  return titles
end

---Focus a client by its exact title, raising its tab.
---@param title string
function M.focus(title)
  local escaped = title:gsub("([%^%$%(%)%.%[%]%*%+%-%?|\\])", "\\%1")
  hl.dispatch(hl.dsp.focus({ window = "title:^" .. escaped .. "$" }))
end

---Focus the Nth team member that has a client: with two clients open, the
---first two keys reach them whatever their team slots are.
---@param i integer
function M.activate(i)
  local title = M.present_titles()[i]
  if title then
    M.focus(title)
  end
end

---Next or previous member, wrapping.
---@param reversed boolean
function M.iterate(reversed)
  hl.dispatch(reversed and hl.dsp.group.prev() or hl.dsp.group.next())
end

-- Every client joins the first one's group. A window rule starts the group;
-- joining is done here because a rule alone let later clients open beside it.
hl.on("window.open", function(w)
  if not common.is_client(w) or w.group then
    return
  end
  for _, other in ipairs(hl.get_windows({ class = common.CLASS })) do
    if other.address ~= w.address and other.group then
      other.group:add(w)
      return
    end
  end
end)

-- A newly focused member takes over a sibling's fullscreen or maximised
-- state, so the visible client is always the focused one (hyprwm#11844).
hl.on("window.active", function(w)
  if not common.is_client(w) or not w.group then
    return
  end
  for _, src in ipairs(M.members(w.group)) do
    if src.address ~= w.address and src.fullscreen and src.fullscreen ~= 0 then
      hl.dispatch(hl.dsp.window.fullscreen_state({
        action = "unset",
        internal = 0,
        client = 0,
        window = "address:" .. src.address,
      }))
      hl.dispatch(hl.dsp.window.fullscreen_state({
        action = "set",
        internal = src.fullscreen,
        client = src.fullscreen_client or src.fullscreen,
        window = "address:" .. w.address,
      }))
      return
    end
  end
end)

return M
