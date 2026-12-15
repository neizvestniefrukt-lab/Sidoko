-- Атмосфера космоса: туманности, полярные сияния, спиральные галактики, падающие звёзды.
-- Всё собрано из частиц и лучей со встроенными текстурами Roblox, без загрузки картинок.

local RunService = game:GetService("RunService")

local SpaceFX = {}

local SMOKE = "rbxasset://textures/particles/smoke_main.dds"
local SPARK = "rbxasset://textures/particles/sparkles_main.dds"

local function kp(t: number, v: number)
	return NumberSequenceKeypoint.new(t, v)
end

local function anchor(parent: Instance, cf: CFrame, size: Vector3?): Part
	local p = Instance.new("Part")
	p.Anchored = true
	p.CanCollide = false
	p.CanQuery = false
	p.CanTouch = false
	p.CastShadow = false
	p.Transparency = 1
	p.Size = size or Vector3.one
	p.CFrame = cf
	p.Parent = parent
	return p
end

-- Каждый кадр вызывает fn(dt, t), пока folder в игре. fn возвращает false, чтобы остановиться.
local function animate(folder: Instance, fn: (number, number) -> boolean?)
	local t = 0
	local conn
	conn = RunService.Heartbeat:Connect(function(dt)
		if not folder.Parent then
			conn:Disconnect()
			return
		end
		t += dt
		if fn(dt, t) == false then
			conn:Disconnect()
		end
	end)
end

-- Туманность: облако из мягких светящихся клубов внутри коробки size.
-- Частицы привязаны к детали, так что облако можно двигать целиком.
function SpaceFX.nebula(parent: Instance, cf: CFrame, size: Vector3, colors: { Color3 }, puff: number?): Part
	local box = anchor(parent, cf, size)
	box.Name = "Nebula"
	local puffSize = puff or math.clamp(size.X / 6, 20, 100)
	for i, color in colors do
		local e = Instance.new("ParticleEmitter")
		e.Name = "Cloud" .. i
		e.Texture = SMOKE
		e.Shape = Enum.ParticleEmitterShape.Box
		e.ShapeInOut = Enum.ParticleEmitterShapeInOut.Outward
		e.ShapeStyle = Enum.ParticleEmitterShapeStyle.Volume
		e.LockedToPart = true
		e.Color = ColorSequence.new(color, color:Lerp(Color3.new(1, 1, 1), 0.25))
		e.LightEmission = 1
		e.LightInfluence = 0
		e.Brightness = 1.4
		e.Size = NumberSequence.new({ kp(0, puffSize * 0.7), kp(1, puffSize) })
		e.Transparency = NumberSequence.new({ kp(0, 1), kp(0.25, 0.72), kp(0.75, 0.78), kp(1, 1) })
		e.Lifetime = NumberRange.new(16, 24)
		e.Rate = 2.5
		e.Speed = NumberRange.new(0.3, 1.5)
		e.SpreadAngle = Vector2.new(180, 180)
		e.Rotation = NumberRange.new(0, 360)
		e.RotSpeed = NumberRange.new(-3, 3)
		e.Parent = box
		e:Emit(40) -- сразу заполнить облако, не ждать
	end
	-- редкие яркие звёзды внутри туманности
	local stars = Instance.new("ParticleEmitter")
	stars.Name = "Stars"
	stars.Texture = SPARK
	stars.Shape = Enum.ParticleEmitterShape.Box
	stars.LockedToPart = true
	stars.LightEmission = 1
	stars.LightInfluence = 0
	stars.Color = ColorSequence.new(Color3.new(1, 1, 1), colors[1])
	stars.Size = NumberSequence.new({ kp(0, 0), kp(0.5, puffSize * 0.08), kp(1, 0) })
	stars.Lifetime = NumberRange.new(3, 6)
	stars.Rate = 6
	stars.Speed = NumberRange.new(0, 0)
	stars.Parent = box
	stars:Emit(15)
	return box
end

-- Спиральная галактика: яркое ядро и два рукава из звёздной пыли, медленно вращается.
function SpaceFX.galaxy(parent: Instance, cf: CFrame, radius: number, color: Color3): Model
	local model = Instance.new("Model")
	model.Name = "Galaxy"
	local core = anchor(model, cf, Vector3.one * radius * 0.22)
	core.Name = "Core"
	core.Shape = Enum.PartType.Ball
	core.Material = Enum.Material.Neon
	core.Color = Color3.fromRGB(255, 240, 210)
	core.Transparency = 0.15
	local halo = Instance.new("ParticleEmitter")
	halo.Texture = SPARK
	halo.LockedToPart = true
	halo.LightEmission = 1
	halo.Color = ColorSequence.new(Color3.fromRGB(255, 230, 190))
	halo.Size = NumberSequence.new(math.min(radius * 0.7, 100))
	halo.Transparency = NumberSequence.new({ kp(0, 1), kp(0.5, 0.6), kp(1, 1) })
	halo.Lifetime = NumberRange.new(4)
	halo.Rate = 2
	halo.Speed = NumberRange.new(0)
	halo.Parent = core
	halo:Emit(4)
	local arms = 2
	local dots = 26
	for arm = 0, arms - 1 do
		for i = 1, dots do
			local f = i / dots
			local angle = arm * math.pi + f * math.pi * 2.2
			local r = radius * (0.12 + f * 0.88)
			local p = anchor(model, cf * CFrame.new(math.cos(angle) * r, 0, math.sin(angle) * r), Vector3.one * radius * (0.1 - f * 0.06))
			p.Shape = Enum.PartType.Ball
			p.Material = Enum.Material.Neon
			p.Color = Color3.fromRGB(255, 245, 230):Lerp(color, f)
			p.Transparency = 0.35 + f * 0.5
		end
	end
	model.PrimaryPart = core
	model.Parent = parent
	local base = cf
	animate(model, function(_, t)
		model:PivotTo(base * CFrame.Angles(0, t * 0.04, 0))
		return nil
	end)
	return model
end

-- Полярное сияние: несколько волнистых светящихся лент высоко в небе.
function SpaceFX.aurora(parent: Instance, center: Vector3, colors: { Color3 })
	local folder = Instance.new("Folder")
	folder.Name = "Aurora"
	folder.Parent = parent
	local holder = anchor(folder, CFrame.new(center))
	local beams = {}
	for i = 1, 4 do
		local color = colors[(i - 1) % #colors + 1]
		local y = 380 + i * 45
		local z = -700 - i * 140
		local width = 900 + i * 150
		-- ось вложения смотрит вперёд: лента встаёт вертикальным занавесом
		local a0 = Instance.new("Attachment")
		a0.CFrame = CFrame.fromMatrix(Vector3.new(-width / 2, y, z), Vector3.zAxis, Vector3.yAxis)
		a0.Parent = holder
		local a1 = Instance.new("Attachment")
		a1.CFrame = CFrame.fromMatrix(Vector3.new(width / 2, y + 60, z + i * 40), Vector3.zAxis, Vector3.yAxis)
		a1.Parent = holder
		local beam = Instance.new("Beam")
		beam.Attachment0 = a0
		beam.Attachment1 = a1
		beam.FaceCamera = false
		beam.Segments = 60
		beam.Width0 = 160
		beam.Width1 = 220
		beam.Texture = SMOKE
		beam.TextureMode = Enum.TextureMode.Wrap
		beam.TextureLength = 260
		beam.TextureSpeed = 0.15 + i * 0.05
		beam.LightEmission = 1
		beam.LightInfluence = 0
		beam.Brightness = 2
		beam.Color = ColorSequence.new({
			ColorSequenceKeypoint.new(0, color),
			ColorSequenceKeypoint.new(0.5, color:Lerp(Color3.new(1, 1, 1), 0.3)),
			ColorSequenceKeypoint.new(1, colors[i % #colors + 1]),
		})
		beam.Transparency = NumberSequence.new({ kp(0, 1), kp(0.15, 0.55), kp(0.5, 0.4), kp(0.85, 0.55), kp(1, 1) })
		beam.Parent = holder
		table.insert(beams, { beam = beam, phase = i * 1.7 })
	end
	animate(folder, function(_, t)
		for _, b in beams do
			b.beam.CurveSize0 = math.sin(t * 0.35 + b.phase) * 260
			b.beam.CurveSize1 = math.cos(t * 0.27 + b.phase) * 260
		end
		return nil
	end)
end

-- Падающие звёзды: время от времени чертят небо и гаснут.
function SpaceFX.shootingStars(parent: Instance, center: Vector3, every: NumberRange)
	local rnd = Random.new()
	local nextAt = rnd:NextNumber(1, every.Max)
	animate(parent, function(_, t)
		if t < nextAt then
			return nil
		end
		nextAt = t + rnd:NextNumber(every.Min, every.Max)
		local from = center + Vector3.new(rnd:NextNumber(-900, 900), rnd:NextNumber(450, 700), rnd:NextNumber(-1100, -500))
		local dir = Vector3.new(rnd:NextNumber(-1, 1), rnd:NextNumber(-0.45, -0.2), rnd:NextNumber(-0.3, 0.3)).Unit
		local star = anchor(parent, CFrame.new(from), Vector3.one * 3)
		star.Shape = Enum.PartType.Ball
		star.Material = Enum.Material.Neon
		star.Color = Color3.fromRGB(255, 250, 230)
		star.Transparency = 0
		local a0 = Instance.new("Attachment")
		a0.Position = Vector3.new(0, 1.2, 0)
		a0.Parent = star
		local a1 = Instance.new("Attachment")
		a1.Position = Vector3.new(0, -1.2, 0)
		a1.Parent = star
		local trail = Instance.new("Trail")
		trail.Attachment0 = a0
		trail.Attachment1 = a1
		trail.Lifetime = 0.5
		trail.LightEmission = 1
		trail.FaceCamera = true
		trail.WidthScale = NumberSequence.new({ kp(0, 1), kp(1, 0) })
		trail.Transparency = NumberSequence.new({ kp(0, 0), kp(1, 1) })
		trail.Color = ColorSequence.new(Color3.fromRGB(255, 255, 255), Color3.fromRGB(150, 200, 255))
		trail.Parent = star
		local life = 0
		animate(star, function(dt)
			life += dt
			star.CFrame += dir * 900 * dt
			star.Transparency = math.clamp(life - 0.6, 0, 1)
			if life > 1.4 then
				star:Destroy()
				return false
			end
			return nil
		end)
		return nil
	end)
end

-- Всё небо планеты. center: середина площадки этой планеты.
function SpaceFX.planetSky(parent: Instance, center: Vector3, sky)
	local nebula = sky.nebula
	SpaceFX.nebula(parent, CFrame.new(center + Vector3.new(-900, 650, -1300)), Vector3.new(700, 220, 260), nebula)
	SpaceFX.nebula(parent, CFrame.new(center + Vector3.new(1100, 520, 700)), Vector3.new(520, 180, 240), { nebula[#nebula] })
	if sky.galaxy then
		SpaceFX.galaxy(parent, CFrame.new(center + Vector3.new(-300, 820, 1000)) * CFrame.Angles(0.5, 0, 0.3), 160, nebula[1])
	end
	if sky.aurora then
		SpaceFX.aurora(parent, center, sky.aurora)
	end
	SpaceFX.shootingStars(parent, center, NumberRange.new(4, 9))
end

-- Фон трассы полёта: туманности и галактики проплывают мимо медленнее астероидов (параллакс).
-- Возвращает функцию для каждого кадра.
function SpaceFX.flightBackdrop(parent: Instance, lane: Vector3, from, to): (number, number) -> ()
	local clouds = {}
	local palette = { from.sky.nebula[1], to.sky.nebula[1], to.sky.nebula[#to.sky.nebula] }
	for i = 1, 6 do
		local side = (i % 2 == 0) and 1 or -1
		local offset = Vector3.new(side * (380 + (i * 97) % 260), -120 + (i * 53) % 300, -600 - i * 520)
		local box = SpaceFX.nebula(parent, CFrame.new(lane + offset), Vector3.new(420, 200, 320), { palette[(i - 1) % #palette + 1] }, 90)
		table.insert(clouds, { part = box, offset = offset })
	end
	SpaceFX.galaxy(parent, CFrame.new(lane + Vector3.new(-700, 420, -2600)) * CFrame.Angles(0.9, 0, 0.4), 220, to.sky.nebula[1])
	SpaceFX.galaxy(parent, CFrame.new(lane + Vector3.new(900, -380, -3000)) * CFrame.Angles(-0.6, 0, -0.3), 140, from.sky.nebula[1])
	local SPAN = 6 * 520
	return function(dt: number, speed: number)
		for _, c in clouds do
			c.offset += Vector3.new(0, 0, speed * 0.35 * dt)
			if c.offset.Z > 300 then
				c.offset -= Vector3.new(0, 0, SPAN)
			end
			c.part.CFrame = CFrame.new(lane + c.offset)
		end
	end
end

return SpaceFX
