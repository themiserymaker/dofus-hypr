-- What extra modules (programs.dofus-hypr.extraModules) get to build on:
-- the team, the clients, Dofus-only keys and leader entries.
local binds = require("dofus.binds")
local common = require("dofus.common")
local notify = require("dofus.notify")
local team = require("dofus.team")

local M = {}

M.team = common.team
M.main = common.main
M.selected = common.selected
M.title_of = common.title_of
M.prefix = common.prefix
M.on_client = common.on_client
M.detached = common.detached
M.present_titles = team.present_titles
M.focus = team.focus
M.notify = notify.send

---A key that acts on a Dofus client and passes through elsewhere.
M.bind = binds.client

---An entry in the leader menu.
M.leader = binds.leader

---@type fun()? what a middle click on a client does; unset passes it on
M.middle_click = nil

return M
