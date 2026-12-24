-- Test: the OneWorld Hub must not use a map floor (vBase / wBase) after it
-- reloads it.
--
-- obj.reload() replaces the object with a new one under the same GUID and
-- returns the new one. The Hub threw that away and went on calling the old
-- handle (vBase.call("SetUIText") straight after vBase.reload()). TTS 14.x let
-- that slide; under TTS 2.0 the old handle can already be gone, and a map
-- switch errors partway through. Here the old handle raises on any use after
-- reload, and the test checks that NoBase, a map switch (cbGetBase) and both
-- Parent View branches finish, and that SetUIText reaches the new vBase.
--
-- Run: lua hub_reload_runtime.lua <hub-55c90c.lua>

local hubPath = arg[1] or error("usage: lua hub_reload_runtime.lua <hub.lua>")

local failures = 0
local function check(cond, msg)
    if not cond then failures = failures + 1; io.stderr:write("FAIL: " .. msg .. "\n") end
end

-- Answers any named field with itself and any numeric index with nil, so an
-- ipairs over it ends at once instead of looping forever.
local Stub = {}
setmetatable(Stub, {
    __index = function(_, k) if type(k) == "number" then return nil end return Stub end,
    __call = function() return Stub end,
})

local OBJECTS = {}
local deadUses = {}
local uiTextCalls = {}

-- A TTS Vector: x/y/z and 1/2/3, and vector + table adds by field.
local VecMeta = {}
local function vec(x, y, z)
    return setmetatable({ x = x, y = y, z = z, [1] = x, [2] = y, [3] = z }, VecMeta)
end
VecMeta.__add = function(a, b)
    return vec(a.x + (b.x or b[1] or 0), a.y + (b.y or b[2] or 0), a.z + (b.z or b[3] or 0))
end

-- A base object. After reload() every method on the old handle records a
-- "dead use" and raises, the way a destroyed TTS object does.
local function makeBase(guid, generation)
    local h = { dead = false, generation = generation, spawning = false }
    local function live(name, f)
        h[name] = function(...)
            if h.dead then
                deadUses[#deadUses + 1] = guid .. "." .. name .. " (generation " .. generation .. ")"
                error("used " .. guid .. "." .. name .. " after reload")
            end
            return f(...)
        end
    end
    live("getGUID", function() return guid end)
    live("getName", function() return "SBx_Test" end)
    live("getDescription", function() return h.description or "" end)
    live("setDescription", function(d) h.description = d end)
    live("setScale", function() end)
    live("getScale", function() return vec(1, 1, 1) end)
    live("setCustomObject", function() end)
    live("getCustomObject", function() return { image = "img" } end)
    live("setPosition", function() end)
    live("getPosition", function() return vec(0, 1, 0) end)
    live("getRotation", function() return vec(0, 0, 0) end)
    live("setRotation", function() end)
    live("getBoundsNormalized", function() return { size = vec(5, 1, 5) } end)
    live("lock", function() end)
    live("getLuaScript", function() return "" end)
    live("call", function(fn, a)
        if fn == "SetUIText" then uiTextCalls[#uiTextCalls + 1] = { guid = guid, gen = generation, text = a } end
        if fn == "round" then return a end
        if fn == "split" then
            local out = {}
            local set = a.separator:gsub("%p", "%%%0")
            for part in a.inputString:gmatch("[^" .. set .. "]+") do out[#out + 1] = part end
            return out
        end
        return nil
    end)
    live("reload", function()
        h.dead = true
        local n = makeBase(guid, generation + 1)
        n.description = h.description
        OBJECTS[guid] = n
        return n
    end)
    OBJECTS[guid] = h
    return h
end

local conditions = {}

local env = {}
for _, n in ipairs({ "string", "table", "math", "os", "ipairs", "pairs", "next", "tostring",
    "tonumber", "type", "select", "error", "assert", "pcall", "print", "unpack", "coroutine" }) do
    env[n] = _G[n]
end
env._G = env
env.getObjectFromGUID = function(g) return OBJECTS[g] end
env.Wait = {
    condition = function(fn, cond, _timeout, onTimeout)
        conditions[#conditions + 1] = { fn = fn, cond = cond, onTimeout = onTimeout }
    end,
    time = function() end,
    frames = function() end,
}
env.broadcastToAll = function() end
env.JSON = { encode = function() return "" end, decode = function() return nil end }
env.WebRequest = Stub
env.Color = Stub
-- An unset global reads as nil, as it does in TTS. (A Stub here sent the Hub
-- round its for-in loops forever.)

-- The Hub is MoonSharp Lua, which accepts "!=" and the lambda "|| expr".
-- Standard Lua accepts neither; rewrite them to "~=" and a plain function.
local src = io.open(hubPath, "r"):read("*a")
src = src:gsub("!=", "~=")
src = src:gsub("||%s*(.-)%s*,", "function() return %1 end,")
assert(load(src, "@" .. hubPath, "t", env))()

-- Run queued Wait.condition callbacks whose condition holds, the way TTS
-- polls them each frame. Only the first round: cbTObj queues its own layout
-- pass, which needs the whole table and is out of scope here.
local function runConditions()
    local queued = conditions
    conditions = {}
    for _, c in ipairs(queued) do
        local ok, ready = pcall(c.cond)
        if ok and ready then
            local ran, err = pcall(c.fn)
            check(ran, "queued callback failed: " .. tostring(err))
        end
    end
end

local function setup()
    OBJECTS = {}
    deadUses = {}
    uiTextCalls = {}
    conditions = {}
    env.vBase = makeBase("vvv111", 1)
    env.wBase = makeBase("www222", 1)
    env.baseVGUID = "vvv111"
    env.baseWGUID = "www222"
    -- The aBag registry: one line per map, the format JotBase writes.
    local registry = ""
    for _, g in ipairs({ "sbx333", "sbx444", "sbx555" }) do
        registry = registry .. "--" .. g .. ",Test,{1.00;1;1.00},{1.00;1;1.00},0,0,2,0,\n"
    end
    env.aBag = { getLuaScript = function() return registry end, setLuaScript = function() end,
        getDescription = function() return "_OW_aBaG_sbx333" end,
        getGUID = function() return "abag00" end }
    env.tZone = Stub
    env.tBag = nil
    env.r1, env.r2, env.r3, env.r90 = 0, 0, 0, 0
    env.CONFIG = { POSITIONS = { WBASE_OFFSET_Z_FACTOR = 1 }, UI_COLORS = Stub,
        IMAGE_ASSETS = { DEFAULT_BASE = "img" }, OBJECT_NAMES = Stub }
    env.treeMap = { [0] = 1, [-1] = 1, [1] = "sbx333" }
    env.self = setmetatable({ getPosition = function() return vec(0, 1, 0) end,
        getGUID = function() return "hub000" end }, { __index = function() return Stub end })
end

local function scenario(name, run)
    setup()
    local ok, err = pcall(run)
    check(ok, name .. ": must not throw: " .. tostring(err))
    runConditions()
    check(#deadUses == 0, name .. ": used a base after reloading it: " .. table.concat(deadUses, ", "))
    check(env.vBase.dead ~= true, name .. ": Hub must hold the new vBase")
    check(env.wBase.dead ~= true, name .. ": Hub must hold the new wBase")
    return ok
end

scenario("NoBase", function() env.NoBase() end)
check(#uiTextCalls == 1 and uiTextCalls[1].gen == 2, "NoBase: SetUIText goes to the reloaded vBase")

scenario("cbGetBase (map switch)", function()
    env.wpx, env.pxy = nil, nil
    local base = makeBase("sbx333", 1)
    env.cbGetBase(base)
end)
check(#uiTextCalls == 1 and uiTextCalls[1].gen == 2 and uiTextCalls[1].text == "Test",
    "map switch: SetUIText goes to the reloaded vBase with the map name")

scenario("ButtonParent leaving parent view", function()
    env.vBaseOn = true
    env.aBase = makeBase("sbx444", 1)
    env.pxy, env.wpx = nil, "www222"
    env.ButtonParent()
end)

scenario("ButtonParent ending parent view", function()
    env.vBaseOn = true
    env.aBase = makeBase("sbx555", 1)
    env.pxy, env.wpx = true, nil
    env.ButtonParent()
end)

if failures == 0 then
    print("ALL CHECKS PASSED")
    os.exit(0)
else
    io.stderr:write(("\n%d CHECK(S) FAILED\n"):format(failures))
    os.exit(1)
end
