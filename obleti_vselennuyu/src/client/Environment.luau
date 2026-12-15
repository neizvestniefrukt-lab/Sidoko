-- Освещение и небо: у каждой планеты своё время суток, цвет атмосферы и соседняя планета на небе.

local Lighting = game:GetService("Lighting")
local TweenService = game:GetService("TweenService")
local Workspace = game:GetService("Workspace")

local Shared = game:GetService("ReplicatedStorage"):WaitForChild("Shared")
local Config = require(Shared.Config)
local Models = require(Shared.Models)
local SpaceFX = require(script.Parent.SpaceFX)

local Environment = {}

local skyFolder: Folder?

local function ensure(className: string, name: string): Instance
	local inst = Lighting:FindFirstChild(name)
	if not inst then
		inst = Instance.new(className)
		inst.Name = name
		inst.Parent = Lighting
	end
	return inst
end

local function setup()
	Lighting.Brightness = 2.2
	Lighting.EnvironmentDiffuseScale = 0.6
	Lighting.EnvironmentSpecularScale = 0.4
	Lighting.GlobalShadows = true
	local bloom = ensure("BloomEffect", "Bloom") :: BloomEffect
	bloom.Intensity = 0.7
	bloom.Size = 28
	bloom.Threshold = 1.1
	local cc = ensure("ColorCorrectionEffect", "Grade") :: ColorCorrectionEffect
	cc.Saturation = 0.15
	cc.Contrast = 0.05
	ensure("Atmosphere", "Atmosphere")
	local sky = ensure("Sky", "Sky") :: Sky
	sky.CelestialBodiesShown = true
	sky.StarCount = 3000
end

local function setStars(count: number)
	local sky = Lighting:FindFirstChild("Sky") :: Sky?
	if sky then
		sky.StarCount = math.clamp(count, 0, 5000)
	end
end

local function tween(inst: Instance, props, time: number)
	TweenService:Create(inst, TweenInfo.new(time, Enum.EasingStyle.Sine), props):Play()
end

local function planetCenter(index: number): Vector3
	return Vector3.new((index - 1) * Config.PlanetSpacing, 0, 0)
end

-- Декоративные планеты на небе: следующая по маршруту большая, предыдущая маленькая
local function buildSky(index: number)
	if skyFolder then
		skyFolder:Destroy()
	end
	local folder = Instance.new("Folder")
	folder.Name = "SkyPlanets"
	skyFolder = folder
	local center = planetCenter(index)
	local function body(planet, offset: Vector3, size: number, ring: boolean)
		local ball = Instance.new("Part")
		ball.Shape = Enum.PartType.Ball
		ball.Anchored = true
		ball.CanCollide = false
		ball.CanQuery = false
		ball.CastShadow = false
		ball.Size = Vector3.one * size
		ball.Position = center + offset
		ball.Color = planet.ground
		ball.Material = Enum.Material.SmoothPlastic
		ball.Parent = folder
		if ring then
			local r = Instance.new("Part")
			r.Shape = Enum.PartType.Cylinder
			r.Anchored = true
			r.CanCollide = false
			r.CanQuery = false
			r.CastShadow = false
			r.Size = Vector3.new(2, size * 1.9, size * 1.9)
			r.CFrame = CFrame.new(center + offset) * CFrame.Angles(0.35, 0, math.pi / 2 + 0.25)
			r.Color = planet.accent
			r.Material = Enum.Material.Neon
			r.Transparency = 0.35
			r.Parent = folder
		end
	end
	-- сверхмассивная чёрная дыра TON 618: видна с предпоследней планеты и висит над головой на последней
	local function blackHole(offset: Vector3, horizon: number)
		local hole = Models.blackHole(horizon)
		hole:PivotTo(CFrame.new(center + offset) * CFrame.Angles(0.45, 0.3, 0.2))
		for _, p in hole:GetDescendants() do
			if p:IsA("BasePart") then
				p.CastShadow = false
				p.CanQuery = false
			end
		end
		hole.Parent = folder
	end
	local nextPlanet = Config.Planets[index + 1]
	if nextPlanet and nextPlanet.id == "ton618" then
		blackHole(Vector3.new(700, 420, -1100), 160)
	elseif nextPlanet then
		body(nextPlanet, Vector3.new(700, 420, -1100), 420, index % 2 == 0)
	end
	-- туманности, сияние, галактика и падающие звёзды
	SpaceFX.planetSky(folder, center, Config.Planets[index].sky)
	if Config.Planets[index].id == "ton618" then
		blackHole(Vector3.new(200, 650, -900), 220)
	end
	local prevPlanet = Config.Planets[index - 1]
	if prevPlanet then
		body(prevPlanet, Vector3.new(-900, 300, 900), 160, false)
	end
	folder.Parent = Workspace
end

function Environment.applyPlanet(index: number, instant: boolean?)
	local planet = Config.Planets[index]
	if not planet then
		return
	end
	local time = instant and 0.01 or 1.5
	local atmosphere = Lighting:FindFirstChild("Atmosphere") :: Atmosphere
	tween(Lighting, {
		ClockTime = planet.clockTime,
		Ambient = planet.ambient,
		OutdoorAmbient = planet.ambient,
		FogEnd = 100000,
	}, time)
	tween(atmosphere, {
		Color = planet.atmosphere,
		Decay = planet.atmosphere:Lerp(Color3.new(0, 0, 0), 0.4),
		Density = 0.32,
		Haze = planet.haze,
		Glare = 0.4,
		Offset = 0.1,
	}, time)
	setStars(planet.sky.stars)
	buildSky(index)
end

-- Космос во время полёта: ночь, звёзды, без дымки
function Environment.space()
	local atmosphere = Lighting:FindFirstChild("Atmosphere") :: Atmosphere
	tween(Lighting, { ClockTime = 0, Ambient = Color3.fromRGB(70, 80, 120), OutdoorAmbient = Color3.fromRGB(70, 80, 120) }, 0.01)
	tween(atmosphere, { Density = 0, Haze = 0, Glare = 0 }, 0.01)
	setStars(5000)
	if skyFolder then
		skyFolder:Destroy()
		skyFolder = nil
	end
end

function Environment.init()
	setup()
end

return Environment
