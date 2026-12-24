-- Integration test: inject a mini with the REAL injector and run the REAL
-- script it installs, under the rule TTS 2.0 added on Dec 22, 2026.
--
-- TTS 2.0 Release 11: "During setup, Global can now use setLuaScript() and
-- reload() to put a new script that writes other scripts on a blank piece it
-- just created with spawnObject(). This exception doesn't cover copies of
-- Global or installs by object scripts." So an object script (the injector) may
-- no longer install a script that itself calls setLuaScript. The mini script
-- used to do that when it made its movement token, so injecting a new mini
-- failed. Now the mini asks the injector to install the movement script.
--
-- This loads the injector, runs its real injectToken on a mock mini, loads the
-- script that was installed, picks the mini up (createMoveToken), and checks:
--   * the installed mini script never calls setLuaScript,
--   * the movement token still gets the movement script, installed by the
--     injector,
--   * the movement script never calls setLuaScript either.
--
-- Run: lua inject_runtime.lua <injector-f211ac.lua>

local injectorPath = arg[1] or error("usage: lua inject_runtime.lua <injector.lua>")

local failures = 0
local function check(cond, msg)
    if not cond then failures = failures + 1; io.stderr:write("FAIL: " .. msg .. "\n") end
end

local function readFile(path)
    local f = assert(io.open(path, "r")); local s = f:read("*a"); f:close(); return s
end

-- permissive stub for TTS API calls the scenario does not care about
local Stub = {}
setmetatable(Stub, { __index = function() return Stub end, __call = function() return Stub end })

local STD = { "string", "table", "math", "os", "ipairs", "pairs", "next", "tostring",
    "tonumber", "type", "select", "error", "assert", "pcall", "xpcall", "setmetatable",
    "getmetatable", "rawget", "rawset", "rawequal", "print", "unpack", "coroutine" }

local OBJECTS = {}

local function vec(x, y, z) return { x = x, y = y, z = z, [1] = x, [2] = y, [3] = z } end

-- A TTS object handle. Records every script installed on it, and by whom.
local function makeHandle(guid, name)
    local h = { installs = {}, vars = {} }
    h.getGUID = function() return guid end
    h.getName = function() return name end
    h.getVar = function(k)
        if h.env then return h.env[k] end
        return h.vars[k]
    end
    h.setVar = function(k, v)
        if h.env then h.env[k] = v else h.vars[k] = v end
    end
    h.call = function(fn, a)
        local f = h.env and rawget(h.env, fn)
        if type(f) ~= "function" then error(guid .. " has no function " .. tostring(fn)) end
        return f(a)
    end
    h.getPosition = function() return vec(0, 1, 0) end
    h.getBounds = function() return { center = vec(0, 1, 0), size = vec(1, 2, 1) } end
    h.getScale = function() return vec(1, 1, 1) end
    h.setDescription = function() end
    h.setLock = function() end
    h.setCustomObject = function() end
    h.UI = { setCustomAssets = function() end, getCustomAssets = function() return {} end,
        setXml = function() end, setAttribute = function() end }
    h.reload = function() end
    h.setLuaScript = function(src)
        h.installs[#h.installs + 1] = { src = src, by = CURRENT_SCRIPT }
        h.script = src
    end
    h.getLuaScript = function() return h.script or "" end
    return h
end

-- CURRENT_SCRIPT names whose code is running, so an install can be traced to
-- the object script that made it.
CURRENT_SCRIPT = nil

local spawned = {}

local function loadObject(handle, src)
    local env = {}
    for _, n in ipairs(STD) do env[n] = _G[n] end
    env._G = env
    env.JSON = { decode = function() return nil end, encode = function() return "" end }
    env.getAllObjects = function()
        local t = {}; for _, o in pairs(OBJECTS) do t[#t + 1] = o end; return t
    end
    env.getObjectFromGUID = function(g) return OBJECTS[g] end
    env.Physics = { cast = function() return {} end }
    env.Grid = { sizeX = 1 }
    env.Player = setmetatable({}, { __index = function()
        return { getPointerRotation = function() return 0 end }
    end })
    env.spawnObject = function()
        local t = makeHandle("mv" .. tostring(#spawned + 1), "move token")
        spawned[#spawned + 1] = t
        return t
    end
    env.destroyObject = function() end
    setmetatable(env, { __index = function() return Stub end })
    env.self = handle
    handle.env = env
    handle.script = src
    OBJECTS[handle.getGUID()] = handle

    local chunk = assert(load(src, "@" .. handle.getGUID(), "t", env))
    local wrapped = function(...)
        local prev = CURRENT_SCRIPT
        CURRENT_SCRIPT = handle.getGUID()
        local r = table.pack(pcall(chunk, ...))
        CURRENT_SCRIPT = prev
        if not r[1] then error(r[2]) end
    end
    wrapped()
    -- Wrap every function the object exposes so installs are attributed to it.
    for k, v in pairs(env) do
        if type(v) == "function" and rawget(env, k) == v and k ~= "print" then
            local f = v
            env[k] = function(...)
                local prev = CURRENT_SCRIPT
                CURRENT_SCRIPT = handle.getGUID()
                local r = table.pack(f(...))
                CURRENT_SCRIPT = prev
                return table.unpack(r, 1, r.n)
            end
        end
    end
    return env
end

------------------------------------------------------------- scenario
local injSrc = readFile(injectorPath)
local injector = makeHandle("f211ac", "DND Mini Injector")
-- The real injector carries its status-condition images as custom UI assets;
-- injectToken builds the mini's statNames table from them.
injector.UI.getCustomAssets = function()
    return { { name = "Blinded", url = "https://example.invalid/blinded.png" } }
end
local injEnv = loadObject(injector, injSrc)

local mini = makeHandle("aa0001", "New Goblin")
OBJECTS["aa0001"] = mini
injEnv.injectToken(mini)

check(#mini.installs == 1, "injector installs exactly one script on the mini")
local miniSrc = mini.script or ""
check(miniSrc:find("DNDMiniInjector_Mini", 1, true) ~= nil, "installed script is the mini script")
check(miniSrc:find("setLuaScript", 1, true) == nil,
    "installed mini script must not call setLuaScript (TTS 2.0 blocks the install)")

-- Run the installed mini script, then pick the mini up.
mini.installs = {}
local miniEnv = loadObject(mini, miniSrc)
miniEnv.finishedLoading = true
miniEnv.measureMove = true
miniEnv.hideFromPlayers = false
local ok, err = pcall(miniEnv.createMoveToken, "White", mini)
check(ok, "createMoveToken must not throw: " .. tostring(err))
check(#spawned == 1, "picking the mini up spawns one movement token")
local token = spawned[1]
if token then
    check(#token.installs == 1, "movement token gets one script")
    local inst = token.installs[1]
    if inst then
        check(inst.by == "f211ac", "the injector installs the movement script, not the mini; got "
            .. tostring(inst.by))
        check(inst.src:find("DNDMiniInjector_Mini_Move", 1, true) ~= nil
            or inst.src:find("move_targetObject", 1, true) ~= nil,
            "movement token gets the movement script")
        check(inst.src:find("setLuaScript", 1, true) == nil,
            "movement script must not call setLuaScript")
    end
    check(token.getVar("className") == "DNDMiniInjector_Mini_Move", "movement token is tagged")
end

if failures == 0 then
    print("ALL CHECKS PASSED")
    os.exit(0)
else
    io.stderr:write(("\n%d CHECK(S) FAILED\n"):format(failures))
    os.exit(1)
end
