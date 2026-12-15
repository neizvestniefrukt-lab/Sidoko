-- Сборка моделей: корабль из модулей, пришельцы, предметы.
-- Если в ReplicatedStorage есть папка/модель "Assets" с мешами из Blender (obleti_assets.fbx),
-- берутся они. Если нет, строится временная модель из деталей, чтобы игра работала сразу.

local ReplicatedStorage = game:GetService("ReplicatedStorage")

local Config = require(script.Parent.Config)
local Formulas = require(script.Parent.Formulas)
local ShipLayout = require(script.Parent.ShipLayout)

local Models = {}

local WHITE = Color3.fromRGB(236, 238, 244)
local LIGHT = Color3.fromRGB(178, 186, 199)
local DARK = Color3.fromRGB(56, 61, 74)
local GLASS = Color3.fromRGB(77, 217, 255)
local ORANGE = Color3.fromRGB(255, 140, 31)
local BLUE = Color3.fromRGB(46, 97, 242)
local PURPLE = Color3.fromRGB(153, 77, 242)
local TIER_ACCENT = { ORANGE, BLUE, PURPLE }

---------------------------------------------------------------- поиск мешей
local meshCache: { [string]: MeshPart | false } = {}

local function findMesh(name: string): MeshPart?
	local cached = meshCache[name]
	if cached ~= nil then
		return cached or nil
	end
	local assets = ReplicatedStorage:FindFirstChild("Assets")
	local found: MeshPart? = nil
	if assets then
		local inst = assets:FindFirstChild(name, true)
		if inst then
			if inst:IsA("MeshPart") then
				found = inst
			else
				found = inst:FindFirstChildWhichIsA("MeshPart", true)
			end
		end
	end
	-- кэшируем только найденное: Assets могут догрузиться позже
	if found then
		meshCache[name] = found
	end
	return found
end
Models.findMesh = findMesh

function Models.hasAssets(): boolean
	return findMesh("Hull_1") ~= nil
end

---------------------------------------------------------------- детали
local function part(parent: Instance, className: string, props: { [string]: any }): BasePart
	local p = Instance.new(className) :: BasePart
	p.Anchored = true
	p.CanCollide = false
	p.CanTouch = false
	p.TopSurface = Enum.SurfaceType.Smooth
	p.BottomSurface = Enum.SurfaceType.Smooth
	p.Material = Enum.Material.SmoothPlastic
	for k, v in props do
		(p :: any)[k] = v
	end
	p.Parent = parent
	return p
end
Models.part = part

-- Цилиндр, вытянутый вдоль оси Z
local function cylZ(parent, pos: Vector3, length: number, radius: number, color: Color3, material: Enum.Material?)
	return part(parent, "Part", {
		Shape = Enum.PartType.Cylinder,
		Size = Vector3.new(length, radius * 2, radius * 2),
		CFrame = CFrame.new(pos) * CFrame.Angles(0, math.pi / 2, 0),
		Color = color,
		Material = material or Enum.Material.SmoothPlastic,
	})
end

local function cylY(parent, pos: Vector3, length: number, radius: number, color: Color3, material: Enum.Material?)
	return part(parent, "Part", {
		Shape = Enum.PartType.Cylinder,
		Size = Vector3.new(length, radius * 2, radius * 2),
		CFrame = CFrame.new(pos) * CFrame.Angles(0, 0, math.pi / 2),
		Color = color,
		Material = material or Enum.Material.SmoothPlastic,
	})
end

local function ball(parent, pos: Vector3, diameter: number, color: Color3, material: Enum.Material?)
	return part(parent, "Part", {
		Shape = Enum.PartType.Ball,
		Size = Vector3.one * diameter,
		CFrame = CFrame.new(pos),
		Color = color,
		Material = material or Enum.Material.SmoothPlastic,
	})
end

local function meshClone(parent: Instance, name: string, size: Vector3, cf: CFrame): MeshPart?
	local source = findMesh(name)
	if not source then
		return nil
	end
	local m = source:Clone()
	m.Name = name
	m.Anchored = true
	m.CanCollide = false
	m.CanTouch = false
	m.Size = size
	m.CFrame = cf
	m.Parent = parent
	return m
end

---------------------------------------------------------------- корабль: временные модули из деталей
local function fallbackHull(folder: Instance, tier: number, info)
	local c, s = info.center, info.size
	local accent = TIER_ACCENT[tier]
	local bodyLen = s.Z * 0.62
	local bodyZ = c.Z + s.Z / 2 - bodyLen / 2
	local w, h = 2.6 + 0.25 * tier, 2.3 + 0.15 * tier
	part(folder, "Part", { Size = Vector3.new(w, h, bodyLen), CFrame = CFrame.new(0, 0, bodyZ), Color = WHITE })
	local noseLen = s.Z - bodyLen
	local noseZ = c.Z - s.Z / 2 + noseLen / 2
	part(folder, "WedgePart", { Size = Vector3.new(w, h / 2, noseLen), CFrame = CFrame.new(0, h / 4, noseZ), Color = WHITE })
	part(folder, "WedgePart", {
		Size = Vector3.new(w, h / 2, noseLen),
		CFrame = CFrame.new(0, -h / 4, noseZ) * CFrame.Angles(0, 0, math.pi),
		Color = LIGHT,
	})
	part(folder, "Part", {
		Size = Vector3.new(w * 0.6, 0.7, bodyLen * 0.35),
		CFrame = CFrame.new(0, h / 2 + 0.3, bodyZ - bodyLen * 0.25),
		Color = GLASS,
		Material = Enum.Material.Glass,
		Transparency = 0.15,
	})
	part(folder, "Part", { Size = Vector3.new(w + 0.1, h + 0.1, 0.8), CFrame = CFrame.new(0, 0, bodyZ + bodyLen / 2 - 0.6), Color = accent })
	if tier >= 2 then
		part(folder, "WedgePart", {
			Size = Vector3.new(0.25, 1.4 + 0.3 * tier, 3),
			CFrame = CFrame.new(0, h / 2 + 0.7, bodyZ + bodyLen / 2 - 1.8),
			Color = accent,
		})
	end
end

local function fallbackEngine(folder: Instance, tier: number)
	for _, nozzle in ShipLayout.Nozzles[tier] do
		local len = 4 + tier * 0.6
		cylZ(folder, nozzle.pos - Vector3.new(0, 0, len / 2), len, nozzle.radius * 1.3, LIGHT)
		cylZ(folder, nozzle.pos - Vector3.new(0, 0, len * 0.55), 0.6, nozzle.radius * 1.4, TIER_ACCENT[tier])
	end
end

local function fallbackWings(folder: Instance, tier: number, info)
	local c, s = info.center, info.size
	local span = s.X / 2 - 1.4
	for _, side in { -1, 1 } do
		part(folder, "WedgePart", {
			Size = Vector3.new(0.3, span, s.Z),
			CFrame = CFrame.new(side * (1.4 + span / 2), c.Y, c.Z) * CFrame.Angles(0, 0, side * -math.pi / 2),
			Color = WHITE,
		})
		part(folder, "Part", {
			Size = Vector3.new(0.5, 0.5, s.Z * 0.5),
			CFrame = CFrame.new(side * (s.X / 2 - 0.25), c.Y, c.Z + s.Z * 0.2),
			Color = tier == 3 and GLASS or TIER_ACCENT[tier],
			Material = tier == 3 and Enum.Material.Neon or Enum.Material.SmoothPlastic,
		})
	end
end

local function fallbackAntenna(folder: Instance, tier: number, info)
	local c, s = info.center, info.size
	local baseY = c.Y - s.Y / 2
	cylY(folder, Vector3.new(0, baseY + s.Y * 0.4, c.Z), s.Y * 0.8, 0.14, LIGHT)
	if tier == 1 then
		ball(folder, Vector3.new(0, baseY + s.Y - 0.3, c.Z), 0.6, Color3.fromRGB(230, 50, 55))
	elseif tier == 2 then
		part(folder, "Part", {
			Shape = Enum.PartType.Cylinder,
			Size = Vector3.new(0.3, 1.8, 1.8),
			CFrame = CFrame.new(0, baseY + s.Y - 0.8, c.Z) * CFrame.Angles(math.rad(-30), math.pi / 2, 0),
			Color = WHITE,
		})
	else
		part(folder, "Part", {
			Shape = Enum.PartType.Cylinder,
			Size = Vector3.new(0.45, 2.6, 2.6),
			CFrame = CFrame.new(0, baseY + s.Y - 1.3, c.Z) * CFrame.Angles(0, math.pi / 2, 0),
			Color = Color3.fromRGB(230, 50, 55),
		})
		ball(folder, Vector3.new(0, baseY + s.Y - 1.3, c.Z), 0.7, GLASS, Enum.Material.Neon)
	end
end

local function fallbackBooster(folder: Instance, info)
	local c, s = info.center, info.size
	cylZ(folder, c, s.Z, s.X * 0.35, WHITE)
	cylZ(folder, c + Vector3.new(0, 0, s.Z * 0.25), 1.2, s.X * 0.36, Color3.fromRGB(230, 50, 55))
	cylZ(folder, c - Vector3.new(0, 0, s.Z * 0.2), 1.2, s.X * 0.36, Color3.fromRGB(230, 50, 55))
	for i = 0, 3 do
		local angle = math.rad(45 + 90 * i)
		local dir = Vector3.new(math.cos(angle), math.sin(angle), 0)
		part(folder, "Part", {
			Size = Vector3.new(0.3, 2.4, 4),
			CFrame = CFrame.lookAt(c + dir * (s.X * 0.45) + Vector3.new(0, 0, s.Z / 2 - 2.5), c + dir * (s.X * 0.45) + Vector3.new(0, 0, s.Z), dir),
			Color = Color3.fromRGB(230, 50, 55),
		})
	end
end

---------------------------------------------------------------- корабль
export type ShipLevels = { hull: number, engine: number, shield: number, magnet: number }

local MODULES = {
	{ key = "hull", prefix = "Hull", fallback = fallbackHull },
	{ key = "engine", prefix = "Engine", fallback = fallbackEngine },
	{ key = "shield", prefix = "Wings", fallback = fallbackWings },
	{ key = "magnet", prefix = "Antenna", fallback = fallbackAntenna },
}

-- Собирает корабль в начале координат (нос в -Z). Двигай его через model:PivotTo().
function Models.buildShip(levels: ShipLevels, opts: { booster: boolean?, name: string? }?): Model
	local model = Instance.new("Model")
	model.Name = (opts and opts.name) or "Ship"

	local root = part(model, "Part", {
		Name = "Root",
		Size = Vector3.new(1, 1, 1),
		Transparency = 1,
		CFrame = CFrame.new(),
	})
	model.PrimaryPart = root

	for _, module in MODULES do
		local tier = Formulas.tier(levels[module.key] or 1)
		local name = module.prefix .. "_" .. tier
		local info = ShipLayout.Modules[name]
		local holder = Instance.new("Model")
		holder.Name = module.prefix
		holder.Parent = model
		if not meshClone(holder, name, info.size, CFrame.new(info.center)) then
			module.fallback(holder, tier, info)
		end
	end

	-- свечение двигателей: неоновые диски + огонь (огонь включается при полёте)
	local engineTier = Formulas.tier(levels.engine or 1)
	local nozzles = Instance.new("Folder")
	nozzles.Name = "Nozzles"
	nozzles.Parent = model
	for i, nozzle in ShipLayout.Nozzles[engineTier] do
		local glow = cylZ(nozzles, nozzle.pos + Vector3.new(0, 0, 0.05), 0.12, nozzle.radius * 0.92, Color3.fromRGB(120, 230, 255), Enum.Material.Neon)
		glow.Name = "Glow" .. i
		local att = Instance.new("Attachment")
		att.Name = "Exhaust"
		att.Parent = glow
		local flame = Instance.new("ParticleEmitter")
		flame.Name = "Flame"
		flame.Enabled = false
		flame.Rate = 60
		flame.Lifetime = NumberRange.new(0.15, 0.35)
		flame.Speed = NumberRange.new(14, 22)
		flame.EmissionDirection = Enum.NormalId.Left -- -X цилиндра после поворота смотрит назад (+Z корабля)
		flame.SpreadAngle = Vector2.new(6, 6)
		flame.LightEmission = 1
		flame.Size = NumberSequence.new({
			NumberSequenceKeypoint.new(0, nozzle.radius * 1.6),
			NumberSequenceKeypoint.new(1, 0),
		})
		flame.Color = ColorSequence.new(Color3.fromRGB(140, 240, 255), Color3.fromRGB(255, 120, 40))
		flame.Parent = att
		local light = Instance.new("PointLight")
		light.Color = Color3.fromRGB(120, 220, 255)
		light.Range = 8
		light.Brightness = 1.5
		light.Parent = glow
	end

	if opts and opts.booster then
		local info = ShipLayout.Modules.Booster
		local holder = Instance.new("Model")
		holder.Name = "Booster"
		holder.Parent = model
		if not meshClone(holder, "Booster", info.size, CFrame.new(info.center)) then
			fallbackBooster(holder, info)
		end
		local back = part(holder, "Part", {
			Name = "BoosterExhaust",
			Size = Vector3.new(1, 1, 1),
			Transparency = 1,
			CFrame = CFrame.new(info.center + Vector3.new(0, 0, info.size.Z / 2)),
		})
		local att = Instance.new("Attachment")
		att.Parent = back
		local fire = Instance.new("ParticleEmitter")
		fire.Name = "Flame"
		fire.Enabled = false
		fire.Rate = 120
		fire.Lifetime = NumberRange.new(0.3, 0.6)
		fire.Speed = NumberRange.new(30, 45)
		fire.EmissionDirection = Enum.NormalId.Back
		fire.SpreadAngle = Vector2.new(12, 12)
		fire.LightEmission = 1
		fire.Size = NumberSequence.new({ NumberSequenceKeypoint.new(0, 3), NumberSequenceKeypoint.new(1, 0.5) })
		fire.Color = ColorSequence.new(Color3.fromRGB(255, 230, 120), Color3.fromRGB(255, 80, 20))
		fire.Parent = att
		local smoke = Instance.new("ParticleEmitter")
		smoke.Name = "Smoke"
		smoke.Enabled = false
		smoke.Rate = 50
		smoke.Lifetime = NumberRange.new(2, 4)
		smoke.Speed = NumberRange.new(10, 20)
		smoke.EmissionDirection = Enum.NormalId.Back
		smoke.SpreadAngle = Vector2.new(40, 40)
		smoke.Size = NumberSequence.new({ NumberSequenceKeypoint.new(0, 4), NumberSequenceKeypoint.new(1, 14) })
		smoke.Transparency = NumberSequence.new({ NumberSequenceKeypoint.new(0, 0.3), NumberSequenceKeypoint.new(1, 1) })
		smoke.Color = ColorSequence.new(Color3.fromRGB(230, 230, 230))
		smoke.Parent = att
	end

	return model
end

-- Включить/выключить огонь двигателей
function Models.setThrust(ship: Model, on: boolean, rate: number?)
	for _, emitter in ship:GetDescendants() do
		if emitter:IsA("ParticleEmitter") and (emitter.Name == "Flame" or emitter.Name == "Smoke") then
			emitter.Enabled = on
			if rate and emitter.Name == "Flame" then
				emitter.Rate = rate
			end
		end
	end
end

-- Длина корабля от центра до самого низа ускорителя (чтобы поставить его вертикально на землю)
function Models.boosterBottom(): number
	local info = ShipLayout.Modules.Booster
	return info.center.Z + info.size.Z / 2
end

---------------------------------------------------------------- пришельцы
local function fallbackAlien(model: Model, alien)
	local body = ball(model, Vector3.zero, 3, alien.color)
	body.Name = "Body"
	for _, side in { -1, 1 } do
		ball(model, Vector3.new(side * 0.6, 0.4, -1.2), 0.9, WHITE)
		ball(model, Vector3.new(side * 0.6, 0.4, -1.6), 0.45, Color3.fromRGB(15, 15, 20))
	end
	return body
end

function Models.buildAlien(typeKey: string, leader: boolean?): Model
	local alien = Config.Aliens[typeKey]
	local model = Instance.new("Model")
	model.Name = alien.name
	local size = ShipLayout.Props[alien.mesh]
	local body: BasePart? = size and meshClone(model, alien.mesh, size, CFrame.new()) or nil
	if body then
		body.Name = "Body"
	else
		body = fallbackAlien(model, alien)
	end
	for _, p in model:GetDescendants() do
		if p:IsA("BasePart") then
			p.CanQuery = true -- чтобы по пришельцу можно было кликнуть
		end
	end
	model.PrimaryPart = body
	if leader then
		model:ScaleTo(Config.Waves.leaderScale)
		local light = Instance.new("PointLight")
		light.Color = Config.Planets[1].accent
		light.Range = 10
		light.Parent = body
	end
	return model
end

---------------------------------------------------------------- предметы
local FALLBACK_PROPS: { [string]: (Model) -> () } = {
	Crystal = function(m)
		part(m, "Part", {
			Size = Vector3.new(1.2, 1.2, 1.2),
			CFrame = CFrame.Angles(math.rad(45), 0, math.rad(45)),
			Color = GLASS,
			Material = Enum.Material.Neon,
		})
	end,
	RepairKit = function(m)
		part(m, "Part", { Size = Vector3.new(2.2, 1.6, 1.4), Color = WHITE })
		part(m, "Part", { Size = Vector3.new(1.4, 0.4, 1.5), Color = Color3.fromRGB(90, 230, 90), Material = Enum.Material.Neon })
		part(m, "Part", { Size = Vector3.new(0.4, 1.2, 1.5), Color = Color3.fromRGB(90, 230, 90), Material = Enum.Material.Neon })
	end,
	Blaster = function(m)
		part(m, "Part", { Size = Vector3.new(0.4, 0.5, 1.8), CFrame = CFrame.new(0, 0, -0.2), Color = WHITE })
		cylZ(m, Vector3.new(0, 0, -1.3), 0.6, 0.12, DARK)
		part(m, "Part", { Size = Vector3.new(0.3, 0.7, 0.35), CFrame = CFrame.new(0, -0.5, 0.3), Color = DARK })
	end,
	Turret_Base = function(m)
		cylY(m, Vector3.new(0, 0, 0), 2.6, 1.5, DARK)
		cylY(m, Vector3.new(0, -0.6, 0), 0.2, 1.55, Color3.fromRGB(255, 215, 50), Enum.Material.Neon)
	end,
	Turret_Head = function(m)
		ball(m, Vector3.zero, 1.8, LIGHT)
		cylZ(m, Vector3.new(-0.4, 0, -1.4), 2, 0.16, DARK)
		cylZ(m, Vector3.new(0.4, 0, -1.4), 2, 0.16, DARK)
	end,
	Asteroid_1 = function(m)
		ball(m, Vector3.zero, 5.5, Color3.fromRGB(115, 80, 55), Enum.Material.Rock)
	end,
	Rock_1 = function(m)
		ball(m, Vector3.zero, 7, LIGHT, Enum.Material.Rock)
	end,
	Spike = function(m)
		part(m, "WedgePart", { Size = Vector3.new(2, 8, 1.2), CFrame = CFrame.new(0, 0, -0.6), Color = LIGHT })
		part(m, "WedgePart", { Size = Vector3.new(2, 8, 1.2), CFrame = CFrame.new(0, 0, 0.6) * CFrame.Angles(0, math.pi, 0), Color = LIGHT })
	end,
	ShroomTree = function(m)
		cylY(m, Vector3.new(0, -1, 0), 7, 0.8, WHITE)
		part(m, "Part", {
			Shape = Enum.PartType.Cylinder,
			Size = Vector3.new(2.5, 9, 9),
			CFrame = CFrame.new(0, 3.5, 0) * CFrame.Angles(0, 0, math.pi / 2),
			Color = Color3.fromRGB(255, 115, 190),
		})
	end,
	LaunchTower = function(m)
		for _, x in { -1, 1 } do
			for _, z in { -1, 1 } do
				part(m, "Part", { Size = Vector3.new(0.5, 30, 0.5), CFrame = CFrame.new(x * 2, 0, z * 2), Color = Color3.fromRGB(220, 50, 50) })
			end
		end
		for y = -13, 13, 4 do
			part(m, "Part", { Size = Vector3.new(4.5, 0.35, 4.5), CFrame = CFrame.new(0, y, 0), Color = DARK })
		end
	end,
}
FALLBACK_PROPS.Asteroid_2 = FALLBACK_PROPS.Asteroid_1
FALLBACK_PROPS.Asteroid_3 = FALLBACK_PROPS.Asteroid_1
FALLBACK_PROPS.Rock_2 = FALLBACK_PROPS.Rock_1

-- Предмет по имени из Blender. opts.color перекрашивает его в один цвет (для камней и астероидов).
function Models.prop(name: string, opts: { color: Color3?, material: Enum.Material?, scale: number? }?): Model
	local model = Instance.new("Model")
	model.Name = name
	local size = ShipLayout.Props[name]
	local mesh = size and meshClone(model, name, size, CFrame.new()) or nil
	if mesh then
		if opts and opts.color then
			mesh.TextureID = ""
			mesh.Color = opts.color
			mesh.Material = opts.material or Enum.Material.SmoothPlastic
		end
		model.PrimaryPart = mesh
	else
		local build = FALLBACK_PROPS[name]
		if build then
			build(model)
		else
			ball(model, Vector3.zero, 2, LIGHT)
		end
		if opts and opts.color then
			for _, p in model:GetDescendants() do
				if p:IsA("BasePart") and p.Material ~= Enum.Material.Neon then
					p.Color = opts.color
					if opts.material then
						p.Material = opts.material
					end
				end
			end
		end
		model.PrimaryPart = model:FindFirstChildWhichIsA("BasePart")
	end
	if opts and opts.scale and opts.scale ~= 1 then
		model:ScaleTo(opts.scale)
	end
	return model
end

---------------------------------------------------------------- чёрная дыра и метеориты
-- Чёрная дыра: горизонт событий, светящееся фотонное кольцо и аккреционный диск.
-- Диски лежат в отдельной модели "Disk", клиент её вращает.
function Models.blackHole(horizon: number): Model
	local model = Instance.new("Model")
	model.Name = "BlackHole"
	local core = ball(model, Vector3.zero, horizon * 2, Color3.new(0, 0, 0))
	core.Name = "Horizon"
	core.Reflectance = 0
	core.CastShadow = false
	local ring = ball(model, Vector3.zero, horizon * 2.25, Color3.fromRGB(255, 225, 170), Enum.Material.Neon)
	ring.Transparency = 0.72
	ring.CastShadow = false
	local disk = Instance.new("Model")
	disk.Name = "Disk"
	disk.Parent = model
	local tilt = CFrame.Angles(math.rad(70), 0, math.rad(12))
	local layers = {
		{ 4.6, Color3.fromRGB(255, 200, 120), 0.25 },
		{ 6.4, Color3.fromRGB(255, 110, 40), 0.45 },
		{ 8.6, Color3.fromRGB(150, 70, 255), 0.7 },
	}
	for i, layer in layers do
		local d = part(disk, "Part", {
			Shape = Enum.PartType.Cylinder,
			Size = Vector3.new(0.25 + i * 0.05, horizon * layer[1], horizon * layer[1]),
			CFrame = tilt * CFrame.Angles(0, 0, math.pi / 2),
			Color = layer[2],
			Material = Enum.Material.Neon,
			Transparency = layer[3],
			CastShadow = false,
		})
		d.Name = "Layer" .. i
	end
	-- горизонт перекрывает середину диска
	local shadow = ball(model, Vector3.zero, horizon * 2.02, Color3.new(0, 0, 0))
	shadow.CastShadow = false
	local light = Instance.new("PointLight")
	light.Color = Color3.fromRGB(255, 150, 70)
	light.Range = horizon * 10
	light.Brightness = 2
	light.Parent = ring
	model.PrimaryPart = core
	for _, p in model:GetDescendants() do
		if p:IsA("BasePart") then
			p.CanQuery = false
		end
	end
	return model
end

-- Горящий метеорит. Летит "носом" (-Z) по ходу движения, хвост огня тянется назад.
function Models.meteor(scale: number?): Model
	local model = Models.prop("Asteroid_" .. math.random(1, 3), {
		color = Color3.fromRGB(70, 45, 35),
		material = Enum.Material.Basalt,
		scale = (scale or 1) * 0.6,
	})
	model.Name = "Meteor"
	local root = model.PrimaryPart :: BasePart
	local _, size = model:GetBoundingBox()
	local glow = ball(model, root.CFrame.Position, size.X * 0.8, Color3.fromRGB(255, 120, 30), Enum.Material.Neon)
	glow.Transparency = 0.45
	glow.CastShadow = false
	local att = Instance.new("Attachment")
	att.Parent = root
	local fire = Instance.new("ParticleEmitter")
	fire.Name = "Trail"
	fire.EmissionDirection = Enum.NormalId.Back
	fire.Rate = 70
	fire.Lifetime = NumberRange.new(0.3, 0.6)
	fire.Speed = NumberRange.new(10, 18)
	fire.SpreadAngle = Vector2.new(10, 10)
	fire.LightEmission = 1
	fire.Size = NumberSequence.new({ NumberSequenceKeypoint.new(0, size.X * 0.9), NumberSequenceKeypoint.new(1, 0) })
	fire.Color = ColorSequence.new(Color3.fromRGB(255, 230, 140), Color3.fromRGB(255, 70, 20))
	fire.Parent = att
	local light = Instance.new("PointLight")
	light.Color = Color3.fromRGB(255, 140, 50)
	light.Range = 14
	light.Brightness = 2
	light.Parent = root
	return model
end

-- Остывающий осколок метеорита на земле
function Models.meteorChunk(): Model
	local model = Models.prop("Rock_1", { color = Color3.fromRGB(55, 40, 35), material = Enum.Material.Basalt, scale = 0.3 })
	model.Name = "MeteorChunk"
	local root = model.PrimaryPart :: BasePart
	local core = ball(model, root.CFrame.Position, 1.6, Color3.fromRGB(255, 110, 30), Enum.Material.Neon)
	core.CastShadow = false
	local light = Instance.new("PointLight")
	light.Color = Color3.fromRGB(255, 120, 40)
	light.Range = 10
	light.Parent = core
	return model
end

-- Высота модели (чтобы ставить предметы на землю)
function Models.height(model: Model): number
	local _, size = model:GetBoundingBox()
	return size.Y
end

return Models
