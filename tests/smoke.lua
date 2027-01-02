-- Loads the module under a stub `hl` and drives a few events: catches load
-- errors and broken handlers without a running Hyprland.
--   lua tests/smoke.lua <lua dir>
package.path = arg[1] .. "/?.lua;" .. arg[1] .. "/?/init.lua;" .. package.path

local state = os.tmpname()
os.remove(state)
os.execute("mkdir -p " .. state .. "/dofus-hypr")
local f = assert(io.open(state .. "/dofus-hypr/team.json", "w"))
f:write('{"title_prefix":"Dofus ","selected":"a","teams":{"a":["One","Two","Three"]},"mains":{"a":"Two"}}')
f:close()

package.loaded["dofus.settings"] = {
  title_prefix = "Dofus ",
  workspace = "dofus",
  binds = { members = { "F1", "F2" }, next = { "F22" }, previous = { "F23" }, leader = "SUPER + d", super = "SUPER", swallow_super = true },
  hunt = { command = "true", class = "Dofus-Hunt" },
  route = { command = "open-route", class = "Dofus-Route" },
  resources = { command = "open-resources", class = "Dofus-Resources" },
  swap = { enable = true },
  ganymede = { follow_clients = true },
  audio = { follow_focus = true },
  panels = { enable = false, qs = "true", start = "true" },
  extra_modules = {},
  bin = { dofus_name = "true", dofus_audio = "true", dofus_swap = "true", ganymede = "true" },
}
local real_getenv = os.getenv
os.getenv = function(k)
  if k == "XDG_STATE_HOME" then
    return state
  end
  return real_getenv(k)
end

local handlers, binds, submaps, executed, dispatched = {}, {}, {}, {}, {}
local windows, timers = {}, {}
local menus, menu = {}, nil
local active

-- Groups as Hyprland's Lua objects: members in tab order, add at an index.
local Group = {}
Group.__index = Group
function Group:add(w, index)
  table.insert(self.members, index or #self.members + 1, w)
  w.group = self
end
function Group:remove(w)
  for i, m in ipairs(self.members) do
    if m == w then
      table.remove(self.members, i)
    end
  end
  w.group = nil
end
local function find(address)
  for _, w in ipairs(windows) do
    if "address:" .. w.address == address then
      return w
    end
  end
end
local function dsp(name)
  return function(arg)
    return { dsp = name, arg = arg }
  end
end
hl = {
  on = function(event, fn)
    handlers[event] = handlers[event] or {}
    table.insert(handlers[event], fn)
  end,
  bind = function(key, fn, opts)
    binds[key] = fn
    if menu then
      menus[menu][key] = fn
    end
    return { set_enabled = function() end }
  end,
  define_submap = function(name, _, fn)
    submaps[name] = true
    menus[name] = {}
    local outer = menu
    menu = name
    fn()
    menu = outer
  end,
  exec_cmd = function(cmd)
    table.insert(executed, cmd)
  end,
  dispatch = function(d)
    table.insert(dispatched, d)
    if d.dsp == "group.toggle" then
      local w = find(d.arg.window)
      local g = setmetatable({ members = {} }, Group)
      g:add(w)
    end
  end,
  get_window = find,
  timer = function(fn)
    table.insert(timers, fn)
  end,
  get_active_window = function()
    return active
  end,
  get_windows = function(filter)
    local out = {}
    for _, w in ipairs(windows) do
      if not (filter and filter.class) or w.class == filter.class then
        table.insert(out, w)
      end
    end
    return out
  end,
  get_monitors = function()
    return { { name = "DP-1", x = 0, y = 0, width = 2560, height = 1440 } }
  end,
  get_workspace = function()
    return nil
  end,
  window_rule = function() end,
  workspace_rule = function() end,
  dsp = setmetatable({
    group = { next = dsp("group.next"), prev = dsp("group.prev"), toggle = dsp("group.toggle") },
    window = setmetatable({}, { __index = function(_, k) return dsp("window." .. k) end }),
  }, { __index = function(_, k) return dsp(k) end }),
}
local function emit(event, ...)
  for _, fn in ipairs(handlers[event] or {}) do
    fn(...)
  end
end

require("dofus")

local function run_timers()
  local pending = timers
  timers = {}
  for _, fn in ipairs(pending) do
    fn()
  end
end
local function window(class, title, pid, ws)
  local w = { class = class, title = title, pid = pid, address = "0x" .. pid, at = { 0, 0 }, size = { 800, 600 },
    monitor = { name = "DP-1" }, workspace = ws and { name = ws } or nil }
  table.insert(windows, w)
  return w
end
local function client(title, pid, ws)
  return window("Dofus.x64", title, pid, ws or "dofus")
end
local function titles(g)
  local out = {}
  for _, m in ipairs(g.members) do
    out[#out + 1] = m.title
  end
  return table.concat(out, ",")
end

local three = client("Dofus Three", 103)
emit("window.open", three)
assert(three.group == nil, "a lone client stays ungrouped")
local one = client("Dofus One", 101)
emit("window.open", one)
local group = one.group
assert(group and three.group == group, "the second client seeds the group")
assert(titles(group) == "Dofus One,Dofus Three", "seeded in team order: " .. titles(group))

local two = client("Dofus Two", 102)
emit("window.open", two)
assert(titles(group) == "Dofus One,Dofus Two,Dofus Three", "a joiner takes its team position: " .. titles(group))

local stranger = client("Dofus", 109)
emit("window.open", stranger)
assert(titles(group):find("Dofus,") == nil and group.members[#group.members] == stranger, "an unnamed client goes last")

local late = client("Dofus Late", 110)
late.workspace = nil
emit("window.open", late)
assert(late.group == nil, "a client not yet placed waits")
late.workspace = { name = "dofus" }
run_timers()
assert(late.group == group, "and joins once it is placed")

local elsewhere = client("Dofus Away", 111, "other")
emit("window.open", elsewhere)
run_timers()
assert(elsewhere.group == nil, "a client on another workspace stays out")

local shell = window("kitty", "zsh", 200, "dofus")
group:add(shell)
emit("window.open", shell)
assert(shell.group == group, "no group change inside the event")
run_timers()
assert(shell.group == nil and two.group == group, "a foreign window leaves the clients' group a tick later")

active = three
emit("window.active", three)
assert(executed[#executed]:find("103"), "focus makes the client audible")

binds["F2"]()
local focus = dispatched[#dispatched]
assert(focus.dsp == "focus" and focus.arg.window:find("Two"), "F2 reaches the second present member")

active = { class = "kitty", title = "zsh" }
binds["F1"]()
assert(dispatched[#dispatched].dsp == "send_shortcut", "keys pass through off a client")

assert(submaps.dofus and submaps["dofus-f"], "the leader menu and its fight submenu exist")
for _, key in ipairs({ "s", "e", "i", "t", "c" }) do
  assert(menus["dofus-f"][key], "the fight submenu has " .. key)
end
menus["dofus-f"].s()
assert(executed[#executed]:find("mark start", 1, true), "f s marks the fight start")
menus.dofus.m()
assert(executed[#executed] == "open-route", "m opens the gathering route")
do
  local open, started = window("Dofus-Route", "Dofus route", 301), #executed
  menus.dofus.m()
  assert(#executed == started, "m starts no second route")
  assert(dispatched[#dispatched].arg.window == "address:" .. open.address, "but focuses the open one")
  table.remove(windows)
end
menus.dofus.r()
assert(executed[#executed] == "open-resources", "r opens the resource list")
do
  local list = window("Dofus-Resources", "Dofus resources", 300)
  list.at, list.size = { 40, 50 }, { 300, 500 }
  active = list
  emit("window.close", list)
  local saved = require("dofus.store").define("resources"):get("geometry")
  assert(saved and saved.at[1] == 40, "the resource list's place is remembered")
  table.remove(windows)
  active = { class = "kitty", title = "zsh" }
end
for name, keys in pairs(menus) do
  local before = #executed
  for key, fn in pairs(keys) do
    fn()
  end
  for i = before + 1, #executed do
    assert(not executed[i]:find("calibrate") and not executed[i]:find(" learn"), name .. " never touches turn calibration")
  end
end
assert(require("dofus.common").main() == "Two", "main comes from the team state")

-- Panels: a toggle starts them when none answers, and replaces an old build.
do
  local panels, conf = require("dofus.panels"), package.loaded["dofus.settings"].panels
  local fake = state .. "/qs"
  local f = assert(io.open(fake, "w"))
  f:write(([[#!/bin/sh
echo "$*" >> %s/log
case "$*" in
  *ipc*) [ -e %s/up-$1 ] ;;
  *kill*) rm -f %s/up-$1 ;;
  *) touch %s/up-$1 ;;
esac
]]):format(state, state, state, state))
  f:close()
  os.execute("chmod +x " .. fake)
  local function toggle(build)
    os.remove(state .. "/log")
    conf.enable, conf.qs = true, fake .. " " .. build
    conf.start = "env FONT='A B' " .. conf.qs
    panels.toggle("teamManager")
    os.execute(executed[#executed])
    local log = assert(io.open(state .. "/log"))
    local text = log:read("*a"):gsub("\n", ";")
    log:close()
    return text
  end
  local call, start = " ipc call teamManager toggle;", " --no-duplicate --daemonize;"
  local got = toggle("one")
  assert(got == "one" .. call .. "one" .. start .. "one" .. call, "a toggle starts missing panels: " .. got)
  got = toggle("one")
  assert(got == "one" .. call, "and only calls running ones: " .. got)
  got = toggle("two")
  assert(got == "two" .. call .. "one kill;two" .. start .. "two" .. call, "a new build replaces the old: " .. got)
end

os.execute("rm -rf " .. state)
print("smoke: ok")
