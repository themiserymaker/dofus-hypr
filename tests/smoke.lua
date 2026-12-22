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
local windows = {}
local active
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
    return { set_enabled = function() end }
  end,
  define_submap = function(name, _, fn)
    submaps[name] = true
    fn()
  end,
  exec_cmd = function(cmd)
    table.insert(executed, cmd)
  end,
  dispatch = function(d)
    table.insert(dispatched, d)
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
    group = { next = dsp("group.next"), prev = dsp("group.prev") },
    window = setmetatable({}, { __index = function(_, k) return dsp("window." .. k) end }),
  }, { __index = function(_, k) return dsp(k) end }),
}
local function emit(event, ...)
  for _, fn in ipairs(handlers[event] or {}) do
    fn(...)
  end
end

require("dofus")

local group = { members = {} }
function group:add(w)
  table.insert(self.members, w)
  w.group = self
end
local function client(title, pid)
  local w = { class = "Dofus.x64", title = title, pid = pid, address = "0x" .. pid, at = { 0, 0 }, size = { 800, 600 }, monitor = { name = "DP-1" } }
  table.insert(windows, w)
  return w
end

local one = client("Dofus One", 101)
one.group = group
table.insert(group.members, one)
emit("window.open", one)
local three = client("Dofus Three", 103)
emit("window.open", three)
assert(three.group == group, "a later client joins the group")

active = three
emit("window.active", three)
assert(executed[#executed]:find("103"), "focus makes the client audible")

binds["F2"]()
local focus = dispatched[#dispatched]
assert(focus.dsp == "focus" and focus.arg.window:find("Three"), "F2 reaches the second present member")

active = { class = "kitty", title = "zsh" }
binds["F1"]()
assert(dispatched[#dispatched].dsp == "send_shortcut", "keys pass through off a client")

assert(submaps.dofus and submaps["dofus-f"], "the leader menu and its fight submenu exist")
assert(require("dofus.common").main() == "Two", "main comes from the team state")

os.execute("rm -rf " .. state)
print("smoke: ok")
