-- Отправка состояния игрока в интерфейс и общие действия с кристаллами.

local Players = game:GetService("Players")

local Shared = game:GetService("ReplicatedStorage"):WaitForChild("Shared")
local Config = require(Shared.Config)
local Formulas = require(Shared.Formulas)
local Remotes = require(Shared.Remotes)

local DataService = require(script.Parent.DataService)

local StateService = {}

function StateService.speedMultiplier(session): number
	return session.passes.FastRepair and 2 or 1
end

function StateService.maxTurrets(session): number
	return #Config.Turret.costs + (session.passes.ExtraTurret and 1 or 0)
end

function StateService.turretCount(session): number
	return session.data.turrets + (session.passes.ExtraTurret and 1 or 0)
end

function StateService.multiplier(session): number
	return Formulas.incomeMultiplier(session.data.galaxy, session.passes.Vip)
end

-- Начислить кристаллы с учётом галактики и VIP. Возвращает, сколько реально начислено.
function StateService.reward(session, base: number): number
	local amount = math.floor(base * StateService.multiplier(session) + 0.5)
	if amount > 0 then
		session.data.crystals += amount
		StateService.markDirty(session)
	end
	return amount
end

function StateService.spend(session, cost: number): boolean
	if session.data.crystals < cost then
		return false
	end
	session.data.crystals -= cost
	StateService.markDirty(session)
	return true
end

function StateService.notify(player: Player, text: string, kind: string?)
	Remotes.Notify:FireClient(player, text, kind or "info")
end

function StateService.markDirty(session)
	session.dirtyState = true
end

local function snapshot(session)
	local data = session.data
	local job = data.job
	local dailyLeft = data.lastDaily + Config.Daily.cooldownHours * 3600 - os.time()
	return {
		crystals = data.crystals,
		planet = data.planet,
		galaxy = data.galaxy,
		durability = data.durability,
		maxDurability = Formulas.maxDurability(data.upgrades),
		upgrades = data.upgrades,
		weapon = data.weapon,
		turrets = StateService.turretCount(session),
		boughtTurrets = data.turrets,
		maxTurrets = StateService.maxTurrets(session),
		job = job and { key = job.key, work = job.work, total = job.total, toLevel = job.toLevel } or nil,
		repairRate = session.repairRate,
		speedMult = StateService.speedMultiplier(session),
		passes = session.passes,
		multiplier = StateService.multiplier(session),
		dailyIn = math.max(0, dailyLeft),
		inFlight = session.flight ~= nil,
		crossPromoClaimed = data.crossPromoClaimed,
		saveError = session.player:GetAttribute("SaveError") == true,
	}
end

local function planetName(session): string
	local planet = Config.Planets[session.data.planet]
	return planet and planet.name or "?"
end

function StateService.push(session)
	session.dirtyState = false
	local player = session.player
	if player.Parent ~= Players then
		return
	end
	Remotes.State:FireClient(player, snapshot(session))
	-- таблица игроков (Tab)
	local stats = player:FindFirstChild("leaderstats")
	if stats then
		local planet = stats:FindFirstChild("Планета")
		local galaxy = stats:FindFirstChild("Галактика")
		if planet then
			(planet :: StringValue).Value = planetName(session)
		end
		if galaxy then
			(galaxy :: IntValue).Value = session.data.galaxy + 1
		end
	end
end

local function makeLeaderstats(player: Player)
	local stats = Instance.new("Folder")
	stats.Name = "leaderstats"
	local galaxy = Instance.new("IntValue")
	galaxy.Name = "Галактика"
	galaxy.Value = 1
	galaxy.Parent = stats
	local planet = Instance.new("StringValue")
	planet.Name = "Планета"
	planet.Value = "Земля"
	planet.Parent = stats
	stats.Parent = player
end

function StateService.start()
	DataService.onLoaded(function(session)
		makeLeaderstats(session.player)
		StateService.push(session)
	end)
	Remotes.ClientReady.OnServerEvent:Connect(function(player)
		local session = DataService.get(player)
		if session then
			StateService.push(session)
		end
	end)
	task.spawn(function()
		while true do
			task.wait(0.3)
			for _, session in DataService.all() do
				if session.dirtyState then
					StateService.push(session)
				end
			end
		end
	end)
end

return StateService
