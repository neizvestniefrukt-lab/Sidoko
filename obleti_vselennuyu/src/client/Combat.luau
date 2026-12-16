-- Стрельба по пришельцам: клик/тап (бластер в руке), автонаводка, лучи и эффект исчезновения.

local Debris = game:GetService("Debris")
local Players = game:GetService("Players")
local StarterGui = game:GetService("StarterGui")
local TweenService = game:GetService("TweenService")
local UserInputService = game:GetService("UserInputService")
local Workspace = game:GetService("Workspace")

local Shared = game:GetService("ReplicatedStorage"):WaitForChild("Shared")
local Config = require(Shared.Config)
local Formulas = require(Shared.Formulas)
local Remotes = require(Shared.Remotes)

local Sounds = require(script.Parent.Sounds)
local VFX = require(script.Parent.VFX)

local Combat = {}

local player = Players.LocalPlayer
local getState: () -> any = function()
	return nil
end
local holding = false
local lastShot = 0
local lastPointer: { pos: Vector2, viewport: boolean }? = nil
local inFlight = false
local charge = 0
local ultimateBusy = false
local onCharge: (number) -> () = function() end

---------------------------------------------------------------- эффекты
local function beam(from: Vector3, to: Vector3, color: Color3)
	local dist = (to - from).Magnitude
	if dist < 0.1 then
		return
	end
	local p = Instance.new("Part")
	p.Anchored = true
	p.CanCollide = false
	p.CanQuery = false
	p.CanTouch = false
	p.CastShadow = false
	p.Material = Enum.Material.Neon
	p.Color = color
	p.Size = Vector3.new(0.3, 0.3, dist)
	p.CFrame = CFrame.lookAt((from + to) / 2, to)
	p.Parent = Workspace
	TweenService:Create(p, TweenInfo.new(0.18), { Transparency = 1, Size = Vector3.new(0.05, 0.05, dist) }):Play()
	Debris:AddItem(p, 0.2)

	local spark = Instance.new("Part")
	spark.Shape = Enum.PartType.Ball
	spark.Anchored = true
	spark.CanCollide = false
	spark.CanQuery = false
	spark.Material = Enum.Material.Neon
	spark.Color = color
	spark.Size = Vector3.one * 0.8
	spark.Position = to
	spark.Parent = Workspace
	TweenService:Create(spark, TweenInfo.new(0.15), { Transparency = 1, Size = Vector3.one * 2 }):Play()
	Debris:AddItem(spark, 0.2)
	VFX.hit(to, color)
end
Combat.beam = beam

local function floatingText(pos: Vector3, text: string, color: Color3)
	local anchor = Instance.new("Part")
	anchor.Anchored = true
	anchor.CanCollide = false
	anchor.CanQuery = false
	anchor.Transparency = 1
	anchor.Size = Vector3.one * 0.2
	anchor.Position = pos
	anchor.Parent = Workspace
	local gui = Instance.new("BillboardGui")
	gui.Size = UDim2.fromOffset(140, 44)
	gui.AlwaysOnTop = true
	gui.Parent = anchor
	local label = Instance.new("TextLabel")
	label.Size = UDim2.fromScale(1, 1)
	label.BackgroundTransparency = 1
	label.Font = Enum.Font.FredokaOne
	label.TextScaled = true
	label.Text = text
	label.TextColor3 = color
	label.TextStrokeTransparency = 0.2
	label.Parent = gui
	TweenService:Create(anchor, TweenInfo.new(1.1, Enum.EasingStyle.Quad, Enum.EasingDirection.Out), { Position = pos + Vector3.new(0, 6, 0) }):Play()
	TweenService:Create(label, TweenInfo.new(1.1), { TextTransparency = 1, TextStrokeTransparency = 1 }):Play()
	Debris:AddItem(anchor, 1.2)
end
Combat.floatingText = floatingText

-- Пришелец исчезает: вспышка, звёздочки, без всякой крови
local function poof(pos: Vector3, color: Color3, big: boolean)
	local size = big and 9 or 5
	local ball = Instance.new("Part")
	ball.Shape = Enum.PartType.Ball
	ball.Anchored = true
	ball.CanCollide = false
	ball.CanQuery = false
	ball.Material = Enum.Material.Neon
	ball.Color = color
	ball.Size = Vector3.one * 1
	ball.Position = pos
	ball.Parent = Workspace
	TweenService:Create(ball, TweenInfo.new(0.3, Enum.EasingStyle.Quad, Enum.EasingDirection.Out), {
		Size = Vector3.one * size,
		Transparency = 1,
	}):Play()
	local att = Instance.new("Attachment")
	att.Parent = ball
	local stars = Instance.new("ParticleEmitter")
	stars.Enabled = false
	stars.Texture = "rbxasset://textures/particles/sparkles_main.dds"
	stars.Lifetime = NumberRange.new(0.4, 0.8)
	stars.Speed = NumberRange.new(10, 24)
	stars.SpreadAngle = Vector2.new(180, 180)
	stars.LightEmission = 1
	stars.Size = NumberSequence.new(big and 1.6 or 1, 0)
	stars.Color = ColorSequence.new(color, Color3.new(1, 1, 1))
	stars.Drag = 4
	stars.Parent = att
	stars:Emit(big and 40 or 18)
	Debris:AddItem(ball, 1)
end
Combat.poof = poof

---------------------------------------------------------------- прицеливание
local function rootPart(): BasePart?
	local character = player.Character
	return character and character:FindFirstChild("HumanoidRootPart") :: BasePart?
end

local function alienModelFrom(inst: Instance?): Model?
	while inst and inst ~= Workspace do
		if inst:IsA("Model") and inst:GetAttribute("AlienId") then
			return inst
		end
		inst = inst.Parent
	end
	return nil
end

local function findTarget(): Model?
	local camera = Workspace.CurrentCamera
	local aliensFolder = Workspace:FindFirstChild("Aliens")
	if not aliensFolder then
		return nil
	end
	-- 1) пришелец под курсором / пальцем
	if lastPointer then
		local ray = lastPointer.viewport and camera:ViewportPointToRay(lastPointer.pos.X, lastPointer.pos.Y)
			or camera:ScreenPointToRay(lastPointer.pos.X, lastPointer.pos.Y)
		local params = RaycastParams.new()
		params.FilterType = Enum.RaycastFilterType.Include
		params.FilterDescendantsInstances = { aliensFolder }
		local hit = Workspace:Raycast(ray.Origin, ray.Direction * 500, params)
		local model = hit and alienModelFrom(hit.Instance)
		if model then
			return model
		end
	end
	-- 2) автонаводка: ближайший пришелец, лучше тот, что виден на экране
	local root = rootPart()
	if not root then
		return nil
	end
	local best, bestScore = nil, math.huge
	for _, model in aliensFolder:GetChildren() do
		if model:IsA("Model") and model:GetAttribute("AlienId") then
			local pos = model:GetPivot().Position
			local dist = (pos - root.Position).Magnitude
			if dist <= Config.Weapon.range then
				local _, onScreen = camera:WorldToViewportPoint(pos)
				local mine = model:GetAttribute("Owner") == player.UserId
				local score = dist - (onScreen and 40 or 0) - (mine and 30 or 0)
				if score < bestScore then
					best, bestScore = model, score
				end
			end
		end
	end
	return best
end

local function muzzle(): Vector3?
	local character = player.Character
	local tool = character and character:FindFirstChildWhichIsA("Tool")
	local handle = tool and tool:FindFirstChild("Handle")
	if handle and handle:IsA("BasePart") then
		return (handle.CFrame * CFrame.new(0, 0.1, -handle.Size.Z / 2)).Position
	end
	local root = rootPart()
	return root and root.Position + Vector3.new(0, 1.5, 0) or nil
end

local function fireOnce()
	if inFlight then
		return
	end
	local state = getState()
	local rateLevel = state and state.weapon and state.weapon.rate or 1
	local now = os.clock()
	if now - lastShot < Formulas.cooldown(rateLevel) then
		return
	end
	local target = findTarget()
	if not target then
		return
	end
	local from = muzzle()
	if not from then
		return
	end
	lastShot = now
	beam(from, target:GetPivot().Position, Config.Weapon.beamColor)
	Sounds.play("Laser", 0.4, 0.9 + math.random() * 0.2)
	Remotes.Fire:FireServer(target)
end

local function startHolding()
	if holding then
		return
	end
	holding = true
	task.spawn(function()
		while holding do
			fireOnce()
			task.wait(0.05)
		end
	end)
end

---------------------------------------------------------------- суперудар
local function tryUltimate()
	if inFlight or ultimateBusy or charge < 1 then
		return
	end
	local character = player.Character
	if not character or not character:FindFirstChild("HumanoidRootPart") then
		return
	end
	ultimateBusy = true
	holding = false
	Remotes.Ultimate:FireServer()
	task.delay(Config.Ultimate.windup + 1.2, function()
		ultimateBusy = false
	end)
end
Combat.tryUltimate = tryUltimate

function Combat.getCharge(): number
	return charge
end

function Combat.onCharge(fn: (number) -> ())
	onCharge = fn
end

---------------------------------------------------------------- бластер
local function hookTool(tool: Tool)
	tool.Activated:Connect(startHolding)
	tool.Deactivated:Connect(function()
		holding = false
	end)
	tool.Unequipped:Connect(function()
		holding = false
		-- бластер всегда в руке (рюкзак спрятан)
		task.delay(0.3, function()
			local character = player.Character
			local humanoid = character and character:FindFirstChildOfClass("Humanoid")
			if humanoid and tool.Parent == player:FindFirstChild("Backpack") and not inFlight then
				humanoid:EquipTool(tool)
			end
		end)
	end)
end

function Combat.setFlight(on: boolean)
	inFlight = on
	holding = false
end

function Combat.init(stateGetter: () -> any)
	getState = stateGetter
	pcall(function()
		StarterGui:SetCoreGuiEnabled(Enum.CoreGuiType.Backpack, false)
	end)

	local function watchContainer(container: Instance)
		container.ChildAdded:Connect(function(child)
			if child:IsA("Tool") and not child:GetAttribute("Hooked") then
				child:SetAttribute("Hooked", true)
				hookTool(child)
			end
		end)
		for _, child in container:GetChildren() do
			if child:IsA("Tool") and not child:GetAttribute("Hooked") then
				child:SetAttribute("Hooked", true)
				hookTool(child)
			end
		end
	end
	player.CharacterAdded:Connect(watchContainer)
	if player.Character then
		watchContainer(player.Character)
	end
	watchContainer(player:WaitForChild("Backpack"))
	player.ChildAdded:Connect(function(child)
		if child:IsA("Backpack") then
			watchContainer(child)
		end
	end)

	-- где был курсор/палец при выстреле
	UserInputService.InputBegan:Connect(function(input)
		if input.UserInputType == Enum.UserInputType.Touch then
			lastPointer = { pos = Vector2.new(input.Position.X, input.Position.Y), viewport = false }
		elseif input.UserInputType == Enum.UserInputType.MouseButton1 then
			lastPointer = { pos = UserInputService:GetMouseLocation(), viewport = true }
		end
	end)
	UserInputService.InputChanged:Connect(function(input)
		if input.UserInputType == Enum.UserInputType.MouseMovement then
			lastPointer = { pos = UserInputService:GetMouseLocation(), viewport = true }
		elseif input.UserInputType == Enum.UserInputType.Touch then
			lastPointer = { pos = Vector2.new(input.Position.X, input.Position.Y), viewport = false }
		end
	end)
	-- F или правый триггер геймпада тоже стреляют
	UserInputService.InputBegan:Connect(function(input, processed)
		if processed then
			return
		end
		if input.KeyCode == Enum.KeyCode.F or input.KeyCode == Enum.KeyCode.ButtonR2 then
			lastPointer = nil
			startHolding()
		end
	end)
	UserInputService.InputEnded:Connect(function(input)
		if input.KeyCode == Enum.KeyCode.F or input.KeyCode == Enum.KeyCode.ButtonR2 then
			holding = false
		end
	end)

	-- Q или Y на геймпаде: суперудар
	UserInputService.InputBegan:Connect(function(input, processed)
		if processed then
			return
		end
		if input.KeyCode == Enum.KeyCode.Q or input.KeyCode == Enum.KeyCode.ButtonY then
			tryUltimate()
		end
	end)
	Remotes.Charge.OnClientEvent:Connect(function(value: number)
		local wasFull = charge >= 1
		charge = value
		if value >= 1 and not wasFull then
			VFX.flash(Config.Ultimate.color, 0.4, 0.7)
			Sounds.play("Upgrade", 0.5, 1.3)
		end
		onCharge(value)
	end)
	Remotes.UltimateFX.OnClientEvent:Connect(function(userId: number, center: Vector3, look: Vector3)
		local U = Config.Ultimate
		local caster = Players:GetPlayerByUserId(userId)
		local character = caster and caster.Character
		if character then
			VFX.ultimateWindup(character, U.color, U.color2, U.windup)
		end
		if userId == player.UserId and character and not inFlight then
			VFX.ultimateCinematic(character, U.color, U.windup)
		end
		Sounds.play("Launch", 0.5, 1.6)
		task.delay(U.windup, function()
			VFX.ultimateBurst(center, look, U.color, U.color2, U.radius)
			Sounds.play("Hit", 0.9, 0.7)
			local root = player.Character and player.Character:FindFirstChild("HumanoidRootPart") :: BasePart?
			if userId ~= player.UserId and root and (root.CFrame.Position - center).Magnitude < U.radius * 1.5 then
				VFX.shake(1)
			end
		end)
	end)

	Remotes.Beam.OnClientEvent:Connect(function(shooterId: number, from: Vector3, to: Vector3, color: Color3)
		if shooterId == player.UserId then
			return -- свой луч уже нарисован сразу
		end
		beam(from, to, color)
	end)
	Remotes.AlienDied.OnClientEvent:Connect(function(pos: Vector3, color: Color3, killerId: number, credited: number, big: boolean)
		poof(pos, color, big)
		VFX.vanish(pos, color, big, killerId == player.UserId)
		if killerId == player.UserId and credited > 0 then
			floatingText(pos, "+" .. credited .. " 💎", Color3.fromRGB(120, 230, 255))
			Sounds.play("AlienPop", 0.5)
		end
	end)
end

-- Для мобильной кнопки «Огонь»
Combat.fireButtonDown = function()
	lastPointer = nil
	startHolding()
end
Combat.fireButtonUp = function()
	holding = false
end

return Combat
