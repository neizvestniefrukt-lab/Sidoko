-- Сохранение прогресса игроков (DataStore) и сессии в памяти.
-- В Studio без включённого доступа к API прогресс просто не сохраняется, игра работает.

local DataStoreService = game:GetService("DataStoreService")
local Players = game:GetService("Players")
local RunService = game:GetService("RunService")

local Shared = game:GetService("ReplicatedStorage"):WaitForChild("Shared")
local Config = require(Shared.Config)

local DataService = {}

local STORE_NAME = "ObletiVselennuyu_v1"
local store: DataStore? = nil
do
	local ok, result = pcall(function()
		return DataStoreService:GetDataStore(STORE_NAME)
	end)
	if ok then
		store = result
	else
		warn("[Data] DataStore недоступен, прогресс не будет сохраняться:", result)
	end
end

export type Job = { key: string, work: number, total: number, toLevel: number }

export type Data = {
	version: number,
	crystals: number,
	planet: number,
	galaxy: number,
	durability: number,
	upgrades: { hull: number, engine: number, shield: number, magnet: number },
	weapon: { damage: number, rate: number },
	turrets: number,
	job: Job?,
	lastOnline: number,
	lastDaily: number,
	codes: { [string]: boolean },
	crossPromoClaimed: boolean,
	stats: { flights: number, aliens: number, crashes: number, bestPlanet: number },
}

local function defaultData(): Data
	return {
		version = 1,
		crystals = Config.StartCrystals,
		planet = 1,
		galaxy = 0,
		durability = 100,
		upgrades = { hull = 1, engine = 1, shield = 1, magnet = 1 },
		weapon = { damage = 1, rate = 1 },
		turrets = 0,
		job = nil,
		lastOnline = os.time(),
		lastDaily = 0,
		codes = {},
		crossPromoClaimed = false,
		stats = { flights = 0, aliens = 0, crashes = 0, bestPlanet = 1 },
	}
end
DataService.defaultData = defaultData

-- Дополняет старое сохранение новыми полями (если в будущих обновлениях появятся поля)
local function reconcile(data: any, template: any)
	for key, value in template do
		if data[key] == nil then
			data[key] = value
		elseif type(value) == "table" and type(data[key]) == "table" and next(value) ~= nil then
			reconcile(data[key], value)
		end
	end
	return data
end

-- Сессия: сохранённые данные + то, что живёт только пока игрок в игре
export type Session = {
	player: Player,
	data: Data,
	loaded: boolean, -- false = загрузка не удалась, сохранять нельзя (чтобы не затереть прогресс)
	slot: number,
	passes: { [string]: boolean },
	repairRate: number,
	flight: any?,
	lastFire: number,
	charge: number, -- заряд суперудара, не сохраняется
	dirtyState: boolean,
}

local sessions: { [Player]: Session } = {}
local usedSlots: { [number]: Player } = {}

local function takeSlot(player: Player): number
	for i = 1, Config.MaxPlayers do
		if not usedSlots[i] then
			usedSlots[i] = player
			return i
		end
	end
	-- серверов больше 8 человек не должно быть; на всякий случай делим площадки
	return (player.UserId % Config.MaxPlayers) + 1
end

local function key(player: Player): string
	return "p_" .. player.UserId
end

local function load(player: Player): (Data, boolean)
	if not store then
		return defaultData(), false
	end
	for attempt = 1, 3 do
		local ok, result = pcall(function()
			return (store :: DataStore):GetAsync(key(player))
		end)
		if ok then
			if result == nil then
				return defaultData(), true
			end
			return reconcile(result, defaultData()), true
		end
		warn(("[Data] не удалось загрузить %s (попытка %d): %s"):format(player.Name, attempt, tostring(result)))
		task.wait(attempt)
	end
	return defaultData(), false
end

function DataService.save(player: Player)
	local session = sessions[player]
	if not session or not session.loaded or not store then
		return
	end
	session.data.lastOnline = os.time()
	local snapshot = table.clone(session.data)
	local ok, err = pcall(function()
		(store :: DataStore):UpdateAsync(key(player), function()
			return snapshot
		end)
	end)
	if not ok then
		warn("[Data] не удалось сохранить", player.Name, err)
	end
end

local addedCallbacks: { (Session, number) -> () } = {}
local removingCallbacks: { (Session) -> () } = {}

-- callback(session, offlineSeconds) вызывается, когда данные игрока загружены
function DataService.onLoaded(callback: (Session, number) -> ())
	table.insert(addedCallbacks, callback)
end

function DataService.onRemoving(callback: (Session) -> ())
	table.insert(removingCallbacks, callback)
end

function DataService.get(player: Player): Session?
	return sessions[player]
end

function DataService.all(): { [Player]: Session }
	return sessions
end

local function onPlayerAdded(player: Player)
	local data, loaded = load(player)
	if not player.Parent then
		return
	end
	local offline = math.max(0, os.time() - (data.lastOnline or os.time()))
	data.lastOnline = os.time()
	local session: Session = {
		player = player,
		data = data,
		loaded = loaded,
		slot = takeSlot(player),
		passes = {},
		repairRate = 1,
		flight = nil,
		lastFire = 0,
		charge = 0,
		dirtyState = true,
	}
	sessions[player] = session
	player:SetAttribute("Slot", session.slot)
	if not loaded and store then
		player:SetAttribute("SaveError", true)
	end
	for _, callback in addedCallbacks do
		task.spawn(callback, session, offline)
	end
end

local function onPlayerRemoving(player: Player)
	local session = sessions[player]
	if not session then
		return
	end
	for _, callback in removingCallbacks do
		pcall(callback, session)
	end
	DataService.save(player)
	sessions[player] = nil
	if usedSlots[session.slot] == player then
		usedSlots[session.slot] = nil
	end
end

function DataService.start()
	Players.PlayerAdded:Connect(onPlayerAdded)
	Players.PlayerRemoving:Connect(onPlayerRemoving)
	for _, player in Players:GetPlayers() do
		task.spawn(onPlayerAdded, player)
	end

	task.spawn(function()
		while true do
			task.wait(Config.SaveInterval)
			for player in sessions do
				task.spawn(DataService.save, player)
			end
		end
	end)

	game:BindToClose(function()
		if RunService:IsStudio() and not store then
			return
		end
		local pending = 0
		for player in sessions do
			pending += 1
			task.spawn(function()
				DataService.save(player)
				pending -= 1
			end)
		end
		local started = os.clock()
		while pending > 0 and os.clock() - started < 25 do
			task.wait(0.1)
		end
	end)
end

return DataService
