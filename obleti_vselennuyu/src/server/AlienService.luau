-- Пришельцы: прилетают волнами к кораблю игрока, облепляют его и замедляют ремонт.
-- Игрок отстреливается лазером (без крови: пришелец просто исчезает), турели помогают.

local Players = game:GetService("Players")
local RunService = game:GetService("RunService")
local Workspace = game:GetService("Workspace")

local Shared = game:GetService("ReplicatedStorage"):WaitForChild("Shared")
local Config = require(Shared.Config)
local Formulas = require(Shared.Formulas)
local Models = require(Shared.Models)
local Remotes = require(Shared.Remotes)

local DataService = require(script.Parent.DataService)
local StateService = require(script.Parent.StateService)
local ShipService = require(script.Parent.ShipService)
local WorldService = require(script.Parent.WorldService)

local AlienService = {}

type AlienState = {
	id: number,
	model: Model,
	owner: Player,
	planet: number,
	def: any,
	hp: number,
	maxHp: number,
	weight: number,
	speed: number,
	drop: number,
	attached: boolean,
	offset: Vector3,
	phase: number,
	bar: Frame?,
	-- только у метеоритов
	meteor: boolean?,
	fallFrom: Vector3?,
	fallTo: Vector3?,
	fallStart: number?,
}

local aliens: { [number]: AlienState } = {}
local nextId = 0
local waves: { [Player]: { nextAt: number, index: number, planet: number, meteorAt: number } } = {}
local turrets: { [Player]: { key: string, list: { { model: Model, head: Model?, nextShot: number } } } } = {}
local rnd = Random.new()
local impact: (any, any, CFrame) -> ()
local meteorShower: (any) -> ()

---------------------------------------------------------------- создание и удаление
local function addHealthBar(model: Model): Frame
	local gui = Instance.new("BillboardGui")
	gui.Size = UDim2.fromOffset(60, 8)
	gui.StudsOffsetWorldSpace = Vector3.new(0, 3.2, 0)
	gui.MaxDistance = 90
	gui.Parent = model.PrimaryPart
	local back = Instance.new("Frame")
	back.Size = UDim2.fromScale(1, 1)
	back.BackgroundColor3 = Color3.fromRGB(30, 30, 40)
	back.BorderSizePixel = 0
	back.Parent = gui
	local fill = Instance.new("Frame")
	fill.Name = "Fill"
	fill.Size = UDim2.fromScale(1, 1)
	fill.BackgroundColor3 = Color3.fromRGB(110, 255, 120)
	fill.BorderSizePixel = 0
	fill.Parent = back
	return fill
end

local function countFor(player: Player): number
	local n = 0
	for _, a in aliens do
		if a.owner == player then
			n += 1
		end
	end
	return n
end

local function remove(id: number)
	local a = aliens[id]
	if not a then
		return
	end
	aliens[id] = nil
	if a.model then
		a.model:Destroy()
	end
end

local function spawnAlien(session, typeKey: string, leader: boolean)
	local ship = ShipService.getShip(session.player)
	if not ship then
		return
	end
	local def = Config.Aliens[typeKey]
	local data = session.data
	nextId += 1
	local id = nextId
	local model = Models.buildAlien(typeKey, leader)
	local hp = def.hp * (1 + Config.Waves.hpPerGalaxy * data.galaxy) * (leader and Config.Waves.leaderHp or 1)
	model:SetAttribute("AlienId", id)
	model:SetAttribute("Owner", session.player.UserId)
	model:SetAttribute("Leader", leader)

	local shipPos = ship:GetPivot().Position
	local angle = rnd:NextNumber(0, math.pi * 2)
	local dist = rnd:NextNumber(70, 110)
	local start = shipPos + Vector3.new(math.cos(angle) * dist, rnd:NextNumber(20, 40), math.sin(angle) * dist)
	model:PivotTo(CFrame.lookAt(start, shipPos))
	model.Parent = Workspace.Aliens

	local alien: AlienState = {
		id = id,
		model = model,
		owner = session.player,
		planet = data.planet,
		def = def,
		hp = hp,
		maxHp = hp,
		weight = leader and Config.Waves.leaderWeight or 1,
		speed = def.speed * rnd:NextNumber(0.85, 1.15) * (leader and 0.8 or 1),
		drop = def.drop * (leader and Config.Waves.leaderDrop or 1) * Config.Planets[data.planet].value,
		attached = false,
		-- точка на корпусе, куда пришелец прилипнет
		offset = Vector3.new(rnd:NextNumber(-5, 5), rnd:NextNumber(2, 4.5), rnd:NextNumber(-7, 6)),
		phase = rnd:NextNumber(0, math.pi * 2),
		bar = nil,
	}
	alien.bar = addHealthBar(model)
	aliens[id] = alien
end

local function spawnWave(session, state)
	local planet = Config.Planets[session.data.planet]
	if not planet.alien then
		return
	end
	state.index += 1
	local count = Config.Waves.baseCount + (session.data.planet - 2) * Config.Waves.perPlanet
	count = math.min(count, Config.Waves.maxAlive - countFor(session.player))
	local leader = state.index % Config.Waves.leaderEvery == 0
	if leader then
		StateService.notify(session.player, ("👾 Летит вожак: %s! Награда x%d"):format(Config.Aliens[planet.alien].name, Config.Waves.leaderDrop), "warn")
	end
	for i = 1, count do
		task.delay((i - 1) * 0.35, function()
			if session.flight or session.player.Parent ~= Players then
				return
			end
			spawnAlien(session, planet.alien, leader and i == 1)
		end)
	end
end

---------------------------------------------------------------- урон
local function muzzlePosition(player: Player): Vector3?
	local character = player.Character
	if not character then
		return nil
	end
	local tool = character:FindFirstChildWhichIsA("Tool")
	local handle = tool and tool:FindFirstChild("Handle")
	if handle and handle:IsA("BasePart") then
		return (handle.CFrame * CFrame.new(0, 0.1, -handle.Size.Z / 2)).Position
	end
	local root = character:FindFirstChild("HumanoidRootPart")
	return root and (root :: BasePart).Position or nil
end

local function kill(alien: AlienState, killer: Player?, byUltimate: boolean?)
	local pos = alien.model:GetPivot().Position
	local credited = 0
	local killerSession = killer and DataService.get(killer)
	if killerSession then
		credited = StateService.reward(killerSession, alien.drop)
		if not alien.meteor then
			killerSession.data.stats.aliens += 1
		end
		if not byUltimate and killerSession.charge < 1 then
			local U = Config.Ultimate
			local add = alien.meteor and U.meteorCharge or (alien.weight > 1 and U.leaderCharge or U.chargePerKill)
			killerSession.charge = math.min(1, killerSession.charge + add)
			Remotes.Charge:FireClient(killer, killerSession.charge)
		end
	end
	Remotes.AlienDied:FireAllClients(pos, alien.def.color, killer and killer.UserId or 0, credited, alien.weight > 1)
	remove(alien.id)
end

local function damage(alien: AlienState, amount: number, killer: Player?)
	alien.hp -= amount
	if alien.bar then
		alien.bar.Size = UDim2.fromScale(math.clamp(alien.hp / alien.maxHp, 0, 1), 1)
	end
	if alien.hp <= 0 then
		kill(alien, killer)
	end
end

local function onFire(player: Player, target: any)
	local session = DataService.get(player)
	if not session or session.flight then
		return
	end
	local now = os.clock()
	local cooldown = Formulas.cooldown(session.data.weapon.rate)
	if now - session.lastFire < cooldown * 0.8 then
		return
	end
	if typeof(target) ~= "Instance" or not target:IsDescendantOf(Workspace.Aliens) then
		return
	end
	local model = target:IsA("Model") and target or target:FindFirstAncestorWhichIsA("Model")
	local id = model and model:GetAttribute("AlienId")
	local alien = id and aliens[id]
	if not alien then
		return
	end
	local from = muzzlePosition(player)
	if not from then
		return
	end
	local to = alien.model:GetPivot().Position
	if (to - from).Magnitude > Config.Weapon.range + 15 then
		return
	end
	session.lastFire = now
	Remotes.Beam:FireAllClients(player.UserId, from, to, Config.Weapon.beamColor)
	damage(alien, Formulas.weaponStat("damage", session.data.weapon.damage), player)
end

---------------------------------------------------------------- суперудар
local function onUltimate(player: Player)
	local session = DataService.get(player)
	if not session or session.flight or session.charge < 1 then
		return
	end
	local character = player.Character
	local root = character and character:FindFirstChild("HumanoidRootPart") :: BasePart?
	if not root then
		return
	end
	local U = Config.Ultimate
	session.charge = 0
	Remotes.Charge:FireClient(player, 0)
	local center = root.CFrame.Position
	Remotes.UltimateFX:FireAllClients(player.UserId, center, root.CFrame.LookVector)
	task.delay(U.windup, function()
		if not player.Parent then
			return
		end
		for _, alien in aliens do
			if alien.model.Parent and (alien.model:GetPivot().Position - center).Magnitude <= U.radius then
				alien.drop = math.floor(alien.drop * U.rewardMult + 0.5)
				kill(alien, player, true)
			end
		end
	end)
end

---------------------------------------------------------------- турели
local TURRET_OFFSETS = {
	Vector3.new(-13, 0, 5),
	Vector3.new(13, 0, 5),
	Vector3.new(0, 0, 13),
}

local function rebuildTurrets(session)
	local player = session.player
	local count = session.flight and 0 or StateService.turretCount(session)
	local key = session.data.planet .. ":" .. count
	local current = turrets[player]
	if current and current.key == key then
		return
	end
	if current then
		for _, t in current.list do
			t.model:Destroy()
		end
	end
	local list = {}
	local pad = WorldService.padCFrame(session.data.planet, session.slot)
	for i = 1, math.min(count, #TURRET_OFFSETS) do
		local model = Instance.new("Model")
		model.Name = ("Turret_%d_%d"):format(player.UserId, i)
		local base = Models.prop("Turret_Base")
		local baseH = Models.height(base)
		local pos = pad:PointToWorldSpace(TURRET_OFFSETS[i])
		base:PivotTo(CFrame.new(pos + Vector3.new(0, baseH / 2, 0)))
		base.Parent = model
		local head = Models.prop("Turret_Head")
		head:PivotTo(CFrame.new(pos + Vector3.new(0, baseH + 0.6, 0)))
		head.Parent = model
		model.Parent = Workspace.Turrets
		table.insert(list, { model = model, head = head, nextShot = os.clock() + i * 0.4 })
	end
	turrets[player] = { key = key, list = list }
end

local function turretTick(session, now: number)
	local entry = turrets[session.player]
	if not entry then
		return
	end
	for _, t in entry.list do
		if now >= t.nextShot and t.head then
			local headPos = t.head:GetPivot().Position
			local best, bestDist = nil, Config.Turret.range
			for _, a in aliens do
				if a.owner == session.player then
					local d = (a.model:GetPivot().Position - headPos).Magnitude
					if d < bestDist then
						best, bestDist = a, d
					end
				end
			end
			if best then
				t.nextShot = now + Config.Turret.cooldown
				local to = best.model:GetPivot().Position
				t.head:PivotTo(CFrame.lookAt(headPos, to))
				local muzzle = (t.head:GetPivot() * CFrame.new(0, 0, -2)).Position
				Remotes.Beam:FireAllClients(0, muzzle, to, Config.Turret.beamColor)
				local dmg = math.max(0.5, Formulas.weaponStat("damage", session.data.weapon.damage) * Config.Turret.damageMult)
				damage(best, dmg, session.player)
			else
				t.nextShot = now + 0.3
			end
		end
	end
end

---------------------------------------------------------------- бластер в руке
local function giveBlaster(player: Player, character: Model)
	local humanoid = character:WaitForChild("Humanoid", 10) :: Humanoid?
	if not humanoid then
		return
	end
	local tool = Instance.new("Tool")
	tool.Name = "Бластер"
	tool.CanBeDropped = false
	tool.RequiresHandle = true
	tool.ToolTip = "Стреляй по пришельцам"
	local model = Models.prop("Blaster")
	local parts = {}
	for _, p in model:GetDescendants() do
		if p:IsA("BasePart") then
			table.insert(parts, p)
		end
	end
	local handle = model.PrimaryPart or parts[1]
	handle.Name = "Handle"
	for _, p in parts do
		p.Anchored = false
		p.CanCollide = false
		p.Massless = true
		p.CanQuery = false
		p.Parent = tool
		if p ~= handle then
			local weld = Instance.new("WeldConstraint")
			weld.Part0 = handle
			weld.Part1 = p
			weld.Parent = handle
		end
	end
	model:Destroy()
	tool.Grip = CFrame.new(0, -0.25, 0.15)
	tool.Parent = player:WaitForChild("Backpack")
	humanoid:EquipTool(tool)
end

---------------------------------------------------------------- метеориты на планете
local chunksFolder: Folder

local function spawnChunk(at: Vector3, value: number)
	local chunk = Models.meteorChunk()
	local h = Models.height(chunk)
	chunk:PivotTo(CFrame.new(at + Vector3.new(0, h / 2 - 0.3, 0)) * CFrame.Angles(0, rnd:NextNumber(0, 6), 0))
	local prompt = Instance.new("ProximityPrompt")
	prompt.ActionText = "Подобрать"
	prompt.ObjectText = "Осколок метеорита"
	prompt.HoldDuration = 0.3
	prompt.MaxActivationDistance = 12
	prompt.RequiresLineOfSight = false
	prompt.Parent = chunk.PrimaryPart
	local taken = false
	prompt.Triggered:Connect(function(player)
		local session = DataService.get(player)
		if taken or not session then
			return
		end
		taken = true
		local got = StateService.reward(session, Config.PlanetMeteors.chunkReward * value)
		Remotes.AlienDied:FireAllClients(chunk:GetPivot().Position, Color3.fromRGB(255, 140, 50), player.UserId, got, false)
		chunk:Destroy()
	end)
	chunk.Parent = chunksFolder
	task.delay(Config.PlanetMeteors.chunkLifetime, function()
		if chunk.Parent then
			chunk:Destroy()
		end
	end)
end

-- Метеорит долетел до земли
impact = function(a: AlienState, session, shipCF: CFrame)
	local at = a.fallTo :: Vector3
	local M = Config.PlanetMeteors
	local value = Config.Planets[a.planet].value
	Remotes.AlienDied:FireAllClients(at, Color3.fromRGB(255, 120, 40), 0, 0, true)
	if (shipCF.Position - at).Magnitude < M.hitRadius then
		local data = session.data
		local maxDur = Formulas.maxDurability(data.upgrades)
		data.durability = math.max(maxDur * 0.05, data.durability - maxDur * M.shipDamage * Formulas.shieldFactor(data.upgrades))
		StateService.notify(session.player, "☄ Метеорит попал в корабль! Ремонту прибавилось работы", "warn")
		StateService.markDirty(session)
	end
	spawnChunk(at, value)
	remove(a.id)
end

meteorShower = function(session)
	local ship = ShipService.getShip(session.player)
	if not ship then
		return
	end
	local M = Config.PlanetMeteors
	local data = session.data
	local value = Config.Planets[data.planet].value
	local pad = WorldService.padCFrame(data.planet, session.slot)
	local ground = pad.Position.Y
	StateService.notify(session.player, "☄ Метеоритный дождь! Сбивай метеориты, пока они не упали на корабль", "warn")
	local count = rnd:NextInteger(M.count[1], M.count[2])
	local side = rnd:NextNumber(0, math.pi * 2)
	for i = 1, count do
		task.delay((i - 1) * 0.55, function()
			if session.flight or session.player.Parent ~= Players or session.data.planet ~= data.planet then
				return
			end
			local shipPos = ship:GetPivot().Position
			local to
			if rnd:NextNumber() < 0.35 then
				to = shipPos + Vector3.new(rnd:NextNumber(-5, 5), 0, rnd:NextNumber(-5, 5))
			else
				local ang = rnd:NextNumber(0, math.pi * 2)
				local dist = rnd:NextNumber(12, 45)
				to = pad.Position + Vector3.new(math.cos(ang) * dist, 0, math.sin(ang) * dist)
			end
			to = Vector3.new(to.X, ground, to.Z)
			local dir = Vector3.new(math.cos(side), 0, math.sin(side))
			local from = to + dir * rnd:NextNumber(50, 80) + Vector3.new(0, rnd:NextNumber(90, 120), 0)
			nextId += 1
			local id = nextId
			local model = Models.meteor(rnd:NextNumber(0.8, 1.3))
			model:SetAttribute("AlienId", id)
			model:SetAttribute("Owner", session.player.UserId)
			model:SetAttribute("Meteor", true)
			for _, p in model:GetDescendants() do
				if p:IsA("BasePart") then
					p.CanQuery = true
				end
			end
			model:PivotTo(CFrame.lookAt(from, to))
			model.Parent = Workspace.Aliens
			local meteor: AlienState = {
				id = id,
				model = model,
				owner = session.player,
				planet = data.planet,
				def = { color = Color3.fromRGB(255, 130, 40) },
				hp = M.hp * (1 + Config.Waves.hpPerGalaxy * data.galaxy),
				maxHp = M.hp * (1 + Config.Waves.hpPerGalaxy * data.galaxy),
				weight = 0,
				speed = 0,
				drop = M.shootReward * value,
				attached = false,
				offset = Vector3.zero,
				phase = 0,
				bar = nil,
				meteor = true,
				fallFrom = from,
				fallTo = to,
				fallStart = os.clock(),
			}
			meteor.bar = addHealthBar(model)
			aliens[id] = meteor
		end)
	end
end

---------------------------------------------------------------- цикл
local function tick(dt: number)
	local now = os.clock()
	local weights: { [Player]: number } = {}

	for id, a in aliens do
		local session = DataService.get(a.owner)
		local ship = session and not session.flight and session.data.planet == a.planet and ShipService.getShip(a.owner)
		if not ship or not a.model.Parent then
			remove(id)
			continue
		end
		local shipCF = ship:GetPivot()
		if a.meteor then
			local fallFrom, fallTo = a.fallFrom :: Vector3, a.fallTo :: Vector3
			local p = (now - (a.fallStart :: number)) / Config.PlanetMeteors.fallTime
			if p >= 1 then
				impact(a, session, shipCF)
			else
				local pos = fallFrom:Lerp(fallTo, p * p) -- разгоняется к земле
				a.model:PivotTo(CFrame.lookAt(pos, fallTo) * CFrame.Angles(0, 0, now * 4))
			end
			continue
		end
		local target = shipCF:PointToWorldSpace(a.offset)
		local pos = a.model:GetPivot().Position
		if not a.attached then
			local delta = target - pos
			local dist = delta.Magnitude
			local step = a.speed * dt
			if dist <= step + 0.3 then
				a.attached = true
				pos = target
			else
				local wobble = Vector3.new(0, math.sin(now * 3 + a.phase) * 0.15, 0)
				pos += delta.Unit * step + wobble
			end
			a.model:PivotTo(CFrame.lookAt(pos, target))
		else
			-- сидит на корпусе и ковыряет его
			local bob = Vector3.new(math.sin(now * 7 + a.phase) * 0.15, math.sin(now * 4 + a.phase) * 0.35, 0)
			local p = target + bob
			a.model:PivotTo(CFrame.lookAt(p, shipCF.Position + Vector3.new(0, 1, 0)))
			weights[a.owner] = (weights[a.owner] or 0) + a.weight
		end
	end

	for player, session in DataService.all() do
		local weight = weights[player] or 0
		local rate = math.max(Config.MinRepairRate, 1 - Config.SlowPerAlien * weight)
		if session.flight then
			rate = 1
		end
		if math.abs(rate - session.repairRate) > 1e-3 then
			session.repairRate = rate
			StateService.markDirty(session)
		end

		-- волны
		local state = waves[player]
		if not state or state.planet ~= session.data.planet or session.flight then
			state = {
				nextAt = now + Config.Waves.firstDelay,
				index = 0,
				planet = session.data.planet,
				meteorAt = now + rnd:NextNumber(Config.PlanetMeteors.firstDelay[1], Config.PlanetMeteors.firstDelay[2]),
			}
			waves[player] = state
		else
			if now >= state.nextAt then
				state.nextAt = now + Config.Waves.interval
				spawnWave(session, state)
			end
			if now >= state.meteorAt then
				local M = Config.PlanetMeteors
				state.meteorAt = now + rnd:NextNumber(M.interval[1], M.interval[2])
				if session.data.planet >= M.fromPlanet then
					meteorShower(session)
				end
			end
		end

		rebuildTurrets(session)
		turretTick(session, now)
	end
end

function AlienService.start()
	chunksFolder = Instance.new("Folder")
	chunksFolder.Name = "Meteorites"
	chunksFolder.Parent = Workspace
	Remotes.Fire.OnServerEvent:Connect(onFire)
	Remotes.Ultimate.OnServerEvent:Connect(onUltimate)

	DataService.onLoaded(function(session)
		local player = session.player
		player.CharacterAdded:Connect(function(character)
			giveBlaster(player, character)
		end)
		if player.Character then
			task.spawn(giveBlaster, player, player.Character)
		end
	end)
	DataService.onRemoving(function(session)
		local player = session.player
		for id, a in aliens do
			if a.owner == player then
				remove(id)
			end
		end
		local entry = turrets[player]
		if entry then
			for _, t in entry.list do
				t.model:Destroy()
			end
		end
		turrets[player] = nil
		waves[player] = nil
	end)

	local acc = 0
	RunService.Heartbeat:Connect(function(dt)
		acc += dt
		if acc >= 1 / 20 then
			tick(acc)
			acc = 0
		end
	end)
end

return AlienService
