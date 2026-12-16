-- Эффекты в аниме-стиле: кадр удара, спидлайны, звёздные вспышки, лучи, ударные волны,
-- трещины, пыль, тряска камеры и позы персонажа без загрузки анимаций.
-- Всё из частиц, лучей (Beam), неоновых деталей и интерфейса, без картинок.

local Lighting = game:GetService("Lighting")
local Players = game:GetService("Players")
local RunService = game:GetService("RunService")
local TweenService = game:GetService("TweenService")
local Workspace = game:GetService("Workspace")

local VFX = {}

local SPARK = "rbxasset://textures/particles/sparkles_main.dds"
local SMOKE = "rbxasset://textures/particles/smoke_main.dds"
local WHITE = Color3.new(1, 1, 1)
local BLACK = Color3.new(0, 0, 0)

local player = Players.LocalPlayer
local rnd = Random.new()

local function unitVector(): Vector3
	local z = rnd:NextNumber(-1, 1)
	local a = rnd:NextNumber(0, math.pi * 2)
	local r = math.sqrt(1 - z * z)
	return Vector3.new(r * math.cos(a), r * math.sin(a), z)
end

local function kp(t: number, v: number)
	return NumberSequenceKeypoint.new(t, v)
end

local function tween(inst: Instance, time: number, props, style: Enum.EasingStyle?, dir: Enum.EasingDirection?)
	local t = TweenService:Create(inst, TweenInfo.new(time, style or Enum.EasingStyle.Quad, dir or Enum.EasingDirection.Out), props)
	t:Play()
	return t
end

-- Каждый кадр зовёт fn(t, dt) в течение duration секунд, потом done().
local function run(duration: number, fn: (number, number) -> (), done: (() -> ())?)
	local t = 0
	local conn
	conn = RunService.Heartbeat:Connect(function(dt)
		t += dt
		local ok, err = pcall(fn, math.min(t, duration), dt)
		if not ok then
			warn("VFX: " .. tostring(err))
			t = duration
		end
		if t >= duration then
			conn:Disconnect()
			if done then
				done()
			end
		end
	end)
end

local function camera(): Camera
	return Workspace.CurrentCamera
end

---------------------------------------------------------------- 3D-детали
local worldFolder: Folder? = nil
local function world(): Folder
	if worldFolder and worldFolder.Parent then
		return worldFolder
	end
	local f = Instance.new("Folder")
	f.Name = "VFX"
	f.Parent = Workspace
	worldFolder = f
	return f
end

local function part(props): Part
	local p = Instance.new("Part")
	p.Anchored = true
	p.CanCollide = false
	p.CanQuery = false
	p.CanTouch = false
	p.CastShadow = false
	p.Material = Enum.Material.Neon
	p.TopSurface = Enum.SurfaceType.Smooth
	p.BottomSurface = Enum.SurfaceType.Smooth
	for k, v in props do
		(p :: any)[k] = v
	end
	if not props.Parent then
		p.Parent = world()
	end
	return p
end

-- holder всегда без поворота, так что локальная позиция = мировая минус центр holder
local function attachmentAt(holder: BasePart, pos: Vector3): Attachment
	local a = Instance.new("Attachment")
	a.Position = pos - holder.CFrame.Position
	a.Parent = holder
	return a
end

local function spikeBeam(holder: BasePart, a0: Attachment, a1: Attachment, color: Color3, width: number): Beam
	local b = Instance.new("Beam")
	b.Attachment0 = a0
	b.Attachment1 = a1
	b.FaceCamera = true
	b.Segments = 1
	b.Width0 = width
	b.Width1 = 0
	b.LightEmission = 1
	b.LightInfluence = 0
	b.Brightness = 3
	b.Color = ColorSequence.new(color)
	b.Transparency = NumberSequence.new(0)
	b.Parent = holder
	return b
end

-- Четырёхконечная звезда-вспышка, всегда повёрнута к камере.
function VFX.starBurst(pos: Vector3, color: Color3, size: number, duration: number?)
	local life = duration or 0.35
	local holder = part({ Transparency = 1, Size = Vector3.one * 0.2, CFrame = CFrame.new(pos) })
	local center = attachmentAt(holder, pos)
	local tips, beams = {}, {}
	for i = 1, 4 do
		tips[i] = attachmentAt(holder, pos)
		table.insert(beams, { beam = spikeBeam(holder, center, tips[i], color, size * 0.32), w = size * 0.32 })
		table.insert(beams, { beam = spikeBeam(holder, center, tips[i], WHITE, size * 0.13), w = size * 0.13 })
	end
	local core = part({ Shape = Enum.PartType.Ball, Color = WHITE, Size = Vector3.one * size * 0.25, CFrame = CFrame.new(pos) })
	tween(core, life, { Size = Vector3.one * size * 0.05, Transparency = 1 })
	local spin = rnd:NextNumber(-0.4, 0.4)
	run(life, function(t)
		local cam = camera()
		local right, up = cam.CFrame.RightVector, cam.CFrame.UpVector
		-- быстро раскрывается, потом сжимается в точку
		local k = t / life
		local scale = k < 0.18 and (k / 0.18) * 1.15 or 1.15 * (1 - (k - 0.18) / 0.82) ^ 1.6
		local angle = spin * k
		for i = 1, 4 do
			local a = angle + (i - 1) * math.pi / 2
			local dir = right * math.cos(a) + up * math.sin(a)
			local len = size * scale * ((i % 2 == 0) and 0.75 or 1)
			tips[i].Position = dir * len
		end
		for _, b in beams do
			b.beam.Width0 = b.w * math.max(scale, 0.05)
		end
	end, function()
		holder:Destroy()
		core:Destroy()
	end)
end

-- Лучи во все стороны из точки (тонкие, вылетают и гаснут).
function VFX.radialRays(pos: Vector3, colors: { Color3 }, count: number, length: number, duration: number?)
	local life = duration or 0.45
	local holder = part({ Transparency = 1, Size = Vector3.one * 0.2, CFrame = CFrame.new(pos) })
	local rays = {}
	for i = 1, count do
		local dir = unitVector()
		local a0 = attachmentAt(holder, pos)
		local a1 = attachmentAt(holder, pos)
		local b = spikeBeam(holder, a0, a1, colors[(i - 1) % #colors + 1], rnd:NextNumber(0.25, 0.9))
		b.Width1 = b.Width0 * 0.3
		table.insert(rays, { a0 = a0, a1 = a1, dir = dir, len = length * rnd:NextNumber(0.5, 1.2), beam = b, delay = rnd:NextNumber(0, 0.12) })
	end
	run(life, function(t)
		for _, r in rays do
			local k = math.clamp((t - r.delay) / (life - r.delay), 0, 1)
			local head = 1 - (1 - k) ^ 3
			local tail = math.max(0, (k - 0.35) / 0.65) ^ 1.5
			r.a1.Position = r.dir * r.len * head
			r.a0.Position = r.dir * r.len * tail
			r.beam.Transparency = NumberSequence.new(math.clamp(k * 1.2 - 0.2, 0, 1))
		end
	end, function()
		holder:Destroy()
	end)
end

-- Ударная волна: кольцо из неоновых сегментов по земле + прозрачная сфера-силовое поле.
function VFX.shockwave(pos: Vector3, color: Color3, radius: number, duration: number?, withSphere: boolean?)
	local life = duration or 0.5
	local segs = {}
	local n = 28
	for i = 1, n do
		segs[i] = part({ Color = color, Size = Vector3.new(1, 0.35, 1), CFrame = CFrame.new(pos) })
	end
	local sphere: Part? = nil
	if withSphere then
		sphere = part({
			Shape = Enum.PartType.Ball,
			Material = Enum.Material.ForceField,
			Color = color,
			Size = Vector3.one * 2,
			CFrame = CFrame.new(pos),
		})
	end
	run(life, function(t)
		local k = t / life
		local r = radius * (1 - (1 - k) ^ 3)
		local arc = 2 * math.pi * math.max(r, 1) / n
		for i, s in segs do
			local a = (i / n) * math.pi * 2
			s.Size = Vector3.new(math.max(0.3, 1.6 * (1 - k)), 0.35, arc * 1.05)
			s.CFrame = CFrame.new(pos + Vector3.new(math.cos(a) * r, 0.3, math.sin(a) * r)) * CFrame.Angles(0, -a, 0)
			s.Transparency = k ^ 1.5
		end
		if sphere then
			sphere.Size = Vector3.one * math.max(2, r * 1.6)
			sphere.Transparency = 0.2 + k * 0.8
		end
	end, function()
		for _, s in segs do
			s:Destroy()
		end
		if sphere then
			sphere:Destroy()
		end
	end)
end

-- Дуга-разрез (полумесяц), утолщается к середине и сметается по кругу.
function VFX.slash(cf: CFrame, radius: number, color: Color3, duration: number?)
	local life = duration or 0.35
	local n = 16
	local segs = {}
	for i = 1, n do
		local f = (i - 0.5) / n
		local a = -math.pi * 0.55 + f * math.pi * 1.1
		local thick = math.sin(f * math.pi) * radius * 0.16 + 0.1
		local p = part({
			Color = i % 3 == 0 and WHITE or color,
			Size = Vector3.new(thick, 0.15, radius * 0.24),
			CFrame = cf * CFrame.Angles(0, a, 0) * CFrame.new(0, 0, -radius),
			Transparency = 1,
		})
		segs[i] = { part = p, f = f }
	end
	run(life, function(t)
		local k = t / life
		local sweep = math.min(1, k / 0.35)
		for _, s in segs do
			local visible = s.f <= sweep
			s.part.Transparency = visible and math.clamp((k - 0.35) / 0.65, 0, 1) ^ 0.8 or 1
		end
	end, function()
		for _, s in segs do
			s.part:Destroy()
		end
	end)
end

-- Трещины на земле со свечением внутри; гаснут через пару секунд.
function VFX.cracks(pos: Vector3, color: Color3, size: number)
	local params = RaycastParams.new()
	params.FilterType = Enum.RaycastFilterType.Exclude
	local ignore = { world() }
	for _, plr in Players:GetPlayers() do
		if plr.Character then
			table.insert(ignore, plr.Character)
		end
	end
	local aliens = Workspace:FindFirstChild("Aliens")
	if aliens then
		table.insert(ignore, aliens)
	end
	params.FilterDescendantsInstances = ignore
	local hit = Workspace:Raycast(pos + Vector3.new(0, 4, 0), Vector3.new(0, -14, 0), params)
	local groundY = hit and hit.Position.Y or pos.Y - 3
	local pieces = {}
	local branches = 8
	for b = 1, branches do
		local angle = (b / branches) * math.pi * 2 + rnd:NextNumber(-0.3, 0.3)
		local at = Vector3.new(pos.X, groundY, pos.Z)
		local segments = rnd:NextInteger(3, 5)
		for s = 1, segments do
			angle += rnd:NextNumber(-0.45, 0.45)
			local len = size * rnd:NextNumber(0.18, 0.32) * (1 - s / (segments + 2))
			local dir = Vector3.new(math.cos(angle), 0, math.sin(angle))
			local to = at + dir * len
			local width = size * 0.05 * (1 - s / (segments + 1)) + 0.15
			local mid = (at + to) / 2
			local look = CFrame.lookAt(mid, mid + dir)
			table.insert(pieces, part({
				Material = Enum.Material.Slate,
				Color = Color3.fromRGB(25, 18, 35),
				Size = Vector3.new(width * 1.8, 0.12, len),
				CFrame = look + Vector3.new(0, 0.05, 0),
			}))
			table.insert(pieces, part({
				Color = color,
				Size = Vector3.new(width * 0.7, 0.14, len * 0.95),
				CFrame = look + Vector3.new(0, 0.07, 0),
			}))
			at = to
		end
	end
	task.delay(2.2, function()
		for _, p in pieces do
			tween(p, 1, { Transparency = 1 })
		end
		task.delay(1.1, function()
			for _, p in pieces do
				p:Destroy()
			end
		end)
	end)
end

-- Частицы-всплеск: пыль, блёстки и т. п.
local function burst(pos: Vector3, props, count: number, lifetime: number)
	local holder = part({ Transparency = 1, Size = Vector3.one * 0.2, CFrame = CFrame.new(pos) })
	local e = Instance.new("ParticleEmitter")
	e.Enabled = false
	for k, v in props do
		(e :: any)[k] = v
	end
	e.Parent = holder
	e:Emit(count)
	task.delay(lifetime + 0.2, function()
		holder:Destroy()
	end)
	return e
end

function VFX.dust(pos: Vector3, size: number)
	burst(pos, {
		Texture = SMOKE,
		Color = ColorSequence.new(Color3.fromRGB(230, 225, 240)),
		Size = NumberSequence.new({ kp(0, size * 0.15), kp(1, size * 0.45) }),
		Transparency = NumberSequence.new({ kp(0, 0.35), kp(1, 1) }),
		Lifetime = NumberRange.new(0.8, 1.4),
		Speed = NumberRange.new(size * 0.6, size * 1.1),
		SpreadAngle = Vector2.new(85, 85),
		EmissionDirection = Enum.NormalId.Top,
		Drag = 3,
		Acceleration = Vector3.new(0, -4, 0),
		RotSpeed = NumberRange.new(-60, 60),
	}, 26, 1.4)
end

-- Разлетающиеся звёздочки (как в конце суперудара).
function VFX.sparkles(pos: Vector3, colors: { Color3 }, count: number, speed: number)
	local seq = { ColorSequenceKeypoint.new(0, WHITE) }
	for i, c in colors do
		table.insert(seq, ColorSequenceKeypoint.new(i / #colors, c))
	end
	burst(pos, {
		Texture = SPARK,
		Color = ColorSequence.new(seq),
		LightEmission = 1,
		Size = NumberSequence.new({ kp(0, speed * 0.06), kp(0.6, speed * 0.05), kp(1, 0) }),
		Lifetime = NumberRange.new(0.7, 1.6),
		Speed = NumberRange.new(speed * 0.4, speed),
		SpreadAngle = Vector2.new(180, 180),
		Drag = 2.5,
		Acceleration = Vector3.new(0, -3, 0),
		Rotation = NumberRange.new(0, 360),
		RotSpeed = NumberRange.new(-200, 200),
	}, count, 1.6)
end

-- Свет стягивается в точку (замах).
function VFX.gather(pos: Vector3, color: Color3, radius: number, duration: number)
	local holder = part({ Transparency = 1, Shape = Enum.PartType.Ball, Size = Vector3.one * radius * 2, CFrame = CFrame.new(pos) })
	local e = Instance.new("ParticleEmitter")
	e.Texture = SPARK
	e.Shape = Enum.ParticleEmitterShape.Sphere
	e.ShapeInOut = Enum.ParticleEmitterShapeInOut.Inward
	e.ShapeStyle = Enum.ParticleEmitterShapeStyle.Surface
	e.Color = ColorSequence.new(WHITE, color)
	e.LightEmission = 1
	e.Size = NumberSequence.new({ kp(0, 0.2), kp(0.5, 0.7), kp(1, 0.1) })
	e.Lifetime = NumberRange.new(0.3, 0.4)
	e.Speed = NumberRange.new(radius / 0.35)
	e.Rate = 120
	e.Parent = holder
	local orb = part({ Shape = Enum.PartType.Ball, Color = color, Size = Vector3.one * 0.3, CFrame = CFrame.new(pos) })
	local inner = part({ Shape = Enum.PartType.Ball, Color = WHITE, Size = Vector3.one * 0.2, CFrame = CFrame.new(pos) })
	local light = Instance.new("PointLight")
	light.Color = color
	light.Range = 14
	light.Brightness = 0
	light.Parent = orb
	run(duration, function(t)
		local k = t / duration
		orb.Size = Vector3.one * (0.3 + k * 2.6)
		orb.Transparency = 0.35 + 0.1 * math.sin(t * 40)
		inner.Size = Vector3.one * (0.2 + k * 1.4)
		light.Brightness = k * 6
	end, function()
		holder:Destroy()
		orb:Destroy()
		inner:Destroy()
	end)
end

-- Тёмная сфера со светящимся краем (для чёрных дыр и замаха).
function VFX.darkSphere(pos: Vector3, radius: number, rim: Color3, duration: number)
	local ball = part({ Shape = Enum.PartType.Ball, Material = Enum.Material.SmoothPlastic, Color = BLACK, Size = Vector3.one * 0.5, CFrame = CFrame.new(pos) })
	local hl = Instance.new("Highlight")
	hl.FillColor = BLACK
	hl.FillTransparency = 0
	hl.OutlineColor = rim
	hl.OutlineTransparency = 0
	hl.DepthMode = Enum.HighlightDepthMode.Occluded
	hl.Adornee = ball
	hl.Parent = ball
	local shell = part({ Shape = Enum.PartType.Ball, Material = Enum.Material.ForceField, Color = rim, Size = Vector3.one * 0.6, CFrame = CFrame.new(pos) })
	run(duration, function(t)
		local k = t / duration
		local grow = k < 0.25 and (k / 0.25) or (k < 0.75 and 1 or 1 - (k - 0.75) / 0.25)
		local s = math.max(0.1, radius * 2 * (1 - (1 - grow) ^ 3))
		ball.Size = Vector3.one * s
		shell.Size = Vector3.one * s * 1.12
	end, function()
		ball:Destroy()
		shell:Destroy()
	end)
end

---------------------------------------------------------------- экран
local overlayGui: ScreenGui? = nil
local function overlay(): ScreenGui
	if overlayGui and overlayGui.Parent then
		return overlayGui
	end
	local gui = Instance.new("ScreenGui")
	gui.Name = "VFXOverlay"
	gui.IgnoreGuiInset = true
	gui.ResetOnSpawn = false
	gui.DisplayOrder = 50
	gui.Parent = player:WaitForChild("PlayerGui")
	overlayGui = gui
	return gui
end

local function fullFrame(color: Color3, transparency: number, z: number): Frame
	local f = Instance.new("Frame")
	f.Size = UDim2.fromScale(1, 1)
	f.BorderSizePixel = 0
	f.BackgroundColor3 = color
	f.BackgroundTransparency = transparency
	f.ZIndex = z
	f.Parent = overlay()
	return f
end

function VFX.flash(color: Color3, duration: number, start: number?)
	local f = fullFrame(color, start or 0.1, 20)
	tween(f, duration, { BackgroundTransparency = 1 })
	task.delay(duration + 0.05, function()
		f:Destroy()
	end)
end

-- Радиальные спидлайны: мерцают от краёв экрана к центру.
function VFX.speedLines(duration: number, color: Color3, count: number?, z: number?, parent: Instance?): Frame
	local holder = Instance.new("Frame")
	holder.Name = "SpeedLines"
	holder.Size = UDim2.fromScale(1, 1)
	holder.BackgroundTransparency = 1
	holder.ZIndex = z or 15
	holder.Parent = parent or overlay()
	local lines = {}
	for i = 1, count or 46 do
		local f = Instance.new("Frame")
		f.AnchorPoint = Vector2.new(0.5, 0.5)
		f.BorderSizePixel = 0
		f.BackgroundColor3 = color
		f.ZIndex = holder.ZIndex
		local g = Instance.new("UIGradient")
		g.Transparency = NumberSequence.new({ kp(0, 1), kp(0.45, 0.15), kp(1, 0) })
		g.Parent = f
		f.Parent = holder
		lines[i] = f
	end
	local acc = 1
	run(duration, function(t, dt)
		acc += dt
		if acc < 1 / 24 then
			return
		end
		acc = 0
		local vp = camera().ViewportSize
		local cx, cy = vp.X / 2, vp.Y / 2
		local far = math.sqrt(cx * cx + cy * cy)
		local fade = math.clamp((t / duration - 0.7) / 0.3, 0, 1)
		for _, f in lines do
			local a = rnd:NextNumber(0, math.pi * 2)
			local len = far * rnd:NextNumber(0.25, 0.6)
			local inner = far * rnd:NextNumber(0.35, 0.75)
			local r = inner + len / 2
			f.Size = UDim2.fromOffset(len, rnd:NextNumber(1.5, 6))
			f.Position = UDim2.fromOffset(cx + math.cos(a) * r, cy + math.sin(a) * r)
			f.Rotation = math.deg(a)
			f.BackgroundTransparency = fade
		end
	end, function()
		holder:Destroy()
	end)
	return holder
end

-- Кадр удара: мир на миг чёрно-белый и контрастный, поверх белые штрихи. Половину времени инверсия.
function VFX.impactFrame(duration: number, subject: Instance?)
	local grade = Instance.new("ColorCorrectionEffect")
	grade.Name = "ImpactFrame"
	grade.Saturation = -1
	grade.Contrast = 2.5
	grade.Brightness = 0.1
	grade.Parent = Lighting
	local back = fullFrame(BLACK, 0.45, 16)
	local lines = VFX.speedLines(duration, WHITE, 60, 17)
	local hl: Highlight? = nil
	if subject then
		hl = Instance.new("Highlight")
		hl.FillColor = BLACK
		hl.FillTransparency = 0
		hl.OutlineColor = WHITE
		hl.DepthMode = Enum.HighlightDepthMode.AlwaysOnTop
		hl.Adornee = subject
		hl.Parent = world()
	end
	task.delay(duration * 0.5, function()
		-- инверсия: белый фон, чёрные штрихи, белый силуэт
		back.BackgroundColor3 = WHITE
		back.BackgroundTransparency = 0.35
		for _, f in lines:GetChildren() do
			if f:IsA("Frame") then
				f.BackgroundColor3 = BLACK
			end
		end
		if hl then
			hl.FillColor = WHITE
			hl.OutlineColor = BLACK
		end
	end)
	task.delay(duration, function()
		grade:Destroy()
		back:Destroy()
		if hl then
			hl:Destroy()
		end
	end)
end

function VFX.blurPulse(size: number, duration: number)
	local blur = Instance.new("BlurEffect")
	blur.Name = "VFXBlur"
	blur.Size = size
	blur.Parent = Lighting
	tween(blur, duration, { Size = 0 })
	task.delay(duration + 0.05, function()
		blur:Destroy()
	end)
end

---------------------------------------------------------------- камера
local shakePower = 0
function VFX.shake(power: number)
	shakePower = math.max(shakePower, power)
end

function VFX.fovPunch(to: number, back: number, inTime: number, outTime: number)
	local cam = camera()
	tween(cam, inTime, { FieldOfView = to }, Enum.EasingStyle.Quad)
	task.delay(inTime, function()
		tween(cam, outTime, { FieldOfView = back }, Enum.EasingStyle.Sine)
	end)
end

---------------------------------------------------------------- позы персонажа
-- Поверх обычной анимации докручиваем суставы (каждый кадр перед физикой).
type Pose = { [string]: CFrame }

local R15_JOINTS = {
	Root = "LowerTorso",
	Waist = "UpperTorso",
	RightShoulder = "RightUpperArm",
	LeftShoulder = "LeftUpperArm",
	RightHip = "RightUpperLeg",
	LeftHip = "LeftUpperLeg",
	RightKnee = "RightLowerLeg",
	LeftKnee = "LeftLowerLeg",
}
local R6_JOINTS = {
	RightShoulder = "Right Shoulder",
	LeftShoulder = "Left Shoulder",
}

local POSES: { [string]: Pose } = {
	charge = {
		Root = CFrame.new(0, -0.9, 0) * CFrame.Angles(math.rad(-15), 0, 0),
		Waist = CFrame.Angles(0, math.rad(-35), 0),
		RightShoulder = CFrame.Angles(math.rad(-40), 0, math.rad(25)),
		LeftShoulder = CFrame.Angles(math.rad(70), 0, math.rad(-30)),
		RightHip = CFrame.Angles(math.rad(60), 0, 0),
		LeftHip = CFrame.Angles(math.rad(25), 0, 0),
		RightKnee = CFrame.Angles(math.rad(-80), 0, 0),
		LeftKnee = CFrame.Angles(math.rad(-45), 0, 0),
	},
	release = {
		Root = CFrame.new(0, -0.6, 0) * CFrame.Angles(math.rad(-20), 0, 0),
		Waist = CFrame.Angles(0, math.rad(30), 0),
		RightShoulder = CFrame.Angles(math.rad(95), 0, 0),
		LeftShoulder = CFrame.Angles(math.rad(-35), 0, math.rad(-20)),
		RightHip = CFrame.Angles(math.rad(45), 0, 0),
		LeftHip = CFrame.Angles(math.rad(-20), 0, 0),
		RightKnee = CFrame.Angles(math.rad(-60), 0, 0),
		LeftKnee = CFrame.Angles(math.rad(-10), 0, 0),
	},
}

-- R6 суставы повёрнуты иначе: руку вперёд поднимает поворот вокруг Z.
local R6_POSES: { [string]: Pose } = {
	charge = {
		RightShoulder = CFrame.Angles(0, 0, math.rad(-40)),
		LeftShoulder = CFrame.Angles(0, 0, math.rad(-70)),
	},
	release = {
		RightShoulder = CFrame.Angles(0, 0, math.rad(95)),
		LeftShoulder = CFrame.Angles(0, 0, math.rad(35)),
	},
}

local function findMotors(character: Model): ({ [string]: Motor6D }, boolean)
	local motors = {}
	local isR15 = character:FindFirstChild("UpperTorso") ~= nil
	local map = isR15 and R15_JOINTS or R6_JOINTS
	for key, where in map do
		local motor: Instance? = nil
		if isR15 then
			local p = character:FindFirstChild(where)
			motor = p and p:FindFirstChild(key)
		else
			local torso = character:FindFirstChild("Torso")
			motor = torso and torso:FindFirstChild(where)
		end
		if motor and motor:IsA("Motor6D") then
			motors[key] = motor
		end
	end
	return motors, isR15
end

-- keyframes: { {time, poseName}, ... }; между ними плавный переход, в конце возврат к обычной анимации.
function VFX.playPose(character: Model, keyframes: { { any } }, total: number)
	local motors, isR15 = findMotors(character)
	if next(motors) == nil then
		return
	end
	local set = isR15 and POSES or R6_POSES
	local t = 0
	local conn
	conn = RunService.Stepped:Connect(function(_, dt)
		t += dt
		if t >= total or not character.Parent then
			conn:Disconnect()
			return
		end
		-- найти текущую пару ключей
		local prev, nxt = keyframes[1], keyframes[#keyframes]
		for i = 1, #keyframes - 1 do
			if t >= keyframes[i][1] and t < keyframes[i + 1][1] then
				prev, nxt = keyframes[i], keyframes[i + 1]
				break
			end
		end
		local span = math.max(0.001, nxt[1] - prev[1])
		local a = math.clamp((t - prev[1]) / span, 0, 1)
		a = a * a * (3 - 2 * a)
		-- вес позы: быстро входит, в конце плавно уходит
		local weight = math.clamp(t / 0.12, 0, 1) * math.clamp((total - t) / 0.3, 0, 1)
		local p0 = set[prev[2]] or {}
		local p1 = set[nxt[2]] or {}
		for key, motor in motors do
			local c0 = p0[key] or CFrame.identity
			local c1 = p1[key] or CFrame.identity
			local target = c0:Lerp(c1, a)
			motor.Transform = motor.Transform * CFrame.identity:Lerp(target, weight)
		end
	end)
end

---------------------------------------------------------------- готовые сочетания
-- Попадание лазера: маленькая звезда и искры.
function VFX.hit(pos: Vector3, color: Color3)
	VFX.starBurst(pos, color, 2.4, 0.22)
	VFX.sparkles(pos, { color }, 6, 14)
end

-- Пришелец исчезает: звезда, лучи, кольцо, звёздочки.
function VFX.vanish(pos: Vector3, color: Color3, big: boolean, mine: boolean)
	local s = big and 1.8 or 1
	VFX.starBurst(pos, color, 7 * s, 0.4)
	VFX.radialRays(pos, { color, WHITE }, big and 18 or 10, 9 * s, 0.4)
	VFX.shockwave(pos - Vector3.new(0, 1.5, 0), color, 7 * s, 0.4)
	VFX.sparkles(pos, { color, Color3.fromRGB(255, 220, 255) }, big and 40 or 18, 22 * s)
	if mine then
		VFX.shake(big and 0.8 or 0.35)
	end
end

-- Замах суперудара (у всех игроков): свет стягивается к руке, вокруг крутятся дуги.
function VFX.ultimateWindup(character: Model, color: Color3, color2: Color3, windup: number)
	local root = character:FindFirstChild("HumanoidRootPart") :: BasePart?
	if not root then
		return
	end
	VFX.playPose(character, { { 0, "charge" }, { windup * 0.85, "charge" }, { windup, "release" }, { windup + 0.6, "release" } }, windup + 0.9)
	local cf = root.CFrame
	local hand = (cf * CFrame.new(1.6, 0.4, -1.2)).Position
	VFX.gather(hand, color, 9, windup)
	VFX.darkSphere(cf.Position, 4.5, color, windup)
	for i = 0, 2 do
		task.delay(i * windup / 3, function()
			local spin = CFrame.new(cf.Position) * CFrame.Angles(rnd:NextNumber(-0.6, 0.6), rnd:NextNumber(0, math.pi * 2), rnd:NextNumber(-0.6, 0.6))
			VFX.slash(spin, 6 + i, i % 2 == 0 and color or color2, 0.3)
		end)
	end
end

-- Сам удар (у всех): звезда, лучи, волна, трещины, пыль, звёздочки.
function VFX.ultimateBurst(center: Vector3, look: Vector3, color: Color3, color2: Color3, radius: number)
	local front = center + look * 4 + Vector3.new(0, 1, 0)
	VFX.starBurst(front, color, 26, 0.6)
	VFX.starBurst(front, color2, 16, 0.45)
	VFX.radialRays(front, { color, color2, WHITE }, 46, radius * 0.7, 0.6)
	VFX.shockwave(center - Vector3.new(0, 2.6, 0), color, radius, 0.7, true)
	task.delay(0.08, function()
		VFX.shockwave(center - Vector3.new(0, 2.6, 0), color2, radius * 0.6, 0.6)
	end)
	VFX.cracks(center, color, 26)
	VFX.dust(center - Vector3.new(0, 2, 0), 14)
	for i = 1, 3 do
		local cf = CFrame.new(front) * CFrame.Angles(rnd:NextNumber(-1, 1), rnd:NextNumber(0, math.pi * 2), rnd:NextNumber(-1, 1))
		VFX.slash(cf, 10 + i * 3, i == 2 and color2 or color, 0.4)
	end
	task.delay(0.15, function()
		VFX.sparkles(front + Vector3.new(0, 4, 0), { color, color2, Color3.fromRGB(255, 230, 120) }, 70, 45)
	end)
end

-- Катсцена у того, кто бьёт: наезд камеры, кадр удара, отъезд с тряской.
function VFX.ultimateCinematic(character: Model, color: Color3, windup: number)
	local root = character:FindFirstChild("HumanoidRootPart") :: BasePart?
	if not root then
		return
	end
	local cam = camera()
	local oldType = cam.CameraType
	local oldFov = cam.FieldOfView
	cam.CameraType = Enum.CameraType.Scriptable
	local cf = root.CFrame
	local face = cf.Position + Vector3.new(0, 1.2, 0)
	local close = CFrame.lookAt((cf * CFrame.new(2.6, 0.9, -6.5)).Position, face)
	local wide = CFrame.lookAt((cf * CFrame.new(9, 4.5, 13)).Position, (cf * CFrame.new(0, 0, -10)).Position)
	tween(cam, windup * 0.4, { CFrame = close, FieldOfView = 52 }, Enum.EasingStyle.Quart)
	VFX.speedLines(windup, WHITE, 40)
	VFX.blurPulse(10, windup * 0.5)
	VFX.flash(color, windup * 0.5, 0.6)
	task.delay(windup - 0.16, function()
		VFX.impactFrame(0.16, character)
	end)
	task.delay(windup, function()
		cam.CFrame = wide
		cam.FieldOfView = 90
		tween(cam, 0.8, { FieldOfView = oldFov }, Enum.EasingStyle.Sine)
		VFX.flash(WHITE, 0.4, 0)
		VFX.speedLines(0.5, color, 50)
		VFX.shake(2.4)
	end)
	task.delay(windup + 1.1, function()
		if cam.CameraType == Enum.CameraType.Scriptable then
			cam.CameraType = oldType
		end
		cam.FieldOfView = oldFov
	end)
end

function VFX.init()
	-- тряска поверх любой камеры
	RunService:BindToRenderStep("VFXShake", Enum.RenderPriority.Camera.Value + 1, function(dt)
		if shakePower <= 0.01 then
			shakePower = 0
			return
		end
		local p = shakePower
		local cam = camera()
		cam.CFrame = cam.CFrame
			* CFrame.new(rnd:NextNumber(-1, 1) * p * 0.25, rnd:NextNumber(-1, 1) * p * 0.25, 0)
			* CFrame.Angles(rnd:NextNumber(-1, 1) * p * 0.012, rnd:NextNumber(-1, 1) * p * 0.012, rnd:NextNumber(-1, 1) * p * 0.02)
		shakePower = math.max(0, shakePower - dt * (2 + shakePower * 2))
	end)
end

return VFX
