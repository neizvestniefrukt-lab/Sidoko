-- Взлёт (катсцена) и полёт между планетами.
-- Трасса целиком на клиенте (без лагов), сервер только проверяет попадания и сбор.

local Players = game:GetService("Players")
local RunService = game:GetService("RunService")
local Workspace = game:GetService("Workspace")

local Shared = game:GetService("ReplicatedStorage"):WaitForChild("Shared")
local Config = require(Shared.Config)
local Models = require(Shared.Models)
local Remotes = require(Shared.Remotes)

local Combat = require(script.Parent.Combat)
local Environment = require(script.Parent.Environment)
local Sounds = require(script.Parent.Sounds)
local SpaceFX = require(script.Parent.SpaceFX)
local VFX = require(script.Parent.VFX)

local Flight = {}

local player = Players.LocalPlayer
local ui: any = nil -- модуль интерфейса, задаётся в init
local LANE = Vector3.new(0, 9000, 0) -- трасса далеко над миром, видна только этому игроку
local SHIP_RADIUS = 2.6

local current: any = nil

local function camera(): Camera
	return Workspace.CurrentCamera
end

local function controls()
	local ok, module = pcall(function()
		return require(player:WaitForChild("PlayerScripts"):WaitForChild("PlayerModule")):GetControls()
	end)
	return ok and module or nil
end

local function shakeOffset(power: number): CFrame
	if power <= 0 then
		return CFrame.new()
	end
	local t = os.clock() * 40
	return CFrame.new(math.noise(t, 0) * power, math.noise(0, t) * power, 0)
		* CFrame.Angles(0, 0, math.noise(t, t) * power * 0.02)
end

---------------------------------------------------------------- катсцена взлёта
local function cutsceneEarth(plan, folder: Folder)
	local ship = Models.buildShip(plan.upgrades, { booster = true })
	local startCF: CFrame = plan.shipCFrame
	ship:PivotTo(startCF)
	ship.Parent = folder
	local booster = ship:FindFirstChild("Booster") :: Model
	local cam = camera()
	cam.CameraType = Enum.CameraType.Scriptable

	-- камера стоит на земле сбоку от ракеты
	local up = Vector3.new(0, 1, 0)
	local side = startCF.UpVector * Vector3.new(1, 0, 1) -- кабина смотрит к центру планеты
	if side.Magnitude < 0.1 then
		side = Vector3.new(1, 0, 0)
	end
	side = side.Unit
	local groundEye = startCF.Position + side * 55 + Vector3.new(0, -12, 0) + side:Cross(up) * 18

	-- обратный отсчёт с дымом
	for _, emitter in ship:GetDescendants() do
		if emitter:IsA("ParticleEmitter") and emitter.Name == "Smoke" then
			emitter.Enabled = true
			emitter.Rate = 15
		end
	end
	for i = 3, 1, -1 do
		ui.bigText(tostring(i))
		local t0 = os.clock()
		while os.clock() - t0 < 1 do
			cam.CFrame = CFrame.lookAt(groundEye, startCF.Position + Vector3.new(0, 4, 0))
			RunService.RenderStepped:Wait()
		end
	end
	ui.bigText("ПУСК! 🚀")
	Sounds.play("Launch", 0.8)
	VFX.impactFrame(0.14)
	VFX.flash(Color3.fromRGB(255, 200, 120), 0.5, 0.2)
	VFX.shockwave(startCF.Position - Vector3.new(0, 2, 0), Color3.fromRGB(255, 160, 70), 40, 0.8, true)
	VFX.dust(startCF.Position, 20)
	Models.setThrust(ship, true, 90)
	for _, emitter in ship:GetDescendants() do
		if emitter:IsA("ParticleEmitter") and emitter.Name == "Smoke" then
			emitter.Rate = 60
		end
	end

	local total = plan.cutscene - 3
	local t0 = os.clock()
	local detached = false
	local boosterCF: CFrame? = nil
	local boosterVel = 0
	local faded = false
	while true do
		local t = os.clock() - t0
		if t >= total then
			break
		end
		local height = 0.5 * 9 * t * t
		local tilt = math.max(0, t - 3.5) * 0.12 -- ракета понемногу заваливается на курс
		local shipCF = CFrame.new(startCF.Position + Vector3.new(0, height, 0)) * (startCF - startCF.Position) * CFrame.Angles(-tilt, 0, 0)
		ship:PivotTo(shipCF)
		if not detached and t > 3.6 and booster then
			detached = true
			boosterCF = booster:GetPivot()
			boosterVel = 9 * t
			booster.Parent = folder
			Models.setThrust(booster, false)
			-- отделение ступени: кадр удара, звезда, спидлайны
			VFX.impactFrame(0.12)
			VFX.starBurst(boosterCF.Position, Color3.fromRGB(255, 190, 90), 22, 0.5)
			VFX.radialRays(boosterCF.Position, { Color3.fromRGB(255, 200, 120), Color3.new(1, 1, 1) }, 24, 30, 0.5)
			VFX.speedLines(total - t, Color3.new(1, 1, 1), 36)
		end
		if detached and boosterCF and booster then
			boosterVel -= 30 * (1 / 60)
			boosterCF = boosterCF + Vector3.new(0, boosterVel / 60, 0)
			boosterCF = (boosterCF :: CFrame) * CFrame.Angles(0.01, 0, 0.004)
			booster:PivotTo(boosterCF :: CFrame)
		end
		-- камера: сначала с земли, потом догоняет ракету
		local follow = math.clamp((t - 1.2) / 2.5, 0, 1)
		local chaseEye = shipCF.Position + side * 40 + Vector3.new(0, -18, 0)
		local eye = groundEye:Lerp(chaseEye, follow)
		local power = math.clamp(1.2 - t * 0.2, 0.15, 1.2)
		cam.CFrame = CFrame.lookAt(eye, shipCF.Position) * shakeOffset(power)
		if not faded and t > total - 1.1 then
			faded = true
			ui.fade(1, 1)
		end
		RunService.RenderStepped:Wait()
	end
	ship:Destroy()
	if booster then
		booster:Destroy()
	end
end

local function cutsceneTakeoff(plan, folder: Folder)
	local ship = Models.buildShip(plan.upgrades)
	local startCF: CFrame = plan.shipCFrame
	ship:PivotTo(startCF)
	ship.Parent = folder
	Models.setThrust(ship, true, 40)
	Sounds.play("Launch", 0.6, 1.2)
	local cam = camera()
	cam.CameraType = Enum.CameraType.Scriptable
	local eye0 = startCF:PointToWorldSpace(Vector3.new(14, 6, 26))
	local t0 = os.clock()
	local total = plan.cutscene
	local faded = false
	while true do
		local t = os.clock() - t0
		if t >= total then
			break
		end
		local lift = math.min(t, 1.3) / 1.3
		local rise = (1 - (1 - lift) ^ 2) * 10
		local fwdT = math.max(0, t - 1.3)
		local forward = 0.5 * 60 * fwdT * fwdT
		local climb = fwdT * fwdT * 6
		local pitch = math.min(fwdT * 0.25, 0.35)
		local shipCF = startCF * CFrame.new(0, rise + climb, -forward) * CFrame.Angles(pitch, 0, 0)
		ship:PivotTo(shipCF)
		local chase = shipCF:PointToWorldSpace(Vector3.new(0, 7, 28))
		local eye = eye0:Lerp(chase, math.clamp(fwdT / 1.2, 0, 1))
		cam.CFrame = CFrame.lookAt(eye, shipCF.Position) * shakeOffset(0.25)
		if not faded and t > total - 1 then
			faded = true
			ui.fade(1, 0.9)
		end
		RunService.RenderStepped:Wait()
	end
	ship:Destroy()
end

---------------------------------------------------------------- трасса
local function buildLane(folder: Folder, plan)
	-- звёзды летят навстречу
	local emitterPart = Instance.new("Part")
	emitterPart.Anchored = true
	emitterPart.CanCollide = false
	emitterPart.CanQuery = false
	emitterPart.Transparency = 1
	emitterPart.Size = Vector3.new(260, 160, 1)
	emitterPart.CFrame = CFrame.new(LANE + Vector3.new(0, 0, -500))
	emitterPart.Parent = folder
	local stars = Instance.new("ParticleEmitter")
	stars.EmissionDirection = Enum.NormalId.Back
	stars.Rate = 160
	stars.Lifetime = NumberRange.new(2, 2.6)
	stars.Speed = NumberRange.new(240, 300)
	stars.Size = NumberSequence.new(0.35)
	stars.LightEmission = 1
	stars.Color = ColorSequence.new(Color3.fromRGB(200, 220, 255))
	stars.Texture = "rbxasset://textures/particles/sparkles_main.dds"
	stars.Parent = emitterPart

	-- планета назначения растёт впереди
	local dest = Config.Planets[plan.to]
	local planet = Instance.new("Part")
	planet.Shape = Enum.PartType.Ball
	planet.Anchored = true
	planet.CanCollide = false
	planet.CanQuery = false
	planet.Material = Enum.Material.SmoothPlastic
	planet.Color = dest.id == "ton618" and Color3.new(0, 0, 0) or dest.ground
	planet.Size = Vector3.one * 60
	planet.Position = LANE + Vector3.new(60, 30, -2400)
	planet.Parent = folder
	local glow = Instance.new("Part")
	glow.Shape = Enum.PartType.Ball
	glow.Anchored = true
	glow.CanCollide = false
	glow.CanQuery = false
	glow.Material = Enum.Material.Neon
	glow.Color = dest.id == "ton618" and Color3.fromRGB(255, 140, 50) or dest.accent
	glow.Transparency = dest.id == "ton618" and 0.55 or 0.85
	glow.Size = Vector3.one * 66
	glow.Position = planet.Position
	glow.Parent = folder

	local light = Instance.new("PointLight")
	light.Range = 60
	light.Brightness = 2
	light.Color = Color3.fromRGB(200, 220, 255)
	local lightPart = Instance.new("Part")
	lightPart.Anchored = true
	lightPart.CanCollide = false
	lightPart.CanQuery = false
	lightPart.Transparency = 1
	lightPart.Position = LANE + Vector3.new(0, 30, 20)
	lightPart.Parent = folder
	light.Parent = lightPart

	return planet, glow
end

local ASTEROID_COLORS = {
	Color3.fromRGB(120, 92, 70),
	Color3.fromRGB(95, 85, 80),
	Color3.fromRGB(135, 110, 90),
}

local function spawnObject(folder: Folder, obj)
	local model
	if obj.k == "a" then
		model = Models.prop("Asteroid_" .. ((obj.id % 3) + 1), {
			color = ASTEROID_COLORS[(obj.id % 3) + 1],
			material = Enum.Material.Slate,
			scale = obj.s,
		})
	elseif obj.k == "c" then
		model = Models.prop("Crystal")
	elseif obj.k == "b" then
		model = Models.prop("Crystal", { scale = 2.2 })
		local light = Instance.new("PointLight")
		light.Color = Color3.fromRGB(80, 220, 255)
		light.Range = 14
		light.Parent = model.PrimaryPart
	elseif obj.k == "h" then
		model = Models.blackHole(Config.BlackHoles.horizon)
	elseif obj.k == "m" then
		model = Models.meteor(obj.s)
	else
		model = Models.prop("RepairKit", { scale = 1.4 })
	end
	for _, p in model:GetDescendants() do
		if p:IsA("BasePart") then
			p.CanQuery = false
			p.CastShadow = false
		end
	end
	model.Parent = folder
	return model
end

local function explodeAt(pos: Vector3, color: Color3)
	Combat.poof(pos, color, true)
end

local function runLane(plan, folder: Folder)
	local planet, glow = buildLane(folder, plan)
	local ship = Models.buildShip(plan.upgrades)
	ship.Parent = folder
	Models.setThrust(ship, true, 80)
	Environment.space()
	local cam = camera()
	cam.CameraType = Enum.CameraType.Scriptable
	cam.FieldOfView = 75
	ui.fade(0, 0.8)

	local F = Config.Flight
	local W, H = F.laneHalfWidth, F.laneHalfHeight
	local V = F.visualSpeed
	local backdrop = SpaceFX.flightBackdrop(folder, LANE, Config.Planets[plan.from], Config.Planets[plan.to])
	local magnet = math.max(plan.magnet, 3.5)
	local objects = table.clone(plan.objects)
	table.sort(objects, function(a, b)
		return a.t < b.t
	end)
	local nextIndex = 1
	local live: { [number]: any } = {}
	local pos = Vector2.new(0, 0)
	local vel = Vector2.new(0, 0)
	local shake = 0
	local loot = 0
	local ctl = controls()
	local startTime = current.startTime
	local BH = Config.BlackHoles
	local FM = Config.FlightMeteors
	local announced = {}

	ui.flightHint(true)
	while current and not current.ended do
		local dt = RunService.RenderStepped:Wait()
		local elapsed = os.clock() - startTime
		backdrop(dt, V)

		-- управление: WASD / стрелки / джойстик / геймпад
		local move = ctl and ctl:GetMoveVector() or Vector3.zero
		local input = Vector2.new(move.X, -move.Z)
		if input.Magnitude > 1 then
			input = input.Unit
		end
		vel = vel:Lerp(input * 42, math.min(1, dt * 8))
		pos += vel * dt
		-- притяжение чёрных дыр
		for _, entry in live do
			local obj = entry.obj
			if obj.k == "h" and not entry.hit then
				local z = -(obj.t - elapsed) * V
				local d = Vector3.new(obj.x - pos.X, obj.y - pos.Y, z)
				local dist = d.Magnitude
				if dist < BH.pullRadius then
					local flat = Vector2.new(d.X, d.Y)
					if flat.Magnitude > 0.05 then
						pos += flat.Unit * BH.pullStrength * (1 - dist / BH.pullRadius) * dt
					end
					shake = math.max(shake, 0.5 * (1 - dist / BH.pullRadius))
				end
			end
		end
		-- предупреждения
		for i, start in plan.showers or {} do
			if not announced["s" .. i] and elapsed > start - 1.5 then
				announced["s" .. i] = true
				ui.bigText("☄ МЕТЕОРИТЫ!")
			end
		end
		pos = Vector2.new(math.clamp(pos.X, -W, W), math.clamp(pos.Y, -H, H))
		local shipCF = CFrame.new(LANE + Vector3.new(pos.X, pos.Y, 0)) * CFrame.Angles(vel.Y * 0.008, 0, -vel.X * 0.012)
		ship:PivotTo(shipCF)
		shake = math.max(0, shake - dt * 3)
		local eye = LANE + Vector3.new(pos.X * 0.7, pos.Y * 0.7 + 7, 24)
		cam.CFrame = CFrame.lookAt(eye, LANE + Vector3.new(pos.X * 0.85, pos.Y * 0.85 + 1, -40)) * shakeOffset(shake)

		-- планета приближается
		local progress = math.clamp(elapsed / plan.duration, 0, 1)
		local size = 60 + progress ^ 2.2 * 1500
		planet.Size = Vector3.one * size
		planet.Position = LANE + Vector3.new(60, 30 - progress * 300, -2400 + progress * 900)
		glow.Size = Vector3.one * size * 1.08
		glow.Position = planet.Position

		-- новые объекты впереди
		while nextIndex <= #objects and objects[nextIndex].t - elapsed < 2400 / V do
			local obj = objects[nextIndex]
			nextIndex += 1
			if obj.t - elapsed > -0.5 then
				live[obj.id] = {
					obj = obj,
					model = spawnObject(folder, obj),
					done = false,
					spin = Vector3.new(math.random() - 0.5, math.random() - 0.5, math.random() - 0.5) * 2,
				}
			end
		end

		for id, entry in live do
			local obj = entry.obj
			local z = -(obj.t - elapsed) * V
			local objPos = LANE + Vector3.new(obj.x, obj.y, z)
			if not entry.done then
				local shipPos = shipCF.Position
				if obj.k == "h" then
					if not announced["h" .. id] then
						announced["h" .. id] = true
						ui.bigText("🕳 ЧЁРНАЯ ДЫРА!")
					end
					entry.model:PivotTo(CFrame.new(objPos) * CFrame.Angles(0, elapsed * 0.7, 0))
					local d = (objPos - shipPos).Magnitude
					entry.minDist = math.min(entry.minDist or math.huge, d)
					if not entry.hit and d < BH.horizon + SHIP_RADIUS * 0.6 then
						entry.hit = true
						Remotes.FlightReport:FireServer("hit", id)
						shake = 2.5
						ui.flightFlash(Color3.fromRGB(140, 60, 255))
						Sounds.play("Hit", 0.9, 0.6)
						VFX.impactFrame(0.18)
						VFX.speedLines(0.9, Color3.fromRGB(190, 120, 255), 50)
						VFX.blurPulse(14, 0.6)
						pos = Vector2.new(obj.x, obj.y) + Vector2.new(math.random() - 0.5, math.random() - 0.5) * 30
					elseif not entry.hit and not entry.slung and z > BH.pullRadius and entry.minDist < BH.pullRadius then
						entry.slung = true
						Remotes.FlightReport:FireServer("sling", id)
						ui.flightFlash(Color3.fromRGB(255, 220, 80))
						VFX.speedLines(1.2, Color3.fromRGB(255, 235, 170), 40)
						VFX.starBurst(shipPos + Vector3.new(0, 0, -8), Color3.fromRGB(255, 210, 90), 9, 0.4)
						loot += plan.crystalValue * BH.slingReward
						ui.flightLoot(loot)
					end
					if z > 120 then
						entry.done = true
						entry.model:Destroy()
					end
				elseif obj.k == "m" then
					-- летит быстрее и наискосок, но мимо корабля проходит ровно во время obj.t
					local ahead = obj.t - elapsed
					local mz = -ahead * V * FM.speedMult
					local mpos = LANE + Vector3.new(obj.x + (obj.dir or 1) * ahead * 30, obj.y + ahead * 14, mz)
					entry.model:PivotTo(CFrame.lookAt(mpos, mpos + Vector3.new(-(obj.dir or 1) * 30, -14, V * FM.speedMult)))
					local radius = 1.8 * obj.s + SHIP_RADIUS
					if math.abs(mz) < radius + 2 and (Vector2.new(obj.x, obj.y) - pos).Magnitude < radius then
						entry.done = true
						Remotes.FlightReport:FireServer("hit", id)
						explodeAt(mpos, Color3.fromRGB(255, 120, 40))
						VFX.starBurst(mpos, Color3.fromRGB(255, 140, 50), 6, 0.3)
						entry.model:Destroy()
						shake = 1.2
						ui.flightFlash(Color3.fromRGB(255, 90, 40))
						Sounds.play("Hit", 0.6, 1.2)
					elseif mz > 40 then
						entry.done = true
						entry.model:Destroy()
					end
				elseif obj.k == "a" then
					entry.model:PivotTo(CFrame.new(objPos) * CFrame.Angles(elapsed * entry.spin.X, elapsed * entry.spin.Y, elapsed * entry.spin.Z))
					local radius = 2.7 * obj.s + SHIP_RADIUS
					if math.abs(z) < radius and (Vector2.new(obj.x, obj.y) - pos).Magnitude < radius then
						entry.done = true
						Remotes.FlightReport:FireServer("hit", id)
						explodeAt(objPos, Color3.fromRGB(255, 140, 60))
						entry.model:Destroy()
						shake = 1.6
						ui.flightFlash(Color3.fromRGB(255, 60, 60))
						Sounds.play("Hit", 0.7)
					end
				else
					local dist = (objPos - shipPos).Magnitude
					if dist < magnet * 2.2 and z > -magnet * 3 then
						-- магнит подтягивает
						local pull = math.clamp(1 - dist / (magnet * 2.2), 0, 1)
						objPos = objPos:Lerp(shipPos, pull * 0.6)
					end
					entry.model:PivotTo(CFrame.new(objPos) * CFrame.Angles(0, elapsed * 3, 0))
					if (objPos - shipPos).Magnitude < magnet then
						entry.done = true
						Remotes.FlightReport:FireServer("collect", id)
						entry.model:Destroy()
						if obj.k == "k" then
							ui.flightFlash(Color3.fromRGB(90, 255, 120))
						else
							local value = plan.crystalValue * (obj.k == "b" and Config.Flight.bigCrystalValue or 1)
							loot += value
							ui.flightLoot(loot)
							Sounds.play("Crystal", 0.35, 1 + math.random() * 0.3)
						end
					end
				end
				if z > 40 and not entry.done and obj.k ~= "h" and obj.k ~= "m" then
					entry.done = true
					entry.model:Destroy()
				end
			end
			if entry.done then
				live[id] = nil
			end
		end

		ui.flightProgress(progress)
	end
	ui.flightHint(false)
end

---------------------------------------------------------------- запуск и окончание
function Flight.start(plan)
	if current then
		return
	end
	local folder = Instance.new("Folder")
	folder.Name = "FlightLocal"
	folder.Parent = Workspace
	current = {
		plan = plan,
		folder = folder,
		ended = false,
		startTime = os.clock() + plan.cutscene,
	}
	Combat.setFlight(true)
	ui.setFlightMode(true, plan)
	task.spawn(function()
		local ok, err = pcall(function()
			if plan.from == 1 then
				cutsceneEarth(plan, folder)
			else
				cutsceneTakeoff(plan, folder)
			end
			if current and not current.ended then
				runLane(plan, folder)
			end
		end)
		if not ok then
			warn("[Flight]", err)
		end
	end)
end

function Flight.finish(result)
	if not current then
		return
	end
	local state = current
	state.ended = true
	local nextPlanet = Config.Planets[result.planet]
	if result.success then
		ui.flightResult(("Добро пожаловать на %s! +%d 💎"):format(nextPlanet.name, result.loot), true)
	else
		ui.flightResult(("💥 Корабль разбит! Спасено +%d 💎. Подлатай корабль и попробуй снова"):format(result.loot), false)
	end
	ui.fade(1, 0.6)
	task.wait(1.6) -- сервер за это время ставит персонажа на планету
	state.folder:Destroy()
	local cam = camera()
	cam.CameraType = Enum.CameraType.Custom
	cam.FieldOfView = 70
	local character = player.Character
	local humanoid = character and character:FindFirstChildOfClass("Humanoid")
	if humanoid then
		cam.CameraSubject = humanoid
	end
	Environment.applyPlanet(result.planet, true)
	ui.setFlightMode(false)
	Combat.setFlight(false)
	ui.fade(0, 0.8)
	current = nil
	-- вернуть бластер в руку
	task.delay(0.5, function()
		local backpack = player:FindFirstChild("Backpack")
		local tool = backpack and backpack:FindFirstChildWhichIsA("Tool")
		if tool and humanoid then
			humanoid:EquipTool(tool)
		end
	end)
end

function Flight.isActive(): boolean
	return current ~= nil
end

function Flight.init(uiModule)
	ui = uiModule
	Remotes.FlightStart.OnClientEvent:Connect(Flight.start)
	Remotes.FlightEnded.OnClientEvent:Connect(function(result)
		task.spawn(Flight.finish, result)
	end)
	Remotes.Durability.OnClientEvent:Connect(function(value: number, max: number, delta: number)
		if current then
			ui.flightDurability(value, max)
			if delta > 0 then
				ui.flightFlash(Color3.fromRGB(90, 255, 120))
			end
		end
	end)
end

return Flight
