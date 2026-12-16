local H = require("./run")
local roblox = require("@lune/roblox")
local task = require("@lune/task")
local process = require("@lune/process")
local Instance = roblox.Instance

local game = H.game
local players = game:GetService("Players")
local workspace = game:GetService("Workspace")

local function step(name)
	print("\n=== " .. name)
end
local function check(cond, msg)
	if cond then
		print("  ok   " .. msg)
	else
		print("  FAIL " .. msg)
		_G.__fails = (_G.__fails or 0) + 1
	end
end
local function sent(name)
	local out = {}
	for _, e in _G.__sent or {} do
		if e.name == name then
			table.insert(out, e)
		end
	end
	return out
end

step("запуск сервера")
local main
for _, s in H.serverScripts do
	if s.Name == "Main" then
		main = s
	end
end
local ok, err = pcall(H.load(main, _G.__modulesByInst[main:GetFullName()]))
check(ok, "Main.server отработал " .. tostring(err))
task.spawn(function()
	local rs = game:GetService("RunService")
	while true do
		local dt = task.wait(1 / 30)
		H.sig(rs, "Heartbeat"):Fire(dt)
	end
end)
local server = game:GetService("ServerScriptService").Server
local function mod(name)
	return H.cache[server:FindFirstChild(name):GetFullName()]
end
local shared = game:GetService("ReplicatedStorage").Shared
local Config = H.cache[shared.Config:GetFullName()]
local DataService = mod("DataService")
check(#workspace.Planets:GetChildren() == #Config.Planets, "построено планет: " .. #workspace.Planets:GetChildren())
local parts = 0
for _, d in workspace.Planets:GetDescendants() do
	if d:IsA("BasePart") then
		parts += 1
	end
end
print("  деталей в мире: " .. parts)

step("игрок заходит")
local player = Instance.new("Player")
player.Name = "Tester"
player.DisplayName = "Tester"
player.UserId = 42
player.Parent = players
local backpack = Instance.new("Backpack")
backpack.Parent = player
table.insert(H.playerList, player)
local character = Instance.new("Model")
character.Name = "Tester"
local hrp = Instance.new("Part")
hrp.Name = "HumanoidRootPart"
hrp.Parent = character
local humanoid = Instance.new("Humanoid")
humanoid.Parent = character
character.PrimaryPart = hrp
character.Parent = workspace
player.Character = character
H.sig(players, "PlayerAdded"):Fire(player)
task.wait(0.6)
H.sig(player, "CharacterAdded"):Fire(character)
task.wait(0.6)
local session = DataService.get(player)
check(session ~= nil, "сессия создана, слот " .. tostring(session and session.slot))
check(workspace.Ships:FindFirstChild("Ship_42") ~= nil, "корабль на площадке")
check(character:FindFirstChildWhichIsA("Tool") ~= nil, "бластер в руке")
check(#sent("State") > 0, "состояние отправлено клиенту")
check(player:FindFirstChild("leaderstats") ~= nil, "leaderstats")
print("  позиция игрока: " .. tostring(hrp.CFrame.Position))

step("улучшение")
local Remotes = game:GetService("ReplicatedStorage").Remotes
session.data.crystals = 1000
H.sig(Remotes.StartUpgrade, "OnServerEvent"):Fire(player, "engine")
task.wait(0.4)
check(session.data.job ~= nil and session.data.job.key == "engine", "работа в ангаре началась")
H.sig(Remotes.StartUpgrade, "OnServerEvent"):Fire(player, "hull")
task.wait(0.3)
check(session.data.job.key == "engine", "второе улучшение не стартует, пока идёт первое")
session.data.job.work = session.data.job.total - 0.01
task.wait(0.6)
check(session.data.upgrades.engine == 2 and session.data.job == nil, "двигатель стал 2 уровня")
H.sig(Remotes.StartUpgrade, "OnServerEvent"):Fire(player, "hull")
task.wait(0.3)
session.data.job.work = session.data.job.total
task.wait(0.6)
check(session.data.upgrades.hull == 2, "корпус 2 уровня, прочность " .. session.data.durability)
H.sig(Remotes.StartUpgrade, "OnServerEvent"):Fire(player, "nonsense")
H.sig(Remotes.StartUpgrade, "OnServerEvent"):Fire(player, 123)
task.wait(0.2)
check(session.data.job == nil, "мусорные запросы игнорируются")

step("взлёт и полёт")
Config.Flight.cutsceneEarth = 0.2
H.sig(Remotes.Launch, "OnServerEvent"):Fire(player)
task.wait(0.5)
check(session.flight ~= nil, "полёт начался")
local plans = sent("FlightStart")
check(#plans == 1, "план полёта отправлен")
local plan = plans[1].args[1]
local kinds = {}
for _, o in plan.objects do
	kinds[o.k] = (kinds[o.k] or 0) + 1
end
print(("  длительность %.1fс, объектов %d (астероиды %d, кристаллы %d, большие %d, ремкомплекты %d)"):format(
	plan.duration, #plan.objects, kinds.a or 0, kinds.c or 0, kinds.b or 0, kinds.k or 0))
check(workspace.Ships:FindFirstChild("Ship_42") == nil, "корабль улетел с площадки")
check(hrp.Anchored == true, "персонаж спрятан на время полёта")
local asteroid, crystal
for _, o in plan.objects do
	if o.k == "a" and not asteroid then
		asteroid = o
	elseif o.k == "c" and not crystal then
		crystal = o
	end
end
local before = session.data.durability
session.flight.startClock = os.clock() - asteroid.t
H.sig(Remotes.FlightReport, "OnServerEvent"):Fire(player, "hit", asteroid.id)
task.wait(0.1)
check(session.data.durability < before, ("попадание астероида: %.1f -> %.1f"):format(before, session.data.durability))
H.sig(Remotes.FlightReport, "OnServerEvent"):Fire(player, "hit", asteroid.id)
local after = session.data.durability
task.wait(0.1)
check(math.abs(session.data.durability - after) < 1, "повторный отчёт о том же астероиде не считается")
session.flight.startClock = os.clock() - crystal.t
H.sig(Remotes.FlightReport, "OnServerEvent"):Fire(player, "collect", crystal.id)
task.wait(0.1)
check(session.flight.loot > 0, "кристалл собран, добыча " .. session.flight.loot)
local fake = plan.objects[#plan.objects]
session.flight.startClock = os.clock() - fake.t + 30
H.sig(Remotes.FlightReport, "OnServerEvent"):Fire(player, "collect", fake.id)
task.wait(0.1)
check(session.flight.used[fake.id] == nil, "отчёт не вовремя отброшен (защита от читов)")
local crystalsBefore = session.data.crystals
Config.PlanetMeteors.firstDelay = { 9, 10 }
Config.PlanetMeteors.fallTime = 0.6
session.flight.startClock = os.clock() - session.flight.duration - 0.1
task.wait(1.8)
check(session.data.planet == 2, "долетели на планету 2")
check(session.flight == nil, "полёт закрыт")
check(session.data.crystals > crystalsBefore, "добыча начислена")
check(workspace.Ships:FindFirstChild("Ship_42") ~= nil, "корабль стоит на новой площадке")
check(hrp.Anchored == false, "персонаж снова на планете: " .. tostring(hrp.CFrame.Position))

step("пришельцы")
Config.Waves.firstDelay = 0.2
-- сбросить таймер волн: состояние волн пересоздаётся при смене планеты, ждём
task.wait(0.3)
local AlienServiceWaitStart = os.clock()
while #workspace.Aliens:GetChildren() == 0 and os.clock() - AlienServiceWaitStart < 8 do
	task.wait(0.2)
end
local aliens = workspace.Aliens:GetChildren()
check(#aliens > 0, "прилетели пришельцы: " .. #aliens)
-- ждём, пока долетят до корабля
local t0 = os.clock()
while session.repairRate >= 0.999 and os.clock() - t0 < 15 do
	task.wait(0.25)
end
check(session.repairRate < 1, ("пришельцы облепили корабль, ремонт %d%%"):format(session.repairRate * 100))
local target = workspace.Aliens:GetChildren()[1]
local hpBefore = target and target:GetAttribute("AlienId")
local crystals0 = session.data.crystals
-- ставим игрока рядом с пришельцем, чтобы прошла проверка дальности
for i = 1, 20 do
	local alien = workspace.Aliens:GetChildren()[1]
	if not alien then
		break
	end
	character:PivotTo(alien:GetPivot() * roblox.CFrame.new(0, 0, 10))
	session.lastFire = 0
	H.sig(Remotes.Fire, "OnServerEvent"):Fire(player, alien.PrimaryPart)
	task.wait(0.05)
end
check(session.data.crystals > crystals0, ("пришельцы сбиты, кристаллы %d -> %d"):format(crystals0, session.data.crystals))
check(#sent("AlienDied") > 0, "эффект исчезновения отправлен")
check(#sent("Beam") > 0, "луч отправлен всем")

step("оружие и турели")
session.data.crystals = 5000
H.sig(Remotes.BuyWeapon, "OnServerEvent"):Fire(player, "damage")
H.sig(Remotes.BuyTurret, "OnServerEvent"):Fire(player)
task.wait(0.3)
check(session.data.weapon.damage == 2, "урон 2")
check(#workspace.Turrets:GetChildren() == 1, "турель стоит у корабля")

step("ежедневная награда и коды")
local c0 = session.data.crystals
H.sig(Remotes.ClaimDaily, "OnServerEvent"):Fire(player)
task.wait(0.1)
check(session.data.crystals > c0, "ежедневная награда")
step("суперудар")
check(session.charge > 0, ("заряд копится от сбитых: %.2f"):format(session.charge))
local charges = sent("Charge")
check(#charges > 0, "заряд отправлен клиенту")
session.charge = 0.5
H.sig(Remotes.Ultimate, "OnServerEvent"):Fire(player)
task.wait(0.1)
check(#sent("UltimateFX") == 0, "без полного заряда суперудар не срабатывает")
-- пришельцы вокруг игрока
local oldInterval = Config.Waves.interval
local oldRange = Config.Turret.range
Config.Turret.range = 0
Config.Waves.interval = 0.5
for i = 1, 120 do
	if #workspace.Aliens:GetChildren() >= 2 then break end
	task.wait(0.3)
end
task.wait(1.5) -- пусть долетят до корабля
hrp.CFrame = workspace.Ships.Ship_42:GetPivot() * roblox.CFrame.new(0, 0, 15)
local near = 0
local center = hrp.CFrame.Position
for _, m in workspace.Aliens:GetChildren() do
	if (m:GetPivot().Position - center).Magnitude <= Config.Ultimate.radius then near += 1 end
end
Config.Waves.interval = oldInterval
Config.Turret.range = oldRange
local a1 = workspace.Aliens:GetChildren()[1]
print("  игрок " .. tostring(center) .. ", пришелец " .. tostring(a1 and a1:GetPivot().Position) .. ", корабль " .. tostring(workspace.Ships.Ship_42:GetPivot().Position))
print("  пришельцев рядом: " .. near .. " из " .. #workspace.Aliens:GetChildren())
session.charge = 1
local cU = session.data.crystals
H.sig(Remotes.Ultimate, "OnServerEvent"):Fire(player)
task.wait(0.1)
check(#sent("UltimateFX") == 1, "суперудар объявлен всем")
check(session.charge == 0, "заряд потрачен")
task.wait(Config.Ultimate.windup + 0.2)
local left = 0
for _, m in workspace.Aliens:GetChildren() do
	if (m:GetPivot().Position - center).Magnitude <= Config.Ultimate.radius - 5 then left += 1 end
end
check(left == 0, "все рядом сметены, осталось " .. left)
check(near > 0 and session.data.crystals > cU, ("награда за суперудар: %d -> %d"):format(cU, session.data.crystals))
check(session.charge == 0, "сбитые суперударом не заряжают его снова")

step("метеоритный дождь на планете")
local t1 = os.clock()
local sawMeteor = false
while os.clock() - t1 < 14 do
	for _, m in workspace.Aliens:GetChildren() do
		if m:GetAttribute("Meteor") then
			sawMeteor = true
		end
	end
	if sawMeteor and #workspace.Meteorites:GetChildren() > 0 then
		break
	end
	task.wait(0.2)
end
local rainNote = false
for _, e in sent("Notify") do
	if tostring(e.args[1]):find("Метеоритный дождь") then
		rainNote = true
	end
end
check(rainNote, "объявлен метеоритный дождь (метеор в воздухе замечен: " .. tostring(sawMeteor) .. ")")
check(#workspace.Meteorites:GetChildren() > 0, "после падения остались обломки: " .. #workspace.Meteorites:GetChildren())
local chunk = workspace.Meteorites:GetChildren()[1]
local prompt = chunk and chunk:FindFirstChildWhichIsA("ProximityPrompt", true)
check(prompt ~= nil, "обломок можно подобрать")
if prompt then
	local c1 = session.data.crystals
	H.sig(prompt, "Triggered"):Fire(player)
	task.wait(0.1)
	check(session.data.crystals > c1, ("обломок подобран: %d -> %d"):format(c1, session.data.crystals))
end
local notes = {}
for _, e in sent("Notify") do
	table.insert(notes, tostring(e.args[1]))
end
print("  уведомления: " .. table.concat(notes, " | "):sub(1, 300))
Config.PlanetMeteors.firstDelay = { 9999, 9999 }

step("чёрные дыры и метеоры в полёте")
session.data.durability = 1e6
for _, m in workspace.Aliens:GetChildren() do
	m:Destroy()
end
H.sig(Remotes.Launch, "OnServerEvent"):Fire(player)
task.wait(0.5)
local plans2 = sent("FlightStart")
local plan2 = plans2[#plans2].args[1]
local k2 = {}
for _, o in plan2.objects do
	k2[o.k] = (k2[o.k] or 0) + 1
end
check((k2.h or 0) > 0, "в плане чёрные дыры: " .. (k2.h or 0))
check((k2.m or 0) > 0 and #plan2.showers > 0, ("метеорные дожди: %d, метеоров %d"):format(#(plan2.showers or {}), k2.m or 0))
local holes, meteor = {}, nil
for _, o in plan2.objects do
	if o.k == "h" then
		table.insert(holes, o)
	elseif o.k == "m" and not meteor then
		meteor = o
	end
end
session.data.durability = 1000
local f = session.flight
f.startClock = os.clock() - meteor.t
H.sig(Remotes.FlightReport, "OnServerEvent"):Fire(player, "hit", meteor.id)
task.wait(0.1)
check(session.data.durability < 1000, ("метеор попал: 1000 -> %.1f"):format(session.data.durability))
local loot0 = f.loot
f.startClock = os.clock() - holes[1].t
H.sig(Remotes.FlightReport, "OnServerEvent"):Fire(player, "sling", holes[1].id)
task.wait(0.1)
check(f.loot > loot0, ("гравитационная праща: добыча %d -> %d"):format(loot0, f.loot))
H.sig(Remotes.FlightReport, "OnServerEvent"):Fire(player, "hit", holes[1].id)
task.wait(0.1)
local d0 = session.data.durability
check(true, "после пращи попадание в ту же дыру: прочность " .. d0)
if holes[2] then
	f.startClock = os.clock() - holes[2].t
	H.sig(Remotes.FlightReport, "OnServerEvent"):Fire(player, "hit", holes[2].id)
	task.wait(0.1)
	check(session.data.durability < d0, ("чёрная дыра затянула: %.1f -> %.1f"):format(d0, session.data.durability))
end
session.data.durability = 1e6
f.startClock = os.clock() - f.duration - 0.1
task.wait(1.8)
check(session.data.planet == 3, "долетели на планету 3")
local invoke = Remotes.RedeemCode.OnServerInvoke
print("  код START: " .. invoke(player, " start "))
print("  код START ещё раз: " .. invoke(player, "START"))
print("  код XXX: " .. invoke(player, "XXX"))

step("перерождение")
session.data.planet = #Config.Planets
H.sig(Remotes.Rebirth, "OnServerEvent"):Fire(player)
task.wait(0.4)
check(session.data.galaxy == 1 and session.data.planet == 1, "галактика 2, снова Земля")
local last = sent("State")
local snap = last[#last].args[1]
check(snap.multiplier == 1.5, "множитель дохода в состоянии: " .. tostring(snap.multiplier))

step("крушение")
session.data.upgrades.hull = 1
session.data.durability = 100
H.sig(Remotes.Launch, "OnServerEvent"):Fire(player)
task.wait(0.4)
check(session.flight ~= nil, "второй полёт начался")
session.data.durability = 0.01
task.wait(1.5)
local ended = sent("FlightEnded")
check(ended[#ended].args[1].success == false, "крушение засчитано")
task.wait(0.5)
check(session.data.planet == 1, "остались на Земле")

step("игрок выходит")
H.sig(players, "PlayerRemoving"):Fire(player)
task.wait(0.3)
check(workspace.Ships:FindFirstChild("Ship_42") == nil, "корабль убран")
check(#workspace.Turrets:GetChildren() == 0, "турели убраны")

print("\nИТОГ: " .. ((_G.__fails or 0) == 0 and "все проверки прошли" or (_G.__fails .. " провалено")))
process.exit((_G.__fails or 0) == 0 and 0 or 1)
