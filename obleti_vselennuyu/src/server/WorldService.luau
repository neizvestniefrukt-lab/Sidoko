-- Строит планеты прямо из кода: поверхность, центральная площадь, посадочные площадки и декор.
-- Хочешь свою карту руками? Сделай модель "Planet_<номер>" в Workspace с частями "Pad1".."Pad8",
-- и код возьмёт площадки оттуда, а свою поверхность строить не будет.

local Workspace = game:GetService("Workspace")

local Shared = game:GetService("ReplicatedStorage"):WaitForChild("Shared")
local Config = require(Shared.Config)
local Models = require(Shared.Models)

local WorldService = {}

local planetsFolder: Folder
local padCache: { [number]: { [number]: CFrame } } = {}

local function folder(name: string, parent: Instance): Folder
	local f = parent:FindFirstChild(name)
	if not f then
		f = Instance.new("Folder")
		f.Name = name
		f.Parent = parent
	end
	return f :: Folder
end

function WorldService.planetCenter(index: number): Vector3
	return Vector3.new((index - 1) * Config.PlanetSpacing, 0, 0)
end

-- Верх площадки, LookVector смотрит от центра планеты наружу
function WorldService.padCFrame(planet: number, slot: number): CFrame
	local cached = padCache[planet] and padCache[planet][slot]
	if cached then
		return cached
	end
	local center = WorldService.planetCenter(planet)
	local angle = (slot - 1) / Config.MaxPlayers * math.pi * 2
	local outward = Vector3.new(math.cos(angle), 0, math.sin(angle))
	local pos = center + outward * Config.PadRadius + Vector3.new(0, 1, 0)
	return CFrame.lookAt(pos, pos + outward)
end

-- Где стоит корабль игрока в ангаре
function WorldService.shipCFrame(planet: number, slot: number): CFrame
	local pad = WorldService.padCFrame(planet, slot)
	if planet == 1 then
		-- на Земле корабль стоит вертикально на ускорителе, кабиной к центру
		local base = pad.Position + Vector3.new(0, Models.boosterBottom() + 0.5, 0)
		return CFrame.lookAt(base, base + Vector3.new(0, 100, 0), -pad.LookVector)
	end
	return pad * CFrame.new(0, 3.2, 0)
end

-- Где появляется персонаж: перед кораблём, лицом к нему
function WorldService.spawnCFrame(planet: number, slot: number): CFrame
	local pad = WorldService.padCFrame(planet, slot)
	local pos = pad.Position - pad.LookVector * 18 + Vector3.new(0, 4, 0)
	return CFrame.lookAt(pos, Vector3.new(pad.Position.X, pos.Y, pad.Position.Z))
end

---------------------------------------------------------------- постройка
local function make(parent: Instance, props: { [string]: any }, className: string?): BasePart
	local p = Instance.new(className or "Part") :: BasePart
	p.Anchored = true
	p.TopSurface = Enum.SurfaceType.Smooth
	p.BottomSurface = Enum.SurfaceType.Smooth
	for k, v in props do
		(p :: any)[k] = v
	end
	p.Parent = parent
	return p
end

local function sign(parent: Instance, cf: CFrame, size: Vector2, text: string, color: Color3)
	local board = make(parent, {
		Name = "Sign",
		Size = Vector3.new(size.X, size.Y, 0.6),
		CFrame = cf,
		Color = Color3.fromRGB(25, 28, 40),
		CanCollide = false,
	})
	for _, face in { Enum.NormalId.Front, Enum.NormalId.Back } do
		local gui = Instance.new("SurfaceGui")
		gui.Face = face
		gui.LightInfluence = 0
		gui.PixelsPerStud = 40
		gui.Parent = board
		local label = Instance.new("TextLabel")
		label.Size = UDim2.fromScale(1, 1)
		label.BackgroundTransparency = 1
		label.Text = text
		label.TextScaled = true
		label.Font = Enum.Font.FredokaOne
		label.TextColor3 = color
		label.Parent = gui
	end
	return board
end

local function placeProp(parent: Instance, name: string, cf: CFrame, opts)
	local model = Models.prop(name, opts)
	local h = Models.height(model)
	model:PivotTo(cf * CFrame.new(0, h / 2 - 0.4, 0))
	for _, p in model:GetDescendants() do
		if p:IsA("BasePart") then
			p.CanCollide = true
		end
	end
	model.Parent = parent
	return model
end

local DECOR = {}

DECOR.earth = function(parent, rnd, cf)
	if rnd:NextNumber() < 0.6 then
		placeProp(parent, "Rock_" .. rnd:NextInteger(1, 2), cf, { color = Color3.fromRGB(120, 125, 130), material = Enum.Material.Slate, scale = rnd:NextNumber(0.6, 1.4) })
	else
		-- простое лоупольное дерево из деталей
		local trunkH = rnd:NextNumber(6, 10)
		make(parent, { Size = Vector3.new(1.4, trunkH, 1.4), CFrame = cf * CFrame.new(0, trunkH / 2, 0), Color = Color3.fromRGB(110, 75, 50) })
		make(parent, {
			Shape = Enum.PartType.Ball,
			Size = Vector3.one * rnd:NextNumber(7, 11),
			CFrame = cf * CFrame.new(0, trunkH + 2, 0),
			Color = Color3.fromRGB(70, 150, 70),
			Material = Enum.Material.Grass,
		})
	end
end

DECOR.ice = function(parent, rnd, cf)
	if rnd:NextNumber() < 0.55 then
		placeProp(parent, "Spike", cf * CFrame.Angles(rnd:NextNumber(-0.25, 0.25), 0, rnd:NextNumber(-0.25, 0.25)),
			{ color = Color3.fromRGB(170, 225, 255), material = Enum.Material.Ice, scale = rnd:NextNumber(0.8, 2.2) })
	else
		placeProp(parent, "Rock_" .. rnd:NextInteger(1, 2), cf, { color = Color3.fromRGB(225, 240, 255), material = Enum.Material.Glacier, scale = rnd:NextNumber(0.7, 1.5) })
	end
end

DECOR.lava = function(parent, rnd, cf)
	if rnd:NextNumber() < 0.35 then
		local r = rnd:NextNumber(10, 22)
		make(parent, {
			Shape = Enum.PartType.Cylinder,
			Size = Vector3.new(0.4, r, r),
			CFrame = cf * CFrame.new(0, 0.1, 0) * CFrame.Angles(0, 0, math.pi / 2),
			Color = Color3.fromRGB(255, 100, 20),
			Material = Enum.Material.Neon,
			CanCollide = false,
		})
	else
		placeProp(parent, "Rock_" .. rnd:NextInteger(1, 2), cf, { color = Color3.fromRGB(45, 35, 35), material = Enum.Material.Basalt, scale = rnd:NextNumber(0.8, 1.8) })
	end
end

DECOR.shrooms = function(parent, rnd, cf)
	if rnd:NextNumber() < 0.65 then
		placeProp(parent, "ShroomTree", cf, { scale = rnd:NextNumber(0.8, 2.0) })
	else
		placeProp(parent, "Rock_1", cf, { color = Color3.fromRGB(150, 110, 180), scale = rnd:NextNumber(0.6, 1.2) })
	end
end

DECOR.tech = function(parent, rnd, cf)
	local h = rnd:NextNumber(10, 30)
	local w = rnd:NextNumber(4, 8)
	make(parent, { Size = Vector3.new(w, h, w), CFrame = cf * CFrame.new(0, h / 2, 0), Color = Color3.fromRGB(55, 60, 75), Material = Enum.Material.Metal })
	make(parent, {
		Size = Vector3.new(w + 0.2, 0.5, w + 0.2),
		CFrame = cf * CFrame.new(0, h * rnd:NextNumber(0.4, 0.9), 0),
		Color = Color3.fromRGB(80, 255, 160),
		Material = Enum.Material.Neon,
		CanCollide = false,
	})
end

DECOR.clouds = function(parent, rnd, cf)
	for _ = 1, rnd:NextInteger(2, 4) do
		local d = rnd:NextNumber(6, 14)
		make(parent, {
			Shape = Enum.PartType.Ball,
			Size = Vector3.one * d,
			CFrame = cf * CFrame.new(rnd:NextNumber(-6, 6), d * 0.3, rnd:NextNumber(-6, 6)),
			Color = Color3.fromRGB(250, 245, 255),
			Material = Enum.Material.SmoothPlastic,
		})
	end
end

DECOR.core = function(parent, rnd, cf)
	local h = rnd:NextNumber(6, 18)
	local crystal = make(parent, {
		Size = Vector3.new(2.5, h, 2.5),
		CFrame = cf * CFrame.new(0, h / 2 - 1, 0) * CFrame.Angles(rnd:NextNumber(-0.3, 0.3), rnd:NextNumber(0, 3), rnd:NextNumber(-0.3, 0.3)),
		Color = rnd:NextNumber() < 0.5 and Color3.fromRGB(255, 215, 70) or Color3.fromRGB(170, 110, 255),
		Material = Enum.Material.Neon,
	})
	crystal.Name = "CoreCrystal"
end

local function buildPlanet(index: number, planet)
	local model = Instance.new("Model")
	model.Name = "Planet_" .. index
	local center = WorldService.planetCenter(index)
	local R = Config.PlanetRadius

	local ground = make(model, {
		Name = "Ground",
		Shape = Enum.PartType.Cylinder,
		Size = Vector3.new(16, R * 2, R * 2),
		CFrame = CFrame.new(center - Vector3.new(0, 8, 0)) * CFrame.Angles(0, 0, math.pi / 2),
		Color = planet.ground,
		Material = planet.material,
	})
	model.PrimaryPart = ground
	-- край планеты
	make(model, {
		Name = "Rim",
		Shape = Enum.PartType.Cylinder,
		Size = Vector3.new(3, R * 2 + 6, R * 2 + 6),
		CFrame = CFrame.new(center - Vector3.new(0, 1.6, 0)) * CFrame.Angles(0, 0, math.pi / 2),
		Color = planet.accent,
		Material = Enum.Material.Neon,
		CanCollide = false,
	})

	-- центральная площадь с вывеской
	make(model, {
		Name = "Hub",
		Shape = Enum.PartType.Cylinder,
		Size = Vector3.new(1.2, 46, 46),
		CFrame = CFrame.new(center + Vector3.new(0, 0.6, 0)) * CFrame.Angles(0, 0, math.pi / 2),
		Color = Color3.fromRGB(45, 48, 62),
		Material = Enum.Material.Metal,
	})
	make(model, {
		Shape = Enum.PartType.Cylinder,
		Size = Vector3.new(1.3, 47.5, 47.5),
		CFrame = CFrame.new(center + Vector3.new(0, 0.55, 0)) * CFrame.Angles(0, 0, math.pi / 2),
		Color = planet.accent,
		Material = Enum.Material.Neon,
		CanCollide = false,
	})
	local title = ("%s\n%s · %d из %d"):format(planet.name, planet.kind or "", index, #Config.Planets)
	for k = 0, 3 do
		local dir = CFrame.Angles(0, k * math.pi / 2, 0)
		sign(model, CFrame.new(center) * dir * CFrame.new(0, 14, -8), Vector2.new(18, 7), title, planet.accent)
	end
	make(model, { Size = Vector3.new(2, 10, 2), CFrame = CFrame.new(center + Vector3.new(0, 6, 0)), Color = Color3.fromRGB(45, 48, 62), Material = Enum.Material.Metal })

	-- посадочные площадки
	for slot = 1, Config.MaxPlayers do
		local pad = WorldService.padCFrame(index, slot)
		local base = pad.Position - Vector3.new(0, 1, 0)
		make(model, {
			Name = "Pad" .. slot,
			Shape = Enum.PartType.Cylinder,
			Size = Vector3.new(1, 30, 30),
			CFrame = CFrame.new(base + Vector3.new(0, 0.5, 0)) * CFrame.Angles(0, 0, math.pi / 2),
			Color = Color3.fromRGB(60, 64, 80),
			Material = Enum.Material.DiamondPlate,
		})
		make(model, {
			Shape = Enum.PartType.Cylinder,
			Size = Vector3.new(1.05, 31.5, 31.5),
			CFrame = CFrame.new(base + Vector3.new(0, 0.48, 0)) * CFrame.Angles(0, 0, math.pi / 2),
			Color = planet.accent,
			Material = Enum.Material.Neon,
			CanCollide = false,
		})
		-- дорожка к центру
		local toCenter = (center - base) * Vector3.new(1, 0, 1)
		local len = toCenter.Magnitude - 23 - 15
		make(model, {
			Size = Vector3.new(6, 0.4, len),
			CFrame = CFrame.lookAt(base + toCenter.Unit * (15 + len / 2) + Vector3.new(0, 0.2, 0), center + Vector3.new(0, 0.2, 0)),
			Color = Color3.fromRGB(60, 64, 80),
			Material = Enum.Material.Metal,
		})
		if index == 1 then
			local right = pad.RightVector
			local tower = Models.prop("LaunchTower")
			tower:PivotTo(CFrame.lookAt(base + right * 9 + Vector3.new(0, Models.height(tower) / 2, 0), base + Vector3.new(0, Models.height(tower) / 2, 0)))
			for _, p in tower:GetDescendants() do
				if p:IsA("BasePart") then
					p.CanCollide = true
				end
			end
			tower.Parent = model
		end
	end

	-- декор вокруг (одинаковый на всех серверах благодаря seed)
	local decorFolder = folder("Decor", model)
	local build = DECOR[planet.decor]
	if build then
		local rnd = Random.new(1000 + index)
		local placed = 0
		local attempts = 0
		while placed < 70 and attempts < 400 do
			attempts += 1
			local angle = rnd:NextNumber(0, math.pi * 2)
			local dist = rnd:NextNumber(30, R - 12)
			local pos = center + Vector3.new(math.cos(angle) * dist, 0, math.sin(angle) * dist)
			-- не ставим декор на площадки, дорожки и площадь
			local blocked = dist < 34
			for slot = 1, Config.MaxPlayers do
				local padPos = WorldService.padCFrame(index, slot).Position
				local flat = (padPos - pos) * Vector3.new(1, 0, 1)
				if flat.Magnitude < 26 then
					blocked = true
				end
				local dirPad = ((padPos - center) * Vector3.new(1, 0, 1)).Unit
				local along = (pos - center):Dot(dirPad)
				local side = ((pos - center) - dirPad * along).Magnitude
				if along > 0 and along < Config.PadRadius and side < 8 then
					blocked = true
				end
			end
			if not blocked then
				build(decorFolder, rnd, CFrame.new(pos) * CFrame.Angles(0, rnd:NextNumber(0, math.pi * 2), 0))
				placed += 1
			end
		end
	end

	model.Parent = planetsFolder
	return model
end

-- Площадки из готовой карты (если игрок сделал планету руками)
local function readCustomPads(index: number, model: Model)
	padCache[index] = {}
	for slot = 1, Config.MaxPlayers do
		local pad = model:FindFirstChild("Pad" .. slot, true)
		if pad and pad:IsA("BasePart") then
			local top = pad.Position + Vector3.new(0, pad.Size.Y / 2, 0)
			local outward = ((pad.Position - model:GetPivot().Position) * Vector3.new(1, 0, 1))
			if outward.Magnitude < 0.1 then
				outward = Vector3.new(0, 0, -1)
			end
			padCache[index][slot] = CFrame.lookAt(top, top + outward.Unit)
		end
	end
end

function WorldService.start()
	planetsFolder = folder("Planets", Workspace)
	folder("Ships", Workspace)
	folder("Aliens", Workspace)
	folder("Turrets", Workspace)

	for index, planet in Config.Planets do
		local custom = planetsFolder:FindFirstChild("Planet_" .. index) or Workspace:FindFirstChild("Planet_" .. index)
		if custom and custom:IsA("Model") then
			readCustomPads(index, custom)
		else
			buildPlanet(index, planet)
		end
	end

	-- точка появления по умолчанию (дальше персонажа переносит ShipService)
	if not Workspace:FindFirstChildWhichIsA("SpawnLocation", true) then
		local spawn = Instance.new("SpawnLocation")
		spawn.Anchored = true
		spawn.Size = Vector3.new(8, 1, 8)
		spawn.Position = WorldService.planetCenter(1) + Vector3.new(0, 1.6, 0)
		spawn.Transparency = 1
		spawn.CanCollide = false
		spawn.Neutral = true
		spawn.Duration = 0
		spawn.Parent = Workspace
	end
	Workspace.FallenPartsDestroyHeight = -300
end

return WorldService
