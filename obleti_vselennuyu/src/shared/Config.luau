-- Все настройки игры в одном месте: планеты, цены, время улучшений, пришельцы, полёт.
-- Баланс меняется здесь, код трогать не нужно.

local Config = {}

---------------------------------------------------------------- мир
Config.MaxPlayers = 8 -- столько посадочных площадок на каждой планете (поставь такой же размер сервера)
Config.PlanetSpacing = 3000 -- расстояние между планетами в мире (стады)
Config.PlanetRadius = 340 -- радиус поверхности планеты
Config.PadRadius = 95 -- на каком расстоянии от центра стоят площадки
Config.SaveInterval = 60 -- автосохранение, секунды

---------------------------------------------------------------- планеты
-- Небо планеты: туманности (цвета облаков), полярное сияние (nil = нет), сколько звёзд видно.
export type Sky = {
	nebula: { Color3 },
	aurora: { Color3 }?,
	stars: number, -- звёзд на небе ночью, до 5000
	galaxy: boolean?,
}

export type Planet = {
	id: string,
	name: string,
	ground: Color3,
	material: Enum.Material,
	accent: Color3,
	decor: string,
	alien: string?,
	value: number, -- множитель ценности кристаллов на этой планете
	clockTime: number,
	ambient: Color3,
	atmosphere: Color3,
	haze: number,
	sky: Sky,
	kind: string, -- подпись под названием
}

Config.Planets = {
	{
		id = "earth", name = "Земля", kind = "Дом, точка старта", ground = Color3.fromRGB(96, 168, 82), material = Enum.Material.Grass,
		accent = Color3.fromRGB(255, 140, 40), decor = "earth", alien = nil, value = 1,
		clockTime = 14.5, ambient = Color3.fromRGB(110, 120, 140), atmosphere = Color3.fromRGB(170, 200, 255), haze = 1,
		sky = { nebula = { Color3.fromRGB(90, 120, 255), Color3.fromRGB(170, 90, 255) }, stars = 3000 }, -- днём сияния нет
	},
	{
		id = "lhs1140b", name = "LHS 1140 b", kind = "Ледяная суперземля", ground = Color3.fromRGB(205, 232, 255), material = Enum.Material.Snow,
		accent = Color3.fromRGB(120, 220, 255), decor = "ice", alien = "Iceling", value = 1.6,
		clockTime = 20.6, ambient = Color3.fromRGB(110, 140, 185), atmosphere = Color3.fromRGB(190, 230, 255), haze = 2,
		sky = { nebula = { Color3.fromRGB(80, 200, 255), Color3.fromRGB(120, 140, 255) }, aurora = { Color3.fromRGB(60, 255, 190), Color3.fromRGB(140, 90, 255) }, stars = 5000 },
	},
	{
		id = "cancri55e", name = "55 Cancri e", kind = "Лавовый мир", ground = Color3.fromRGB(58, 40, 38), material = Enum.Material.Basalt,
		accent = Color3.fromRGB(255, 90, 20), decor = "lava", alien = "Ember", value = 2.6,
		clockTime = 18.2, ambient = Color3.fromRGB(150, 80, 60), atmosphere = Color3.fromRGB(255, 130, 80), haze = 2.5,
		sky = { nebula = { Color3.fromRGB(255, 110, 50), Color3.fromRGB(255, 60, 90) }, stars = 2500 },
	},
	{
		id = "trappist1e", name = "TRAPPIST-1e", kind = "Грибной лес", ground = Color3.fromRGB(110, 70, 140), material = Enum.Material.Grass,
		accent = Color3.fromRGB(255, 120, 200), decor = "shrooms", alien = "Sporik", value = 4,
		clockTime = 19.4, ambient = Color3.fromRGB(140, 100, 170), atmosphere = Color3.fromRGB(230, 160, 255), haze = 2,
		sky = { nebula = { Color3.fromRGB(255, 110, 220), Color3.fromRGB(120, 255, 200) }, aurora = { Color3.fromRGB(255, 120, 230), Color3.fromRGB(255, 220, 120) }, stars = 4000, galaxy = true },
	},
	{
		id = "kepler452b", name = "Kepler-452b", kind = "Планета роботов", ground = Color3.fromRGB(70, 75, 90), material = Enum.Material.DiamondPlate,
		accent = Color3.fromRGB(80, 255, 160), decor = "tech", alien = "Drone", value = 6.5,
		clockTime = 0.5, ambient = Color3.fromRGB(90, 110, 130), atmosphere = Color3.fromRGB(90, 255, 180), haze = 1.5,
		sky = { nebula = { Color3.fromRGB(60, 255, 170), Color3.fromRGB(60, 120, 255) }, aurora = { Color3.fromRGB(80, 255, 140), Color3.fromRGB(60, 160, 255) }, stars = 5000, galaxy = true },
	},
	{
		id = "hd189733b", name = "HD 189733 b", kind = "Облачный гигант", ground = Color3.fromRGB(235, 225, 250), material = Enum.Material.SmoothPlastic,
		accent = Color3.fromRGB(170, 120, 255), decor = "clouds", alien = "Jelly", value = 10,
		clockTime = 12, ambient = Color3.fromRGB(160, 150, 200), atmosphere = Color3.fromRGB(220, 200, 255), haze = 3,
		sky = { nebula = { Color3.fromRGB(70, 110, 255), Color3.fromRGB(200, 160, 255) }, stars = 3500 },
	},
	{
		id = "ton618", name = "TON 618", kind = "Станция у сверхмассивной чёрной дыры", ground = Color3.fromRGB(40, 25, 70), material = Enum.Material.Slate,
		accent = Color3.fromRGB(255, 220, 80), decor = "core", alien = "Saucer", value = 16,
		clockTime = 0, ambient = Color3.fromRGB(120, 90, 170), atmosphere = Color3.fromRGB(150, 100, 255), haze = 1,
		sky = { nebula = { Color3.fromRGB(170, 80, 255), Color3.fromRGB(255, 130, 60) }, aurora = { Color3.fromRGB(190, 90, 255), Color3.fromRGB(255, 160, 80) }, stars = 5000, galaxy = true },
	},
} :: { Planet }

-- Названия: настоящие экзопланеты из каталогов (LHS, Cancri, TRAPPIST, Kepler, HD),
-- а TON 618 это реальный квазар с одной из самых массивных известных чёрных дыр.

-- Маршрут i ведёт с планеты i на планету i+1.
-- distance делится на скорость корабля = длительность полёта; difficulty усиливает износ и число астероидов.
Config.Routes = {
	{ distance = 2400, difficulty = 0.7 }, -- первый полёт мягкий, чтобы новичок долетел
	{ distance = 3600, difficulty = 1.5 },
	{ distance = 5200, difficulty = 2.1 },
	{ distance = 7000, difficulty = 2.8 },
	{ distance = 9200, difficulty = 3.6 },
	{ distance = 12000, difficulty = 4.5 },
}

---------------------------------------------------------------- чёрные дыры (в полёте)
-- Притягивают корабль. Упал за горизонт событий: сильный урон.
-- Пролетел рядом и вырвался: «гравитационная праща», бонус кристаллов.
Config.BlackHoles = {
	fromRoute = 2, -- с какого маршрута появляются
	perRoute = { 0, 1, 1, 2, 2, 3 }, -- сколько дыр на маршруте i
	horizon = 5, -- радиус горизонта событий (стады)
	pullRadius = 26, -- в этом радиусе тянет
	pullStrength = 70, -- сила притяжения
	damage = 0.35, -- доля макс. прочности за падение в дыру (щит уменьшает)
	slingReward = 10, -- кристаллов (x ценность планеты) за пролёт рядом
}

---------------------------------------------------------------- метеориты
-- В полёте: метеоритный дождь, быстрые горящие камни.
Config.FlightMeteors = {
	fromRoute = 2,
	showersPerRoute = { 0, 1, 1, 2, 2, 3 },
	perShower = 12, -- метеоритов в одном дожде
	showerLength = 4, -- секунд
	damage = 0.6, -- урон относительно астероида
	speedMult = 1.8, -- летят быстрее астероидов
}
-- На планетах: метеоритный дождь падает на площадку. Сбей метеорит в воздухе
-- или подбери осколок с земли. Попадание в корабль добавляет работы ремонту.
Config.PlanetMeteors = {
	fromPlanet = 2,
	firstDelay = { 20, 40 }, -- первый дождь после посадки
	interval = { 55, 85 }, -- секунд между дождями
	count = { 4, 7 },
	fallTime = 3.2, -- сколько секунд падает метеорит
	hp = 2,
	shootReward = 3, -- x ценность планеты
	chunkReward = 5, -- x ценность планеты, осколок на земле
	chunkLifetime = 45,
	shipDamage = 0.06, -- доля макс. прочности при попадании в корабль
	hitRadius = 9,
}

-- Суперудар «Звёздный взрыв»: копится от сбитых пришельцев, сносит всех вокруг игрока.
Config.Ultimate = {
	name = "Звёздный взрыв",
	chargePerKill = 0.1, -- обычный пришелец, 10 штук на полный заряд
	leaderCharge = 0.35, -- вожак
	meteorCharge = 0.05, -- сбитый метеорит
	radius = 70, -- кого задевает
	windup = 0.7, -- секунд замаха до удара (совпадает с катсценой у клиента)
	rewardMult = 1.5, -- награда за сбитых суперударом
	color = Color3.fromRGB(205, 90, 255),
	color2 = Color3.fromRGB(90, 210, 255),
}

---------------------------------------------------------------- улучшения корабля (идут по таймеру в ангаре)
export type Upgrade = {
	key: string,
	name: string,
	icon: string,
	desc: string,
	maxLevel: number,
	baseCost: number,
	costGrowth: number,
	baseTime: number,
	timeGrowth: number,
	statText: string,
}

Config.ShipUpgrades = {
	{ key = "hull", name = "Корпус", icon = "🛡", desc = "Больше прочности", maxLevel = 12,
		baseCost = 15, costGrowth = 1.55, baseTime = 12, timeGrowth = 1.3, statText = "Прочность %d" },
	{ key = "engine", name = "Двигатель", icon = "🔥", desc = "Быстрее летишь", maxLevel = 12,
		baseCost = 18, costGrowth = 1.55, baseTime = 14, timeGrowth = 1.3, statText = "Скорость %d" },
	{ key = "shield", name = "Щит", icon = "💠", desc = "Меньше урона от астероидов", maxLevel = 12,
		baseCost = 20, costGrowth = 1.58, baseTime = 15, timeGrowth = 1.3, statText = "Защита %d%%" },
	{ key = "magnet", name = "Магнит", icon = "🧲", desc = "Притягивает кристаллы", maxLevel = 10,
		baseCost = 12, costGrowth = 1.6, baseTime = 10, timeGrowth = 1.32, statText = "Радиус %d" },
} :: { Upgrade }

-- С какого уровня улучшения корабль меняет внешний вид (модули _1, _2, _3 из Blender)
Config.TierLevels = { 1, 4, 8 }

---------------------------------------------------------------- оружие игрока (покупается сразу, без таймера)
export type WeaponUpgrade = {
	key: string,
	name: string,
	icon: string,
	maxLevel: number,
	baseCost: number,
	costGrowth: number,
	statText: string,
}

Config.WeaponUpgrades = {
	{ key = "damage", name = "Мощность лазера", icon = "⚡", maxLevel = 15, baseCost = 10, costGrowth = 1.5, statText = "Урон %d" },
	{ key = "rate", name = "Скорострельность", icon = "🔫", maxLevel = 10, baseCost = 12, costGrowth = 1.55, statText = "%.2f выстр/с" },
} :: { WeaponUpgrade }

Config.Weapon = {
	range = 150, -- дальность лазера
	baseCooldown = 0.55, -- секунд между выстрелами на 1 уровне
	cooldownFactor = 0.88, -- каждый уровень скорострельности умножает паузу на это число
	beamColor = Color3.fromRGB(80, 230, 255),
}

Config.Turret = {
	costs = { 120, 900 }, -- цены за 1-ю и 2-ю турели (ещё одна даётся геймпассом)
	cooldown = 1.4,
	range = 75,
	damageMult = 0.6, -- от урона лазера игрока
	beamColor = Color3.fromRGB(255, 220, 80),
}

---------------------------------------------------------------- пришельцы
export type Alien = {
	name: string,
	mesh: string,
	color: Color3,
	hp: number,
	speed: number,
	drop: number,
}

Config.Aliens = {
	Iceling = { name = "Ледяник", mesh = "Alien_Iceling", color = Color3.fromRGB(180, 230, 255), hp = 3, speed = 10, drop = 3 },
	Ember = { name = "Искрун", mesh = "Alien_Ember", color = Color3.fromRGB(255, 100, 30), hp = 3, speed = 17, drop = 3 },
	Sporik = { name = "Спорик", mesh = "Alien_Sporik", color = Color3.fromRGB(255, 120, 200), hp = 5, speed = 12, drop = 4 },
	Drone = { name = "Дрон", mesh = "Alien_Drone", color = Color3.fromRGB(190, 195, 205), hp = 7, speed = 15, drop = 5 },
	Jelly = { name = "Медуза", mesh = "Alien_Jelly", color = Color3.fromRGB(150, 80, 240), hp = 9, speed = 9, drop = 6 },
	Saucer = { name = "Тарелка", mesh = "Alien_Saucer", color = Color3.fromRGB(110, 230, 110), hp = 12, speed = 16, drop = 8 },
} :: { [string]: Alien }

Config.Waves = {
	firstDelay = 6, -- через сколько секунд после посадки первая волна
	interval = 26, -- пауза между волнами
	baseCount = 2,
	perPlanet = 1, -- +пришельцев в волне за каждую следующую планету
	maxAlive = 10, -- больше этого на одного игрока не бывает
	leaderEvery = 3, -- каждая N-я волна с вожаком
	leaderHp = 5, -- вожак: здоровье x5
	leaderDrop = 8, -- награда x8
	leaderScale = 1.8,
	leaderWeight = 2, -- вожак тормозит ремонт как два обычных
	hpPerGalaxy = 0.35, -- в каждой новой галактике пришельцы крепче на 35%
}

Config.SlowPerAlien = 0.1 -- каждый пришелец на корабле -10% к скорости ремонта
Config.MinRepairRate = 0.5 -- но не ниже 50%: улучшение никогда не останавливается
Config.OfflineRate = 0.5 -- пока игрока нет в игре, корабль чинится на 50%

---------------------------------------------------------------- ремонт и полёт
Config.Repair = {
	perSecond = 0.02, -- доля макс. прочности в секунду (при скорости ремонта 100%)
	minToLaunch = 0.25, -- взлететь можно, если прочность не меньше 25%
}

Config.Flight = {
	cutsceneEarth = 9, -- длительность взлёта с Земли (сек)
	cutsceneOther = 4.5,
	minDuration = 25,
	maxDuration = 80,
	baseWear = 0.5, -- износ в секунду (умножается на difficulty)
	hitDamage = 14, -- урон от астероида (умножается на difficulty и снижается щитом)
	repairKit = 0.15, -- ремкомплект чинит 15% прочности
	asteroidsPerSec = 0.9, -- (умножается на sqrt(difficulty))
	crystalPerSec = 1.3,
	bigCrystalValue = 6,
	laneHalfWidth = 34,
	laneHalfHeight = 18,
	visualSpeed = 170, -- как быстро объекты летят навстречу (только картинка)
	failKeep = 0.5, -- при крушении сохраняется 50% собранного
}

---------------------------------------------------------------- перерождение, награды, коды
Config.Rebirth = { bonusPerGalaxy = 0.5 } -- каждая новая галактика: +50% к доходу
Config.StartCrystals = 25
Config.Daily = { cooldownHours = 20, base = 40 }
Config.Codes = {
	KOSMOS = 50,
	START = 100,
}

---------------------------------------------------------------- монетизация (0 = выключено)
-- Создай геймпассы и товары на странице игры (Creator Hub) и впиши сюда их ID.
Config.GamePasses = {
	FastRepair = { id = 0, name = "Ремонт x2", desc = "Улучшения идут в 2 раза быстрее", icon = "⚙" },
	ExtraTurret = { id = 0, name = "Доп. турель", desc = "+1 турель у корабля", icon = "🗼" },
	Vip = { id = 0, name = "VIP", desc = "+25% кристаллов везде", icon = "👑" },
}
Config.Products = {
	FinishUpgrade = { id = 0, name = "Закончить улучшение", icon = "⚡" },
	FullRepair = { id = 0, name = "Полный ремонт", icon = "🔧" },
}
Config.VipBonus = 0.25

---------------------------------------------------------------- связь с другой игрой
Config.CrossPromo = {
	placeId = 0, -- ID места Mix & Steal; 0 = портал не появится
	title = "Mix & Steal",
	reward = 75, -- разовая награда за первый переход
}

---------------------------------------------------------------- звуки (id из Creator Store; пусто = без звука)
Config.Sounds = {
	Laser = "",
	AlienPop = "",
	Hit = "",
	Crystal = "",
	Launch = "",
	Upgrade = "",
	Music = "",
}

return Config
