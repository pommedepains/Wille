-- Dry run of hyprland.lua outside Hyprland: `lua5.4 preflight-hyprland.lua CONFIG_DIR`.
-- `hl` is a stand-in that records what the configuration asks for and accepts everything else,
-- so a typo, a nil call or a bad require shows up here and not as a desktop without keybinds.
-- Output, one line each, tab separated: BIND keys locked, EXEC command, RULE name, START count,
-- OK. A Lua error ends with ERROR message and exit status 1.
local dir = arg[1]
assert(dir and dir ~= "", "usage: preflight-hyprland.lua CONFIG_DIR")
package.path = dir .. "/?.lua;" .. package.path

local handlers = {}

local function proxy()
    return setmetatable({}, {
        __index = function() return proxy() end,
        __call = function() return proxy() end,
        __len = function() return 0 end,
    })
end

local function say(...)
    io.stdout:write(table.concat({ ... }, "\t"), "\n")
end

local function clean(text)
    return (tostring(text):gsub("[\t\r\n]", " "))
end

hl = proxy()
hl.bind = function(keys, action, options)
    assert(type(keys) == "string", "hl.bind: the keys must be a string, got " .. type(keys))
    assert(action ~= nil, "hl.bind: no action for " .. keys)
    local locked = type(options) == "table" and options.locked and "locked" or ""
    say("BIND", clean(keys), locked)
end
hl.dsp.exec_cmd = function(command)
    assert(type(command) == "string", "exec_cmd: the command must be a string")
    return { kind = "exec", command = command }
end
hl.exec_cmd = function(command)
    assert(type(command) == "string", "hl.exec_cmd: the command must be a string")
    say("EXEC", clean(command))
end
hl.window_rule = function(rule)
    assert(type(rule) == "table", "hl.window_rule: a table is expected")
    say("RULE", clean(rule.name or "?"))
end
hl.on = function(event, handler)
    assert(type(event) == "string" and type(handler) == "function", "hl.on: an event name and a function")
    handlers[event] = handlers[event] or {}
    table.insert(handlers[event], handler)
end
hl.get_windows = function() return {} end

local chunk, problem = loadfile(dir .. "/hyprland.lua")
if not chunk then
    say("ERROR", clean(problem))
    os.exit(1)
end
local ok, failure = pcall(chunk)
if not ok then
    say("ERROR", clean(failure))
    os.exit(1)
end
-- What runs when Hyprland starts: the autostart programs.
local started = 0
for _, handler in ipairs(handlers["hyprland.start"] or {}) do
    local fine, why = pcall(handler)
    if not fine then
        say("ERROR", "hyprland.start: " .. clean(why))
        os.exit(1)
    end
    started = started + 1
end
say("START", tostring(started))
say("OK")
