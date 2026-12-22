-- The team state (team.json): pool, ordered teams, the selected one, each
-- team's main character and every character's class. Nix declares it; the
-- panels may edit it until the next switch.
local Store = require("dofus.store")
local settings = require("dofus.settings")

local M = {}

local store = Store.define("team")

M.CLASS = "Dofus.x64"

---@return string
function M.selected()
  return store:get("selected") or ""
end

---The selected team's characters, in turn order.
---@return string[]
function M.team()
  return store:get("teams", M.selected()) or {}
end

---The selected team's main character, or its last member.
---@return string?
function M.main()
  local team = M.team()
  return store:get("mains", M.selected()) or team[#team]
end

---@param name string
---@return string?
function M.class_of(name)
  return store:get("classes", name)
end

---@return string
function M.prefix()
  return store:get("title_prefix") or settings.title_prefix
end

---The window title a character's client carries.
---@param name string
function M.title_of(name)
  return M.prefix() .. name
end

---Is `w` a Dofus client?
---@param w table?
function M.is_client(w)
  return w ~= nil and w.class == M.CLASS
end

---Is the focused window a Dofus client?
function M.on_client()
  return M.is_client(hl.get_active_window())
end

---Run shell lines in one detached shell (sleeps never block the compositor).
---@param lines string[]
function M.detached(lines)
  hl.exec_cmd(table.concat(lines, "\n"))
end

return M
