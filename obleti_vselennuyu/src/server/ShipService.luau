-- Корабль игрока: стоит на площадке, улучшается по таймеру, чинится, взлетает и летит к следующей планете.
-- Полётом управляет сервер: он придумывает трассу, считает время, износ и проверяет, что прислал клиент.

local Players = game:GetService("Players")
local Workspace = game:GetService("Workspace")

local Shared = game:GetService("ReplicatedStorage"):WaitForChild("Shared")
local Config = require(Shared.Config)
local Formulas = require(Shared.Formulas)
local Models = require(Shared.Models)
local Remotes = require(Shared.Remotes)

local DataService = require(script.Parent.DataService)
local StateService = require(script.Parent.StateService)
local WorldService = require(script.Parent.WorldService)

local ShipService = {}

local LIMBO = Vector3.new(0, 4000, 0) -- куда прячем персонажа на время полёта

---------------------------------------------------------------- модель корабля на площадке
local function shipName(player: Player): string
	return "Ship_" .. player.UserId
end

local function shipKey(data): string
	local u = data.upgrades
	return table.concat({ data.planet, Formulas.tier(u.hull), Formulas.tier(u.engine), Formulas.tier(u.shield), Formulas.tier(u.magnet) }, ":")
end

local function addBillboard(ship: Model, player: Player)
	local root = ship.PrimaryPart :: BasePart
	local gui = Instance.new("BillboardGui")
	gui.Name = "Tag"
	gui.Size = UDim2.fromOffset(220, 56)
	gui.StudsOffsetWorldSpace = Vector3.new(0, 7, 0)
	gui.AlwaysOnTop = false
	gui.MaxDistance = 140
	gui.Parent = root
	local name = Instance.new("TextLabel")
	name.Name = "Owner"
	name.Size = UDim2.new(1, 0, 0.5, 0)
	name.BackgroundTransparency = 1
	name.Font = Enum.Font.FredokaOne
	name.TextScaled = true
	name.TextColor3 = Color3.new(1, 1, 1)
	name.TextStrokeTransparency = 0.4
	name.Text = player.DisplayName
	name.Parent = gui
	local status = Instance.new("TextLabel")
	status.Name = "Status"
	status.Position = UDim2.fromScale(0, 0.5)
	status.Size = UDim2.new(1, 0, 0.5, 0)
	status.BackgroundTransparency = 1
	status.Font = Enum.Font.FredokaOne
	status.TextScaled = true
	status.TextColor3 = Color3.fromRGB(255, 220, 90)
	status.TextStrokeTransparency = 0.4
	status.Text = ""
	status.Parent = gui

	local sparks = Instance.new("ParticleEmitter")
	sparks.Name = "Sparks"
	sparks.Enabled = false
	sparks.Rate = 25
	sparks.Lifetime = NumberRange.new(0.3, 0.7)
	sparks.Speed = NumberRange.new(8, 16)
	sparks.SpreadAngle = Vector2.new(180, 180)
	sparks.LightEmission = 1
	sparks.Size = NumberSequence.new(0.25, 0)
	sparks.Color = ColorSequence.new(Color3.fromRGB(255, 230, 120), Color3.fromRGB(255, 140, 40))
	sparks.Acceleration = Vector3.new(0, -30, 0)
	sparks.Parent = root
end

function ShipService.getShip(player: Player): Model?
	local ship = Workspace.Ships:FindFirstChild(shipName(player))
	return ship and ship:IsA("Model") and ship or nil
end

function ShipService.removeShip(player: Player)
	local ship = ShipService.getShip(player)
	if ship then
		ship:Destroy()
	end
end

-- Поставить (или перестроить) корабль на площадке текущей планеты
function ShipService.refreshShip(session, force: boolean?)
	local player = session.player
	if session.flight then
		ShipService.removeShip(player)
		return
	end
	local key = shipKey(session.data)
	local existing = ShipService.getShip(player)
	if existing and existing:GetAttribute("Key") == key and not force then
		return
	end
	if existing then
		existing:Destroy()
	end
	local data = session.data
	local ship = Models.buildShip(data.upgrades, { booster = data.planet == 1, name = shipName(player) })
	ship:SetAttribute("Key", key)
	ship:SetAttribute("Owner", player.UserId)
	ship:PivotTo(WorldService.shipCFrame(data.planet, session.slot))
	addBillboard(ship, player)
	ship.Parent = Workspace.Ships
end

---------------------------------------------------------------- персонаж
local function rootOf(player: Player): BasePart?
	local character = player.Character
	return character and character:FindFirstChild("HumanoidRootPart") :: BasePart?
end

function ShipService.placeCharacter(session)
	local root = rootOf(session.player)
	if not root then
		return
	end
	if session.flight then
		root.Anchored = true
		session.player.Character:PivotTo(CFrame.new(LIMBO + Vector3.new(session.slot * 60, 0, 0)))
	else
		root.Anchored = false
		session.player.Character:PivotTo(WorldService.spawnCFrame(session.data.planet, session.slot))
	end
end

local function onCharacterAdded(player: Player, character: Model)
	local session = DataService.get(player)
	if not session then
		return
	end
	character:WaitForChild("HumanoidRootPart", 10)
	task.wait() -- даём Roblox поставить персонажа на SpawnLocation, потом переносим
	ShipService.placeCharacter(session)
end

---------------------------------------------------------------- улучшения
local function applyFinishedJob(session)
	local data = session.data
	local job = data.job
	if not job or job.work < job.total then
		return
	end
	local oldMax = Formulas.maxDurability(data.upgrades)
	data.upgrades[job.key] = job.toLevel
	data.job = nil
	local newMax = Formulas.maxDurability(data.upgrades)
	data.durability = math.min(newMax, data.durability + (newMax - oldMax))
	local def = Formulas.shipUpgrade(job.key)
	StateService.notify(session.player, ("%s %s улучшен до %d уровня!"):format(def.icon, def.name, job.toLevel), "success")
	ShipService.refreshShip(session)
	StateService.markDirty(session)
end

local function startUpgrade(player: Player, key: any)
	local session = DataService.get(player)
	if not session or type(key) ~= "string" then
		return
	end
	local data = session.data
	local def = Formulas.shipUpgrade(key)
	if not def then
		return
	end
	if session.flight then
		return
	end
	if data.job then
		StateService.notify(player, "В ангаре уже идёт улучшение", "warn")
		return
	end
	local level = data.upgrades[key]
	if level >= def.maxLevel then
		StateService.notify(player, def.name .. ": максимальный уровень", "warn")
		return
	end
	local cost = Formulas.cost(def, level)
	if not StateService.spend(session, cost) then
		StateService.notify(player, "Не хватает кристаллов 💎", "warn")
		return
	end
	data.job = { key = key, work = 0, total = Formulas.upgradeTime(def, level), toLevel = level + 1 }
	StateService.notify(player, ("%s Улучшение «%s» началось. Защищай корабль от пришельцев!"):format(def.icon, def.name), "info")
	StateService.markDirty(session)
end

-- Мгновенно закончить улучшение (за Robux)
function ShipService.finishJob(session): boolean
	local job = session.data.job
	if not job then
		return false
	end
	job.work = job.total
	applyFinishedJob(session)
	return true
end

function ShipService.fullRepair(session)
	session.data.durability = Formulas.maxDurability(session.data.upgrades)
	StateService.markDirty(session)
end

-- Работа ангара: прогресс улучшения и ремонт. dt в секундах, rate 0..1+
local function work(session, dt: number, rate: number)
	local data = session.data
	local speed = rate * StateService.speedMultiplier(session)
	local maxDur = Formulas.maxDurability(data.upgrades)
	if data.durability < maxDur then
		data.durability = math.min(maxDur, data.durability + maxDur * Config.Repair.perSecond * speed * dt)
	end
	if data.job then
		data.job.work = math.min(data.job.total, data.job.work + speed * dt)
		applyFinishedJob(session)
	end
end

---------------------------------------------------------------- полёт
local function makePlan(session)
	local data = session.data
	local route = Config.Routes[data.planet]
	local F = Config.Flight
	local duration = Formulas.flightDuration(data.planet, data.upgrades)
	local W, H = F.laneHalfWidth, F.laneHalfHeight
	local rnd = Random.new()
	local list = {}
	local function add(kind: string, t: number, x: number, y: number, s: number)
		table.insert(list, { id = #list + 1, k = kind, t = t, x = math.clamp(x, -W, W), y = math.clamp(y, -H, H), s = s })
	end

	-- астероиды
	local rate = F.asteroidsPerSec * math.sqrt(route.difficulty)
	local t = 3
	while true do
		t += rnd:NextNumber(0.4, 1.6) / rate
		if t > duration - 1.5 then
			break
		end
		add("a", t, rnd:NextNumber(-W, W), rnd:NextNumber(-H, H), rnd:NextNumber(0.7, 1.4 + route.difficulty * 0.12))
	end
	-- дорожки кристаллов
	t = 1.5
	while true do
		local count = rnd:NextInteger(4, 8)
		t += count / F.crystalPerSec * rnd:NextNumber(0.6, 1.4)
		if t > duration - 3 then
			break
		end
		local x, y = rnd:NextNumber(-W * 0.8, W * 0.8), rnd:NextNumber(-H * 0.8, H * 0.8)
		local dx, dy = rnd:NextNumber(-3, 3), rnd:NextNumber(-2, 2)
		for i = 0, count - 1 do
			add("c", t + i * 0.22, x + dx * i, y + dy * i, 1)
		end
	end
	-- большие кристаллы и ремкомплекты
	t = 6
	while t < duration - 4 do
		add(rnd:NextNumber() < 0.55 and "b" or "k", t, rnd:NextNumber(-W, W), rnd:NextNumber(-H, H), 1)
		t += rnd:NextNumber(9, 16)
	end
	-- чёрные дыры: равномерно по маршруту, не в самом начале и не в конце
	local routeIndex = data.planet
	local holes = Config.BlackHoles.perRoute[routeIndex] or 0
	if routeIndex < Config.BlackHoles.fromRoute then
		holes = 0
	end
	for i = 1, holes do
		local ht = 6 + (duration - 10) * (i / (holes + 1)) + rnd:NextNumber(-2, 2)
		add("h", ht, rnd:NextNumber(-W * 0.6, W * 0.6), rnd:NextNumber(-H * 0.6, H * 0.6), 1)
	end
	-- метеоритные дожди: короткие очереди быстрых горящих камней
	local showers = {}
	local M = Config.FlightMeteors
	local count = routeIndex >= M.fromRoute and (M.showersPerRoute[routeIndex] or 0) or 0
	for i = 1, count do
		local start = 5 + (duration - 10) * ((i - 0.5) / count) + rnd:NextNumber(-1.5, 1.5)
		table.insert(showers, start)
		local fromLeft = rnd:NextNumber() < 0.5
		for _ = 1, M.perShower do
			local mt = start + rnd:NextNumber(0, M.showerLength)
			add("m", mt, rnd:NextNumber(-W, W), rnd:NextNumber(-H, H), rnd:NextNumber(0.6, 1.1))
			list[#list].dir = fromLeft and 1 or -1 -- с какой стороны летят (только для картинки)
		end
	end
	return duration, list, showers
end

local function endFlight(session, success: boolean)
	local flight = session.flight
	if not flight or flight.ended then
		return
	end
	flight.ended = true
	local data = session.data
	local player = session.player
	local credited
	if success then
		data.planet = flight.to
		data.stats.flights += 1
		data.stats.bestPlanet = math.max(data.stats.bestPlanet, data.planet)
		credited = StateService.reward(session, flight.loot)
	else
		data.durability = Formulas.maxDurability(data.upgrades) * 0.1
		data.stats.crashes += 1
		credited = StateService.reward(session, flight.loot * Config.Flight.failKeep)
	end
	Remotes.FlightEnded:FireClient(player, {
		success = success,
		loot = credited,
		planet = data.planet,
	})
	-- клиент показывает затемнение, после него ставим корабль и персонажа на планету
	task.delay(1.2, function()
		if session.flight == flight then
			session.flight = nil
		end
		if player.Parent ~= Players then
			return
		end
		ShipService.refreshShip(session, true)
		ShipService.placeCharacter(session)
		StateService.markDirty(session)
	end)
	StateService.markDirty(session)
end

local function launch(player: Player)
	local session = DataService.get(player)
	if not session or session.flight then
		return
	end
	local data = session.data
	if data.planet >= #Config.Planets then
		StateService.notify(player, "Это последняя планета. Открой новую галактику! 🌌", "warn")
		return
	end
	if data.job then
		StateService.notify(player, "Корабль ещё в ангаре: дождись конца улучшения", "warn")
		return
	end
	local maxDur = Formulas.maxDurability(data.upgrades)
	if data.durability < maxDur * Config.Repair.minToLaunch then
		StateService.notify(player, ("Корабль слишком сломан. Нужно хотя бы %d%% прочности"):format(Config.Repair.minToLaunch * 100), "warn")
		return
	end
	if not rootOf(player) then
		return
	end

	local fromCFrame = WorldService.shipCFrame(data.planet, session.slot)
	local cutscene = data.planet == 1 and Config.Flight.cutsceneEarth or Config.Flight.cutsceneOther
	local duration, list, showers = makePlan(session)
	local objects = {}
	for _, obj in list do
		objects[obj.id] = obj
	end
	local route = Config.Routes[data.planet]
	session.flight = {
		from = data.planet,
		to = data.planet + 1,
		startClock = os.clock() + cutscene,
		duration = duration,
		difficulty = route.difficulty,
		objects = objects,
		used = {},
		loot = 0,
		ended = false,
		lastDurabilitySent = 0,
	}
	Remotes.FlightStart:FireClient(player, {
		from = data.planet,
		to = data.planet + 1,
		duration = duration,
		cutscene = cutscene,
		shipCFrame = fromCFrame,
		upgrades = data.upgrades,
		magnet = Formulas.shipStat("magnet", data.upgrades.magnet),
		durability = data.durability,
		maxDurability = maxDur,
		objects = list,
		showers = showers,
		crystalValue = Config.Planets[data.planet].value,
	})
	ShipService.removeShip(player)
	-- персонажа прячем после взлёта: пусть сначала посмотрит на старт
	task.delay(0.2, function()
		if session.flight and not session.flight.ended then
			ShipService.placeCharacter(session)
		end
	end)
	StateService.markDirty(session)
end

local function report(player: Player, kind: any, id: any)
	local session = DataService.get(player)
	local flight = session and session.flight
	if not flight or flight.ended or type(id) ~= "number" or type(kind) ~= "string" then
		return
	end
	local obj = flight.objects[id]
	if not obj or flight.used[id] then
		return
	end
	local elapsed = os.clock() - flight.startClock
	if elapsed < obj.t - 1.5 or elapsed > obj.t + 2.5 then
		return -- слишком рано или поздно: клиент врёт или сильно лагает
	end
	flight.used[id] = true
	local data = session.data
	local maxDur = Formulas.maxDurability(data.upgrades)
	local value = Config.Planets[flight.from].value
	local function hurt(damage: number)
		data.durability = math.max(0, data.durability - damage)
		Remotes.Durability:FireClient(player, data.durability, maxDur, -damage)
		if data.durability <= 0 then
			endFlight(session, false)
		end
	end
	local shield = Formulas.shieldFactor(data.upgrades)
	if kind == "hit" and obj.k == "a" then
		hurt(Config.Flight.hitDamage * flight.difficulty * obj.s * shield)
	elseif kind == "hit" and obj.k == "m" then
		hurt(Config.Flight.hitDamage * Config.FlightMeteors.damage * flight.difficulty * obj.s * shield)
	elseif kind == "hit" and obj.k == "h" then
		hurt(maxDur * Config.BlackHoles.damage * shield)
		StateService.notify(player, "🕳 Корабль затянуло в чёрную дыру!", "error")
	elseif kind == "sling" and obj.k == "h" then
		local bonus = value * Config.BlackHoles.slingReward
		flight.loot += bonus
		StateService.notify(player, ("🌀 Гравитационная праща! +%d 💎"):format(math.floor(bonus * StateService.multiplier(session))), "success")
	elseif kind == "collect" then
		if obj.k == "c" then
			flight.loot += value
		elseif obj.k == "b" then
			flight.loot += value * Config.Flight.bigCrystalValue
		elseif obj.k == "k" then
			local heal = maxDur * Config.Flight.repairKit
			data.durability = math.min(maxDur, data.durability + heal)
			Remotes.Durability:FireClient(player, data.durability, maxDur, heal)
		end
	end
end

local function flightTick(session, dt: number)
	local flight = session.flight
	if not flight or flight.ended then
		return
	end
	local elapsed = os.clock() - flight.startClock
	if elapsed <= 0 then
		return
	end
	local data = session.data
	data.durability = math.max(0, data.durability - Config.Flight.baseWear * flight.difficulty * dt)
	if os.clock() - flight.lastDurabilitySent > 1 then
		flight.lastDurabilitySent = os.clock()
		Remotes.Durability:FireClient(session.player, data.durability, Formulas.maxDurability(data.upgrades), 0)
	end
	if data.durability <= 0 then
		endFlight(session, false)
	elseif elapsed >= flight.duration then
		endFlight(session, true)
	end
end

---------------------------------------------------------------- общий цикл
local function statusText(session): string
	local job = session.data.job
	if job then
		local def = Formulas.shipUpgrade(job.key)
		return ("%s %s %d%%"):format(def.icon, def.name, math.floor(job.work / job.total * 100))
	end
	local data = session.data
	local maxDur = Formulas.maxDurability(data.upgrades)
	if data.durability < maxDur - 0.5 then
		return ("🔧 ремонт %d%%"):format(math.floor(data.durability / maxDur * 100))
	end
	return ""
end

local function hangarTick(session, dt: number)
	if session.flight then
		return
	end
	local before = session.data.durability
	local hadJob = session.data.job ~= nil
	work(session, dt, session.repairRate)
	if hadJob or session.data.durability ~= before then
		StateService.markDirty(session)
	end
	local ship = ShipService.getShip(session.player)
	if ship and ship.PrimaryPart then
		local text = statusText(session)
		local tag = ship.PrimaryPart:FindFirstChild("Tag")
		if tag then
			(tag :: any).Status.Text = text
		end
		local sparks = ship.PrimaryPart:FindFirstChild("Sparks")
		if sparks then
			(sparks :: ParticleEmitter).Enabled = text ~= ""
		end
	end
end

function ShipService.start()
	DataService.onLoaded(function(session, offline)
		-- прогресс, пока игрока не было: пришельцев нет, но и спешить некому
		if offline > 5 then
			work(session, offline, Config.OfflineRate)
		end
		local player = session.player
		ShipService.refreshShip(session, true)
		player.CharacterAdded:Connect(function(character)
			onCharacterAdded(player, character)
		end)
		if player.Character then
			onCharacterAdded(player, player.Character)
		end
		if offline > 60 and session.loaded then
			StateService.notify(player, ("С возвращением! Пока тебя не было, дроны чинили корабль %s"):format(Formulas.formatTime(offline)), "info")
		end
	end)
	DataService.onRemoving(function(session)
		ShipService.removeShip(session.player)
		-- если вышел посреди полёта, остаётся на старой планете
	end)

	Remotes.StartUpgrade.OnServerEvent:Connect(startUpgrade)
	Remotes.Launch.OnServerEvent:Connect(launch)
	Remotes.FlightReport.OnServerEvent:Connect(report)

	task.spawn(function()
		local last = os.clock()
		while true do
			task.wait(0.25)
			local now = os.clock()
			local dt = now - last
			last = now
			for _, session in DataService.all() do
				if session.flight then
					flightTick(session, dt)
				else
					hangarTick(session, dt)
				end
			end
		end
	end)
end

return ShipService
