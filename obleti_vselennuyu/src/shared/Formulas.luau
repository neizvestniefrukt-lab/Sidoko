-- Формулы баланса. Одни и те же на сервере и в интерфейсе, чтобы цифры совпадали.

local Config = require(script.Parent.Config)

local Formulas = {}

local shipByKey = {}
for _, def in Config.ShipUpgrades do
	shipByKey[def.key] = def
end
local weaponByKey = {}
for _, def in Config.WeaponUpgrades do
	weaponByKey[def.key] = def
end

function Formulas.shipUpgrade(key: string)
	return shipByKey[key]
end

function Formulas.weaponUpgrade(key: string)
	return weaponByKey[key]
end

-- Цена перехода с level на level+1
function Formulas.cost(def, level: number): number
	return math.floor(def.baseCost * def.costGrowth ^ (level - 1) + 0.5)
end

-- Сколько секунд работы нужно на улучшение (при скорости ремонта 100%)
function Formulas.upgradeTime(def, level: number): number
	return math.floor(def.baseTime * def.timeGrowth ^ (level - 1) + 0.5)
end

function Formulas.shipStat(key: string, level: number): number
	if key == "hull" then
		return 100 + 35 * (level - 1)
	elseif key == "engine" then
		return 60 + 18 * (level - 1)
	elseif key == "shield" then
		return math.min(0.6, 0.05 * (level - 1)) * 100
	elseif key == "magnet" then
		return 5 + 1.6 * (level - 1)
	end
	return 0
end

function Formulas.weaponStat(key: string, level: number): number
	if key == "damage" then
		return level
	elseif key == "rate" then
		return 1 / Formulas.cooldown(level)
	end
	return 0
end

function Formulas.cooldown(rateLevel: number): number
	return Config.Weapon.baseCooldown * Config.Weapon.cooldownFactor ^ (rateLevel - 1)
end

-- Уровень внешнего вида модуля: 1, 2 или 3
function Formulas.tier(level: number): number
	local tier = 1
	for i, need in Config.TierLevels do
		if level >= need then
			tier = i
		end
	end
	return tier
end

function Formulas.maxDurability(upgrades): number
	return Formulas.shipStat("hull", upgrades.hull)
end

function Formulas.shieldFactor(upgrades): number
	return 1 - Formulas.shipStat("shield", upgrades.shield) / 100
end

function Formulas.flightDuration(planet: number, upgrades): number
	local route = Config.Routes[planet]
	if not route then
		return 0
	end
	local speed = Formulas.shipStat("engine", upgrades.engine)
	return math.clamp(route.distance / speed, Config.Flight.minDuration, Config.Flight.maxDuration)
end

-- Общий множитель дохода: галактики + VIP
function Formulas.incomeMultiplier(galaxy: number, vip: boolean?): number
	local mult = 1 + Config.Rebirth.bonusPerGalaxy * galaxy
	if vip then
		mult += Config.VipBonus
	end
	return mult
end

function Formulas.formatTime(seconds: number): string
	seconds = math.max(0, math.ceil(seconds))
	if seconds >= 3600 then
		return string.format("%dч %02dм", seconds // 3600, (seconds % 3600) // 60)
	elseif seconds >= 60 then
		return string.format("%dм %02dс", seconds // 60, seconds % 60)
	end
	return string.format("%dс", seconds)
end

function Formulas.formatNumber(n: number): string
	n = math.floor(n)
	if n >= 1e9 then
		return string.format("%.1fB", n / 1e9)
	elseif n >= 1e6 then
		return string.format("%.1fM", n / 1e6)
	elseif n >= 1e4 then
		return string.format("%.1fK", n / 1e3)
	end
	return tostring(n)
end

return Formulas
