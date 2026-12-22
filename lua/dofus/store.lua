-- JSON documents under $XDG_STATE_HOME/dofus-hypr, shared with the panels and
-- the turn detector. Writes are atomic; reads are cached until the file changes.
local json = require("dofus.json")

local M = {}

---@return string
function M.root()
  local state = os.getenv("XDG_STATE_HOME") or (os.getenv("HOME") .. "/.local/state")
  return state .. "/dofus-hypr"
end

local function read_file(path)
  local f = io.open(path, "r")
  if not f then
    return nil
  end
  local data = f:read("*a")
  f:close()
  return data
end

local function atomic_write(path, text)
  local dir = path:match("^(.*)/[^/]+$")
  os.execute(("mkdir -p %q"):format(dir))
  local tmp = path .. ".tmp"
  local f = io.open(tmp, "w")
  if not f then
    return false
  end
  f:write(text)
  f:close()
  return os.rename(tmp, path) ~= nil
end

local Handle = {}
Handle.__index = Handle

---The document, reread only when the file's text changed.
---@return table
function Handle:data()
  local raw = read_file(self.path)
  if raw and raw ~= self._raw then
    local ok, decoded = pcall(json.decode, raw)
    if ok and type(decoded) == "table" then
      self._data, self._raw = decoded, raw
    end
  end
  return self._data or {}
end

---A nested value: `store:get("teams", "pioneer")`.
function Handle:get(...)
  local v = self:data()
  for i = 1, select("#", ...) do
    if type(v) ~= "table" then
      return nil
    end
    v = v[select(i, ...)]
  end
  return v
end

---Merge top-level keys into the document and write it.
---@param patch table
function Handle:set(patch)
  local data = self:data()
  for k, v in pairs(patch) do
    data[k] = v
  end
  local text = json.encode(data) .. "\n"
  if atomic_write(self.path, text) then
    self._data, self._raw = data, text
  end
end

---A handle on `<root>/<name>.json`.
---@param name string
function M.define(name)
  return setmetatable({ path = M.root() .. "/" .. name .. ".json" }, Handle)
end

return M
