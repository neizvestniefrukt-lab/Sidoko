local H = require("./run")
local _task = require("@lune/task")
_task.delay(60, function() print("TIMEOUT"); require("@lune/process").exit(2) end)
local roblox = require("@lune/roblox")
local task = require("@lune/task")
local process = require("@lune/process")
local Instance = roblox.Instance
local game = H.game
local players = game:GetService("Players")
local workspace = game:GetService("Workspace")

local fails = 0
local function check(cond, msg)
	print((cond and "  ok   " or "  FAIL ") .. msg)
	if not cond then fails += 1 end
end

-- сервер, чтобы были Remotes, мир и план полёта
local main
for _, s in H.serverScripts do if s.Name == "Main" then main = s end end
H.load(main, _G.__modulesByInst[main:GetFullName()])()
task.spawn(function()
	local rs = game:GetService("RunService")
	while true do
		local dt = task.wait(1 / 30)
		H.sig(rs, "Heartbeat"):Fire(dt)
		H.sig(rs, "RenderStepped"):Fire(dt)
		H.sig(rs, "Stepped"):Fire(os.clock(), dt)
		for _, fn in _G.__renderSteps or {} do
			local ok, e = pcall(fn, dt)
			if not ok then
				_G.__errors = _G.__errors or {}
				table.insert(_G.__errors, "renderstep: " .. tostring(e))
			end
		end
	end
end)
local Config = H.cache[game.ReplicatedStorage.Shared.Config:GetFullName()]
Config.Flight.cutsceneEarth = 0.2

local player = Instance.new("Player")
player.Name = "Tester"; player.DisplayName = "Tester"; player.UserId = 42
player.Parent = players
for _, n in { "Backpack", "PlayerGui", "PlayerScripts" } do
	local f = Instance.new(n); f.Parent = player
end
table.insert(H.playerList, player)
_G.__localPlayer = player
print("  set LocalPlayer:", pcall(function() players.LocalPlayer = player end))
local cam = Instance.new("Camera"); cam.Parent = workspace
workspace.CurrentCamera = cam
print("  set ViewportSize:", pcall(function() cam.ViewportSize = roblox.Vector2.new(1280, 720) end))
print("  set FieldOfView:", pcall(function() cam.FieldOfView = 70 end))
print("  set TouchEnabled:", pcall(function() game:GetService("UserInputService").TouchEnabled = true end))
local character = Instance.new("Model"); character.Name = "Tester"
local hrp = Instance.new("Part"); hrp.Name = "HumanoidRootPart"; hrp.Parent = character
local humanoid = Instance.new("Humanoid"); humanoid.Parent = character
local upper = Instance.new("Part"); upper.Name = "UpperTorso"; upper.Parent = character
local arm = Instance.new("Part"); arm.Name = "RightUpperArm"; arm.Parent = character
local shoulder = Instance.new("Motor6D"); shoulder.Name = "RightShoulder"; shoulder.Part0 = upper; shoulder.Part1 = arm; shoulder.Transform = roblox.CFrame.new(); shoulder.Parent = arm
character.PrimaryPart = hrp; character.Parent = workspace; player.Character = character
H.sig(players, "PlayerAdded"):Fire(player)
task.wait(0.5)
H.sig(player, "CharacterAdded"):Fire(character)
task.wait(0.5)

-- клиент
_G.__mode = "client"
local spsFolder = H.mount(player.PlayerScripts, H.game and process.args[1] .. "/src/client", "Client")
local clientMain = spsFolder:FindFirstChild("Main")
local ok, err = pcall(H.load(clientMain, _G.__modulesByInst[clientMain:GetFullName()]))
check(ok, "клиент Main запустился " .. tostring(err))

local Remotes = game.ReplicatedStorage.Remotes
local function lastSent(name)
	local found
	for _, e in _G.__sent or {} do if e.name == name then found = e end end
	return found
end
local state = lastSent("State").args[1]
H.sig(Remotes.State, "OnClientEvent"):Fire(state)
task.wait(0.3)
local hud = player.PlayerGui:FindFirstChild("ObletiHUD")
check(hud ~= nil, "интерфейс построен")
local buttons, labels = 0, 0
for _, d in hud:GetDescendants() do
	if d:IsA("TextButton") then buttons += 1 end
	if d:IsA("TextLabel") then labels += 1 end
end
print("  кнопок " .. buttons .. ", надписей " .. labels)
print("  кнопка взлёта: " .. hud.Bottom.Launch.Text)
print("  кристаллы: " .. hud.Stats:GetChildren()[5].Text)

-- нажать все кнопки
for _, d in hud:GetDescendants() do
	if d:IsA("TextButton") then
		H.sig(d, "MouseButton1Click"):Fire()
	end
end
task.wait(0.5)
H.sig(Remotes.Notify, "OnClientEvent"):Fire("Тест уведомления", "success")
H.sig(Remotes.AlienDied, "OnClientEvent"):Fire(roblox.Vector3.new(0, 5, 0), roblox.Color3.new(1, 0, 0), 42, 7, true)
H.sig(Remotes.Beam, "OnClientEvent"):Fire(0, roblox.Vector3.new(0, 5, 0), roblox.Vector3.new(10, 5, 0), roblox.Color3.new(1, 1, 0))
task.wait(0.3)

-- состояние с работой в ангаре и пришельцами
local s2 = table.clone(state)
s2.job = { key = "engine", work = 3, total = 14, toLevel = 2 }
s2.repairRate = 0.7
s2.planet = 3
H.sig(Remotes.State, "OnClientEvent"):Fire(s2)
task.wait(0.3)
check(hud.Bottom.Job.Visible, "полоска улучшения видна")
local skyF = workspace:FindFirstChild("SkyPlanets")
local function countNamed(root, name)
	local n = 0
	for _, d in root:GetDescendants() do
		if d.Name == name then n += 1 end
	end
	return n
end
check(skyF and countNamed(skyF, "Nebula") >= 2, "туманности на небе планеты 3")
local s3 = table.clone(state)
s3.planet = 5
H.sig(Remotes.State, "OnClientEvent"):Fire(s3)
task.wait(2)
skyF = workspace:FindFirstChild("SkyPlanets")
check(skyF and countNamed(skyF, "Aurora") == 1 and countNamed(skyF, "Galaxy") == 1, "на Kepler-452b сияние и галактика")
local beams = 0
for _, d in skyF:GetDescendants() do if d:IsA("Beam") then beams += 1 end end
print("  лент сияния: " .. beams .. ", звёзд на небе: " .. game.Lighting.Sky.StarCount)
local shooting = false
for i = 1, 25 do
	task.wait(0.4)
	for _, d in skyF:GetDescendants() do if d:IsA("Trail") then shooting = true end end
	if shooting then break end
end
check(shooting, "падающая звезда пролетела")
H.sig(Remotes.State, "OnClientEvent"):Fire(s2)
task.wait(0.3)
for _, d in hud.Ship:GetDescendants() do
	if d:IsA("TextLabel") and d.Text ~= "" then print("  верх: " .. d.Text) end
end
for _, d in hud.Bottom:GetDescendants() do
	if d:IsA("TextLabel") or d:IsA("TextButton") then print("  низ: " .. d.Text) end
end

-- суперудар: заряд, кнопка, катсцена и эффекты
H.sig(Remotes.Charge, "OnClientEvent"):Fire(0.4)
task.wait(0.1)
local ult = hud:FindFirstChild("Ultimate")
check(ult ~= nil and math.abs(ult.Fill.Size.Y.Scale - 0.4) < 0.01, "кнопка суперудара заполнена на 40%")
H.sig(Remotes.Charge, "OnClientEvent"):Fire(1)
task.wait(0.1)
H.sig(ult, "MouseButton1Click"):Fire()
task.wait(0.1)
local ultSent = false
for _, e in _G.__toServer or {} do if e.name == "Ultimate" then ultSent = true end end
check(ultSent, "нажатие отправило суперудар на сервер")
local errBefore = #(_G.__errors or {})
hrp.CFrame = roblox.CFrame.new(0, 5, 0)
H.sig(Remotes.UltimateFX, "OnClientEvent"):Fire(42, roblox.Vector3.new(0, 5, 0), roblox.Vector3.new(0, 0, -1))
task.wait(0.35)
check(cam.CameraType == roblox.Enum.CameraType.Scriptable, "катсцена взяла камеру")
local vfxFolder = workspace:FindFirstChild("VFX")
print("  деталей эффектов в замахе: " .. (vfxFolder and #vfxFolder:GetChildren() or 0))
local poseMoved = shoulder.Transform ~= roblox.CFrame.new()
check(poseMoved, "поза: плечо повёрнуто")
task.wait(0.5)
local overlayGui = player.PlayerGui:FindFirstChild("VFXOverlay")
check(overlayGui ~= nil, "экранные эффекты (спидлайны, кадр удара) показаны")
print("  деталей эффектов при ударе: " .. (vfxFolder and #vfxFolder:GetChildren() or 0))
task.wait(2.5)
check(cam.CameraType ~= roblox.Enum.CameraType.Scriptable, "камера вернулась игроку")
print("  деталей эффектов через 3 с: " .. (vfxFolder and #vfxFolder:GetChildren() or 0))
check(game.Lighting:FindFirstChild("ImpactFrame") == nil and game.Lighting:FindFirstChild("VFXBlur") == nil, "чёрно-белый кадр и размытие сняты")
local newErr = {}
for i = errBefore + 1, #(_G.__errors or {}) do table.insert(newErr, _G.__errors[i]) end
check(#newErr == 0, "ошибок в эффектах: " .. #newErr .. " " .. tostring(newErr[1]))

-- полёт: сервер запускает, клиент получает план
local session = H.cache[game.ServerScriptService.Server.DataService:GetFullName()].get(player)
session.data.job = nil
session.data.planet = #Config.Planets - 1
session.data.durability = 1e6
_G.__mode = "server"
H.sig(Remotes.Launch, "OnServerEvent"):Fire(player)
task.wait(0.3)
_G.__mode = "client"
local plan = lastSent("FlightStart").args[1]
-- чёрная дыра и метеор прямо на пути корабля в первые секунды трассы
table.insert(plan.objects, 1, { id = 9001, k = "h", t = 3.2, x = 0, y = 0, s = 1 })
table.insert(plan.objects, 2, { id = 9002, k = "m", t = 2.4, x = 0, y = 0, s = 1, dir = 1 })
plan.showers = { 2 }
H.sig(Remotes.FlightStart, "OnClientEvent"):Fire(plan)
local sawHole = false
for i = 1, 24 do
	task.wait(0.5)
	local l = workspace:FindFirstChild("FlightLocal")
	if l and l:FindFirstChild("BlackHole", true) then
		sawHole = true
	end
end
check(sawHole, "чёрная дыра появилась на трассе")
local hk = {}
for _, e in _G.__toServer or {} do
	if e.name == "FlightReport" then
		hk[tostring(e.args[1]) .. ":" .. tostring(e.args[2])] = true
	end
end
check(hk["hit:9001"] or hk["sling:9001"], "клиент сообщил о чёрной дыре (затянуло или праща)")
check(hk["hit:9002"], "клиент сообщил о попадании метеора") -- отсчёт 3-2-1 и 9 секунд трассы
local lane = workspace:FindFirstChild("FlightLocal")
check(lane ~= nil, "трасса создана")
check(lane and countNamed(lane, "Nebula") >= 6 and countNamed(lane, "Galaxy") == 2, "туманности и галактики на фоне трассы")
local count = lane and #lane:GetChildren() or 0
print("  объектов на трассе: " .. count)
check(not hud.Stats.Visible and hud.Flight.Visible, "экран полёта включён")
local reports = 0
for _, e in _G.__toServer or {} do if e.name == "FlightReport" then reports += 1 end end
print("  отчётов о столкновениях/сборе пока: " .. reports)
H.sig(Remotes.Durability, "OnClientEvent"):Fire(50, 100, -10)
H.sig(Remotes.FlightEnded, "OnClientEvent"):Fire({ success = true, loot = 12, planet = 2 })
task.wait(2.5)
check(workspace:FindFirstChild("FlightLocal") == nil, "трасса убрана после посадки")
check(hud.Stats.Visible, "обычный интерфейс вернулся")

local errors = _G.__errors or {}
check(#errors == 0, "ошибок в обработчиках: " .. #errors)
print("\nИТОГ: " .. (fails == 0 and "все проверки прошли" or fails .. " провалено"))
process.exit(fails == 0 and 0 or 1)
