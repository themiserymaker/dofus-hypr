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

-- Grouping is decided here, when a client opens or changes workspace, not by
-- a window rule: a rule made every client a group of one before it was
-- placed, and joining those meant taking a window out of a group inside an
-- event, where Hyprland's layout asserts and the session goes down. Clients
-- sharing a workspace form one group: the first two seed it, later ones join
-- at their team position. Nothing is removed from a group inside an event.

local function workspace_of(w)
  return w and w.workspace and w.workspace.name
end

local function fresh(w)
  return w and hl.get_window("address:" .. w.address) or nil
end

---Position in the selected team; clients not in it come after.
local function rank(w)
  for i, name in ipairs(common.team()) do
    if w.title == common.title_of(name) then
      return i
    end
  end
  return math.huge
end

local function by_rank(a, b)
  local ra, rb = rank(a), rank(b)
  if ra ~= rb then
    return ra < rb
  end
  return a.address < b.address
end

---Put the client `w` into its workspace's group, seeding it if needed.
---@param w HL.Window
function M.place(w)
  w = fresh(w)
  local ws = workspace_of(w)
  if not (common.is_client(w) and ws) or w.group then
    return
  end
  local target, loose = nil, { w }
  for _, other in ipairs(hl.get_windows({ class = common.CLASS })) do
    if other.address ~= w.address and workspace_of(other) == ws then
      if not other.group then
        loose[#loose + 1] = other
      elseif not target or #M.members(other.group) > #M.members(target.group) then
        target = other
      end
    end
  end

  if target then
    local members = M.members(target.group)
    local index = #members + 1
    for i, m in ipairs(members) do
      if by_rank(w, m) then
        index = i
        break
      end
    end
    pcall(function()
      target.group:add(w, index)
    end)
  elseif #loose > 1 then
    table.sort(loose, by_rank)
    hl.dispatch(hl.dsp.group.toggle({ window = "address:" .. loose[1].address }))
    local anchor = fresh(loose[1])
    if anchor and anchor.group then
      for i = 2, #loose do
        local m = fresh(loose[i])
        if m and not m.group and workspace_of(m) == ws then
          pcall(function()
            anchor.group:add(m)
          end)
        end
      end
    end
  end
end

---A window that isn't a client but ended up in the clients' group (auto_group
---adds what opens while the group has focus) leaves it, a tick later.
---@param w HL.Window
local function eject(w)
  local address = w.address
  hl.timer(function()
    local live = hl.get_window("address:" .. address)
    if not (live and live.group) or common.is_client(live) then
      return
    end
    for _, m in ipairs(M.members(live.group)) do
      if common.is_client(m) then
        pcall(function()
          live.group:remove(live)
        end)
        return
      end
    end
  end, { timeout = 1, type = "oneshot" })
end

local function arrived(w)
  if not w then
    return
  end
  if not common.is_client(w) then
    eject(w)
    return
  end
  M.place(w)
  -- A window isn't always placed on its workspace yet when it opens.
  local address = w.address
  hl.timer(function()
    M.place({ address = address })
  end, { timeout = 300, type = "oneshot" })
end

hl.on("window.open", arrived)
hl.on("window.move_to_workspace", arrived)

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
