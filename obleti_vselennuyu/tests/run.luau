-- Стенд Lune: запускает серверный код игры с заглушками недостающего API Roblox.
-- Запуск из папки obleti_vselennuyu: lune run tests/server_test.luau .  (и client_test.luau)
local fs = require("@lune/fs")
local luau = require("@lune/luau")
local process = require("@lune/process")
local roblox = require("@lune/roblox")
local taskLib = require("@lune/task")

local ROOT = process.args[1]
local MODE = process.args[2] or "server"
local Instance = roblox.Instance

---------------------------------------------------------------- сигналы
local function Signal(name)
	local s = { name = name, handlers = {} }
	function s:Connect(fn)
		table.insert(self.handlers, fn)
		local conn = { Connected = true }
		function conn.Disconnect()
			conn.Connected = false
			local i = table.find(self.handlers, fn)
			if i then
				table.remove(self.handlers, i)
			end
		end
		return conn
	end
	s.connect = s.Connect
	function s:Once(fn)
		return self:Connect(fn)
	end
	function s:Wait()
		return taskLib.wait(1 / 60)
	end
	function s:Fire(...)
		for _, fn in table.clone(self.handlers) do
			taskLib.spawn(function(...)
				local ok, err = xpcall(fn, debug.traceback, ...)
				if not ok then
					_G.__errors = _G.__errors or {}
					table.insert(_G.__errors, err)
					print("HANDLER ERROR [" .. name .. "]: " .. tostring(err))
				end
			end, ...)
		end
	end
	return s
end

local signals = {} -- [key][name] = signal
local nextKey = 0
local function keyOf(inst)
	local k = inst:GetAttribute("__hid")
	if not k then
		nextKey += 1
		k = nextKey
		inst:SetAttribute("__hid", k)
	end
	return k
end
_G.__keyOf = keyOf
local function sig(inst, name)
	local k = keyOf(inst)
	signals[k] = signals[k] or {}
	signals[k][name] = signals[k][name] or Signal(name)
	return signals[k][name]
end
_G.__sig = sig

local EVENTS = {
	TextButton = { "MouseButton1Click", "MouseButton1Down", "MouseButton1Up", "MouseLeave", "Activated" },
	ImageButton = { "MouseButton1Click", "MouseButton1Down", "MouseButton1Up", "MouseLeave" },
	Tool = { "Activated", "Deactivated", "Unequipped", "Equipped" },
	ProximityPrompt = { "Triggered" },
	RemoteEvent = { "OnServerEvent", "OnClientEvent" },
	Players = { "PlayerAdded", "PlayerRemoving" },
	Player = { "CharacterAdded", "ChildAdded" },
	Backpack = { "ChildAdded" },
	Model = { "ChildAdded" },
	RunService = { "Heartbeat", "RenderStepped", "Stepped" },
	UserInputService = { "InputBegan", "InputEnded", "InputChanged" },
	MarketplaceService = { "PromptGamePassPurchaseFinished" },
	Sound = { "Ended" },
}
for className, names in EVENTS do
	for _, name in names do
		roblox.implementProperty(className, name, function(self)
			return sig(self, name)
		end)
	end
end

local remoteCallbacks = {}
roblox.implementProperty("RemoteFunction", "OnServerInvoke", function(self)
	return remoteCallbacks[keyOf(self)]
end, function(self, fn)
	remoteCallbacks[keyOf(self)] = fn
end)
roblox.implementProperty("MarketplaceService", "ProcessReceipt", function()
	return nil
end, function() end)

---------------------------------------------------------------- методы
local function baseParts(model)
	local list = {}
	if model:IsA("BasePart") then
		table.insert(list, model)
	end
	for _, d in model:GetDescendants() do
		if d:IsA("BasePart") then
			table.insert(list, d)
		end
	end
	return list
end

local function getPivot(model)
	if model:IsA("BasePart") then
		return model.CFrame
	end
	if model.PrimaryPart then
		return model.PrimaryPart.CFrame
	end
	local parts = baseParts(model)
	if #parts > 0 then
		return roblox.CFrame.new(parts[1].CFrame.Position)
	end
	return roblox.CFrame.new()
end

for _, className in { "Model", "Tool", "Part", "WedgePart", "MeshPart", "Workspace" } do
	roblox.implementMethod(className, "GetPivot", getPivot)
	roblox.implementMethod(className, "PivotTo", function(self, cf)
		assert(typeof(cf) == "CFrame", "PivotTo expects CFrame, got " .. typeof(cf))
		local delta = cf * getPivot(self):Inverse()
		for _, p in baseParts(self) do
			p.CFrame = delta * p.CFrame
		end
	end)
end
roblox.implementMethod("Model", "ScaleTo", function(self, scale)
	assert(type(scale) == "number")
	local pivot = getPivot(self)
	for _, p in baseParts(self) do
		local offset = pivot:ToObjectSpace(p.CFrame)
		p.Size = p.Size * scale
		p.CFrame = pivot * (offset - offset.Position + offset.Position * scale)
	end
end)
roblox.implementMethod("Model", "GetBoundingBox", function(self)
	local lo, hi
	for _, p in baseParts(self) do
		local a, b = p.CFrame.Position - p.Size / 2, p.CFrame.Position + p.Size / 2
		lo = lo and lo:Min(a) or a
		hi = hi and hi:Max(b) or b
	end
	if not lo then
		return roblox.CFrame.new(), roblox.Vector3.zero
	end
	return roblox.CFrame.new((lo + hi) / 2), hi - lo
end)

local function waitForChild(self, name, timeout)
	for _ = 1, 200 do
		local c = self:FindFirstChild(name)
		if c then
			return c
		end
		taskLib.wait(0.01)
	end
	error(("WaitForChild timeout: %s.%s"):format(self:GetFullName(), name))
end
for _, className in { "Instance", "Folder", "Model", "Player", "Players", "ReplicatedStorage", "Workspace", "Part", "MeshPart", "PlayerGui", "Backpack", "ScreenGui", "Frame", "TextButton", "TextLabel", "Tool", "PlayerScripts", "Script", "LocalScript", "ModuleScript", "StarterPlayer", "StarterPlayerScripts", "ServerScriptService" } do
	pcall(function()
		roblox.implementMethod(className, "WaitForChild", waitForChild)
	end)
end
roblox.implementMethod("Humanoid", "EquipTool", function(self, tool)
	tool.Parent = self.Parent
end)
roblox.implementMethod("DataModel", "BindToClose", function() end)
roblox.implementMethod("DataStoreService", "GetDataStore", function()
	error("DataStore disabled in harness")
end)
local playerList = {}
roblox.implementMethod("Players", "GetPlayers", function()
	return playerList
end)
roblox.implementMethod("Players", "GetPlayerByUserId", function(_, id)
	for _, p in playerList do
		if p.UserId == id then
			return p
		end
	end
	return nil
end)
roblox.implementMethod("MarketplaceService", "UserOwnsGamePassAsync", function()
	return false
end)
roblox.implementMethod("RunService", "IsServer", function()
	return (_G.__mode or MODE) == "server"
end)
roblox.implementMethod("RunService", "IsClient", function()
	return (_G.__mode or MODE) ~= "server"
end)
roblox.implementProperty("Players", "LocalPlayer", function()
	return _G.__localPlayer
end)
roblox.implementMethod("UserInputService", "GetMouseLocation", function()
	return roblox.Vector2.new(640, 360)
end)
roblox.implementMethod("MarketplaceService", "PromptProductPurchase", function() end)
roblox.implementMethod("MarketplaceService", "PromptGamePassPurchase", function() end)
roblox.implementMethod("RemoteFunction", "InvokeServer", function(self, ...)
	return "stub"
end)
roblox.implementMethod("RunService", "IsStudio", function()
	return true
end)
roblox.implementMethod("RemoteEvent", "FireClient", function(self, player, ...)
	_G.__sent = _G.__sent or {}
	table.insert(_G.__sent, { name = self.Name, args = { ... } })
end)
roblox.implementMethod("RemoteEvent", "FireAllClients", function(self, ...)
	_G.__sent = _G.__sent or {}
	table.insert(_G.__sent, { name = self.Name, args = { ... }, all = true })
end)
roblox.implementMethod("RemoteEvent", "FireServer", function(self, ...)
	_G.__toServer = _G.__toServer or {}
	table.insert(_G.__toServer, { name = self.Name, args = { ... } })
end)
roblox.implementMethod("TweenService", "Create", function(_, inst, info, props)
	for k, v in props do
		inst[k] = v -- проверяет имена свойств
	end
	return { Play = function() end, Cancel = function() end, Completed = Signal("Completed") }
end)
roblox.implementMethod("ParticleEmitter", "Emit", function() end)
roblox.implementMethod("Workspace", "Raycast", function()
	return nil
end)
roblox.implementMethod("RunService", "BindToRenderStep", function(_, name, _prio, fn)
	_G.__renderSteps = _G.__renderSteps or {}
	_G.__renderSteps[name] = fn
end)
roblox.implementMethod("RunService", "UnbindFromRenderStep", function(_, name)
	if _G.__renderSteps then _G.__renderSteps[name] = nil end
end)
roblox.implementMethod("Sound", "Play", function() end)
roblox.implementMethod("Camera", "GetPropertyChangedSignal", function(self, name)
	return sig(self, "Changed_" .. name)
end)
roblox.implementMethod("Debris", "AddItem", function() end)
roblox.implementMethod("StarterGui", "SetCoreGuiEnabled", function() end)
roblox.implementProperty("Camera", "ViewportSize", function()
	return roblox.Vector2.new(1280, 720)
end)
roblox.implementProperty("UserInputService", "TouchEnabled", function()
	return true
end)

---------------------------------------------------------------- типы, которых нет в Lune
local Random = {}
Random.__index = Random
function Random.new(seed)
	return setmetatable({ seed = seed }, Random)
end
function Random:NextNumber(a, b)
	a, b = a or 0, b or 1
	return a + math.random() * (b - a)
end
function Random:NextInteger(a, b)
	return math.random(a, b)
end
local TweenInfo = {
	new = function(...)
		return { ... }
	end,
}
local RaycastParams = {
	new = function()
		return {}
	end,
}

---------------------------------------------------------------- дерево и require
local game = Instance.new("DataModel")
local modulesByInst = {}
local cache = {}

local rawBase = {
	game = game,
	workspace = game:GetService("Workspace"),
	Instance = Instance,
	Enum = roblox.Enum,
	Random = Random,
	TweenInfo = TweenInfo,
	RaycastParams = RaycastParams,
	task = taskLib,
}
local base = rawBase

local function load(inst, path)
	local source = fs.readFile(path)
	local env = { script = inst }
	for k, v in roblox do
		env[k] = v
	end
	for _, k in { "math", "string", "table", "os", "coroutine", "utf8", "bit32", "buffer", "vector", "print", "warn", "error", "assert", "pcall", "xpcall", "type", "typeof", "tostring", "tonumber", "pairs", "ipairs", "next", "select", "unpack", "setmetatable", "getmetatable", "rawget", "rawset", "rawequal", "rawlen", "newproxy" } do
		env[k] = (_G :: any)[k] or getfenv()[k]
	end
	for k, v in rawBase do
		env[k] = v
	end
	env.require = function(target)
		local key = target:GetFullName()
		if cache[key] ~= nil then
			return cache[key]
		end
		local p = modulesByInst[key]
		assert(p, "unknown module " .. key)
		local result = load(target, p)()
		cache[key] = result
		return result
	end
	return luau.load(source, { debugName = path, environment = env })
end

local function mount(parent, dir, folderName)
	local folder = Instance.new("Folder")
	folder.Name = folderName
	folder.Parent = parent
	local scripts = {}
	for _, file in fs.readDir(dir) do
		local name, kind = file:match("^(.-)%.(%a+)%.luau$")
		local inst
		if name then
			inst = Instance.new(kind == "server" and "Script" or "LocalScript")
		else
			name = file:match("^(.-)%.luau$")
			inst = Instance.new("ModuleScript")
		end
		inst.Name = name
		inst.Parent = folder
		modulesByInst[inst:GetFullName()] = dir .. "/" .. file
		if inst.ClassName ~= "ModuleScript" then
			table.insert(scripts, inst)
		end
	end
	return folder, scripts
end

mount(game:GetService("ReplicatedStorage"), ROOT .. "/src/shared", "Shared")
local _, serverScripts = mount(game:GetService("ServerScriptService"), ROOT .. "/src/server", "Server")

_G.__game = game
_G.__load = load
_G.__modulesByInst = modulesByInst
_G.__playerList = playerList
_G.__Signal = Signal
_G.__mount = mount
_G.__cache = cache
_G.__base = base

return {
	game = game,
	serverScripts = serverScripts,
	load = load,
	sig = sig,
	playerList = playerList,
	mount = mount,
	cache = cache,
}
