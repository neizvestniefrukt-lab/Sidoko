-- Весь интерфейс строится кодом: верхняя панель, прочность, ангар, оружие, магазин, коды,
-- кнопка взлёта, экран полёта, уведомления. Работает на ПК, телефоне и планшете.

local MarketplaceService = game:GetService("MarketplaceService")
local Players = game:GetService("Players")
local RunService = game:GetService("RunService")
local TweenService = game:GetService("TweenService")
local UserInputService = game:GetService("UserInputService")
local Workspace = game:GetService("Workspace")

local Shared = game:GetService("ReplicatedStorage"):WaitForChild("Shared")
local Config = require(Shared.Config)
local Formulas = require(Shared.Formulas)
local Remotes = require(Shared.Remotes)

local Sounds = require(script.Parent.Sounds)

local UI = {}

local player = Players.LocalPlayer
local FONT = Enum.Font.FredokaOne
local C = {
	panel = Color3.fromRGB(22, 26, 44),
	panel2 = Color3.fromRGB(34, 40, 66),
	text = Color3.fromRGB(240, 244, 255),
	dim = Color3.fromRGB(160, 170, 200),
	crystal = Color3.fromRGB(110, 225, 255),
	good = Color3.fromRGB(90, 220, 120),
	warn = Color3.fromRGB(255, 190, 60),
	bad = Color3.fromRGB(255, 80, 80),
	accent = Color3.fromRGB(255, 140, 40),
	blue = Color3.fromRGB(70, 130, 255),
	purple = Color3.fromRGB(150, 90, 255),
}

local state: any = nil
local stateTime = 0
local gui: ScreenGui
local refs: { [string]: any } = {}
local openPanel: Frame? = nil
local inFlight = false
local rebirthArmed = 0

---------------------------------------------------------------- конструктор
local function new(className: string, props: { [string]: any }?, children: { Instance }?): any
	local inst = Instance.new(className)
	if className == "TextLabel" or className == "TextButton" or className == "TextBox" then
		local t = inst :: TextLabel
		t.Font = FONT
		t.TextColor3 = C.text
		t.BackgroundTransparency = 1
		t.TextScaled = true
		t.BorderSizePixel = 0
	elseif className == "Frame" or className == "ImageButton" then
		(inst :: Frame).BorderSizePixel = 0
	end
	if props then
		for k, v in props do
			if k ~= "Parent" then
				(inst :: any)[k] = v
			end
		end
	end
	if children then
		for _, child in children do
			child.Parent = inst
		end
	end
	if props and props.Parent then
		inst.Parent = props.Parent
	end
	return inst
end

local function corner(radius: number?)
	return new("UICorner", { CornerRadius = UDim.new(0, radius or 12) })
end

local function stroke(color: Color3?, thickness: number?)
	return new("UIStroke", { Color = color or Color3.fromRGB(80, 90, 140), Thickness = thickness or 2, ApplyStrokeMode = Enum.ApplyStrokeMode.Border })
end

local function textStroke()
	return new("UIStroke", { Color = Color3.new(0, 0, 0), Thickness = 2, Transparency = 0.3 })
end

local function padding(px: number)
	return new("UIPadding", {
		PaddingTop = UDim.new(0, px),
		PaddingBottom = UDim.new(0, px),
		PaddingLeft = UDim.new(0, px),
		PaddingRight = UDim.new(0, px),
	})
end

local function button(props, color: Color3, onClick: () -> ())
	local b = new("TextButton", props, { corner(10), stroke(color:Lerp(Color3.new(0, 0, 0), 0.4), 2), textStroke() })
	b.BackgroundTransparency = 0
	b.BackgroundColor3 = color
	b.AutoButtonColor = true
	b.MouseButton1Click:Connect(function()
		local scale = b:FindFirstChildOfClass("UIScale") or new("UIScale", { Parent = b })
		scale.Scale = 0.92
		TweenService:Create(scale, TweenInfo.new(0.15, Enum.EasingStyle.Back), { Scale = 1 }):Play()
		onClick()
	end)
	return b
end

local function bar(parent: Instance, props, color: Color3)
	local back = new("Frame", props, { corner(8), stroke(Color3.fromRGB(10, 12, 20), 2) })
	back.BackgroundColor3 = Color3.fromRGB(15, 18, 30)
	back.Parent = parent
	local fill = new("Frame", { Name = "Fill", Size = UDim2.fromScale(1, 1), BackgroundColor3 = color, Parent = back }, { corner(8) })
	local label = new("TextLabel", {
		Name = "Label",
		Size = UDim2.new(1, -10, 1, -4),
		Position = UDim2.fromOffset(5, 2),
		ZIndex = 3,
		Parent = back,
	}, { textStroke() })
	return back, fill, label
end

---------------------------------------------------------------- уведомления и эффекты
function UI.notify(text: string, kind: string?)
	local color = kind == "success" and C.good or kind == "warn" and C.warn or kind == "error" and C.bad or C.blue
	local toast = new("Frame", {
		Size = UDim2.new(1, 0, 0, 40),
		BackgroundColor3 = C.panel,
		BackgroundTransparency = 0.1,
		Parent = refs.toasts,
	}, {
		corner(10),
		stroke(color, 2),
		new("TextLabel", { Size = UDim2.new(1, -20, 1, -10), Position = UDim2.fromOffset(10, 5), Text = text }),
	})
	toast.LayoutOrder = -math.floor(os.clock() * 100)
	task.delay(3.5, function()
		TweenService:Create(toast, TweenInfo.new(0.3), { BackgroundTransparency = 1 }):Play()
		for _, d in toast:GetDescendants() do
			if d:IsA("TextLabel") then
				TweenService:Create(d, TweenInfo.new(0.3), { TextTransparency = 1 }):Play()
			elseif d:IsA("UIStroke") then
				TweenService:Create(d, TweenInfo.new(0.3), { Transparency = 1 }):Play()
			end
		end
		task.wait(0.35)
		toast:Destroy()
	end)
	local children = refs.toasts:GetChildren()
	local frames = {}
	for _, c in children do
		if c:IsA("Frame") then
			table.insert(frames, c)
		end
	end
	if #frames > 4 then
		table.sort(frames, function(a, b)
			return a.LayoutOrder > b.LayoutOrder
		end)
		frames[1]:Destroy()
	end
end

function UI.bigText(text: string)
	local label = refs.bigText
	label.Text = text
	label.TextTransparency = 0
	local scale = label:FindFirstChildOfClass("UIScale")
	scale.Scale = 1.6
	TweenService:Create(scale, TweenInfo.new(0.35, Enum.EasingStyle.Back), { Scale = 1 }):Play()
	task.delay(0.8, function()
		if label.Text == text then
			TweenService:Create(label, TweenInfo.new(0.2), { TextTransparency = 1 }):Play()
		end
	end)
end

function UI.fade(alpha: number, time: number)
	TweenService:Create(refs.fade, TweenInfo.new(time), { BackgroundTransparency = 1 - alpha }):Play()
end

---------------------------------------------------------------- панели
local function closePanels()
	if openPanel then
		openPanel.Visible = false
		openPanel = nil
	end
end

local function togglePanel(panel: Frame)
	if openPanel == panel then
		closePanels()
		return
	end
	closePanels()
	panel.Visible = true
	openPanel = panel
	local scale = panel:FindFirstChildOfClass("UIScale")
	if scale then
		scale.Scale = 0.85
		TweenService:Create(scale, TweenInfo.new(0.2, Enum.EasingStyle.Back), { Scale = 1 }):Play()
	end
end

local function makePanel(title: string, color: Color3): (Frame, Frame)
	local panel = new("Frame", {
		Name = title,
		AnchorPoint = Vector2.new(0.5, 0.5),
		Position = UDim2.fromScale(0.5, 0.5),
		Size = UDim2.fromOffset(560, 430),
		BackgroundColor3 = C.panel,
		BackgroundTransparency = 0.04,
		Visible = false,
		ZIndex = 10,
		Parent = gui,
	}, { corner(18), stroke(color, 3), new("UIScale") })
	new("TextLabel", {
		Size = UDim2.new(1, -80, 0, 44),
		Position = UDim2.fromOffset(20, 10),
		Text = title,
		TextXAlignment = Enum.TextXAlignment.Left,
		TextColor3 = color,
		ZIndex = 11,
		Parent = panel,
	}, { textStroke() })
	button({
		Size = UDim2.fromOffset(44, 44),
		Position = UDim2.new(1, -54, 0, 10),
		Text = "✕",
		ZIndex = 11,
		Parent = panel,
	}, C.bad, closePanels)
	local list = new("ScrollingFrame", {
		Size = UDim2.new(1, -24, 1, -72),
		Position = UDim2.fromOffset(12, 62),
		BackgroundTransparency = 1,
		BorderSizePixel = 0,
		ScrollBarThickness = 6,
		CanvasSize = UDim2.new(),
		AutomaticCanvasSize = Enum.AutomaticSize.Y,
		ZIndex = 11,
		Parent = panel,
	}, { new("UIListLayout", { Padding = UDim.new(0, 8), SortOrder = Enum.SortOrder.LayoutOrder }) })
	return panel, list
end

-- Строка в панели: иконка, название, описание, кнопка справа
local function makeRow(list: Frame, order: number, onClick: () -> ())
	local row = new("Frame", {
		Size = UDim2.new(1, -8, 0, 78),
		BackgroundColor3 = C.panel2,
		LayoutOrder = order,
		ZIndex = 12,
		Parent = list,
	}, { corner(12) })
	local title = new("TextLabel", {
		Name = "Title",
		Size = UDim2.new(0.62, 0, 0, 30),
		Position = UDim2.fromOffset(12, 6),
		TextXAlignment = Enum.TextXAlignment.Left,
		ZIndex = 13,
		Parent = row,
	})
	local info = new("TextLabel", {
		Name = "Info",
		Size = UDim2.new(0.62, 0, 0, 22),
		Position = UDim2.fromOffset(12, 38),
		TextXAlignment = Enum.TextXAlignment.Left,
		TextColor3 = C.dim,
		ZIndex = 13,
		Parent = row,
	})
	local btn = button({
		Name = "Buy",
		AnchorPoint = Vector2.new(1, 0.5),
		Position = UDim2.new(1, -10, 0.5, 0),
		Size = UDim2.new(0.34, 0, 0, 56),
		ZIndex = 13,
		Parent = row,
	}, C.good, onClick)
	return { row = row, title = title, info = info, button = btn }
end

local function setButton(btn: TextButton, text: string, enabled: boolean, color: Color3?)
	btn.Text = text
	btn.Active = enabled
	btn.AutoButtonColor = enabled
	btn.BackgroundColor3 = enabled and (color or C.good) or Color3.fromRGB(70, 74, 92)
end

---------------------------------------------------------------- постройка экрана
local function buildHud()
	gui = new("ScreenGui", {
		Name = "ObletiHUD",
		ResetOnSpawn = false,
		IgnoreGuiInset = true,
		ZIndexBehavior = Enum.ZIndexBehavior.Sibling,
		Parent = player:WaitForChild("PlayerGui"),
	})
	local uiScale = new("UIScale", { Parent = gui })
	local function rescale()
		local size = Workspace.CurrentCamera.ViewportSize
		uiScale.Scale = math.clamp(math.min(size.X / 1280, size.Y / 760), 0.55, 1.15)
	end
	rescale()
	Workspace.CurrentCamera:GetPropertyChangedSignal("ViewportSize"):Connect(rescale)

	-- верхняя левая панель
	local stats = new("Frame", {
		Name = "Stats",
		Position = UDim2.fromOffset(16, 64),
		Size = UDim2.fromOffset(250, 128),
		BackgroundColor3 = C.panel,
		BackgroundTransparency = 0.15,
		Parent = gui,
	}, { corner(14), stroke(), padding(10), new("UIListLayout", { Padding = UDim.new(0, 2) }) })
	refs.stats = stats
	refs.crystals = new("TextLabel", { Size = UDim2.new(1, 0, 0, 44), Text = "💎 0", TextColor3 = C.crystal, TextXAlignment = Enum.TextXAlignment.Left, Parent = stats }, { textStroke() })
	refs.planet = new("TextLabel", { Size = UDim2.new(1, 0, 0, 30), Text = "🪐 Земля", TextXAlignment = Enum.TextXAlignment.Left, Parent = stats }, { textStroke() })
	refs.galaxy = new("TextLabel", { Size = UDim2.new(1, 0, 0, 24), Text = "🌌 Галактика 1", TextColor3 = C.dim, TextXAlignment = Enum.TextXAlignment.Left, Parent = stats })

	-- прочность и ремонт по центру сверху
	local top = new("Frame", {
		Name = "Ship",
		AnchorPoint = Vector2.new(0.5, 0),
		Position = UDim2.new(0.5, 0, 0, 12),
		Size = UDim2.fromOffset(420, 74),
		BackgroundTransparency = 1,
		Parent = gui,
	})
	refs.top = top
	local _, durFill, durLabel = bar(top, { Size = UDim2.new(1, 0, 0, 34) }, C.good)
	refs.durFill, refs.durLabel = durFill, durLabel
	refs.rate = new("TextLabel", {
		Position = UDim2.fromOffset(0, 38),
		Size = UDim2.new(1, 0, 0, 28),
		Text = "",
		Parent = top,
	}, { textStroke() })

	-- уведомления
	refs.toasts = new("Frame", {
		AnchorPoint = Vector2.new(0.5, 0),
		Position = UDim2.new(0.5, 0, 0, 96),
		Size = UDim2.fromOffset(520, 220),
		BackgroundTransparency = 1,
		Parent = gui,
	}, { new("UIListLayout", { Padding = UDim.new(0, 6), SortOrder = Enum.SortOrder.LayoutOrder, HorizontalAlignment = Enum.HorizontalAlignment.Center }) })

	-- кнопки справа
	local side = new("Frame", {
		Name = "Side",
		AnchorPoint = Vector2.new(1, 0.5),
		Position = UDim2.new(1, -14, 0.45, 0),
		Size = UDim2.fromOffset(150, 330),
		BackgroundTransparency = 1,
		Parent = gui,
	}, { new("UIListLayout", { Padding = UDim.new(0, 8), SortOrder = Enum.SortOrder.LayoutOrder }) })
	refs.side = side

	-- кнопки внизу: прогресс улучшения и взлёт
	local bottom = new("Frame", {
		Name = "Bottom",
		AnchorPoint = Vector2.new(0.5, 1),
		Position = UDim2.new(0.5, 0, 1, -18),
		Size = UDim2.fromOffset(460, 150),
		BackgroundTransparency = 1,
		Parent = gui,
	})
	refs.bottom = bottom
	local job = new("Frame", {
		Name = "Job",
		Size = UDim2.new(1, 0, 0, 70),
		BackgroundColor3 = C.panel,
		BackgroundTransparency = 0.15,
		Visible = false,
		Parent = bottom,
	}, { corner(12), stroke(C.warn, 2) })
	refs.job = job
	refs.jobTitle = new("TextLabel", { Position = UDim2.fromOffset(10, 4), Size = UDim2.new(0.66, -10, 0, 26), TextXAlignment = Enum.TextXAlignment.Left, Parent = job }, { textStroke() })
	local _, jobFill, jobLabel = bar(job, { Position = UDim2.fromOffset(10, 34), Size = UDim2.new(0.66, -10, 0, 28) }, C.warn)
	refs.jobFill, refs.jobLabel = jobFill, jobLabel
	refs.skip = button({
		AnchorPoint = Vector2.new(1, 0.5),
		Position = UDim2.new(1, -8, 0.5, 0),
		Size = UDim2.new(0.32, 0, 0, 54),
		Text = "⚡ Сразу",
		Visible = Config.Products.FinishUpgrade.id ~= 0,
		Parent = job,
	}, C.purple, function()
		MarketplaceService:PromptProductPurchase(player, Config.Products.FinishUpgrade.id)
	end)
	refs.launch = button({
		Name = "Launch",
		AnchorPoint = Vector2.new(0.5, 1),
		Position = UDim2.new(0.5, 0, 1, 0),
		Size = UDim2.new(1, 0, 0, 68),
		Text = "🚀 ВЗЛЁТ",
		Parent = bottom,
	}, C.accent, function()
		if not state then
			return
		end
		if state.planet >= #Config.Planets then
			if os.clock() - rebirthArmed < 4 then
				Remotes.Rebirth:FireServer()
				rebirthArmed = 0
			else
				rebirthArmed = os.clock()
				UI.notify("Новая галактика сбросит прогресс, но доход станет больше. Нажми ещё раз, чтобы подтвердить", "warn")
			end
			return
		end
		closePanels()
		Remotes.Launch:FireServer()
	end)

	-- мобильная кнопка огня (на ПК стреляешь кликом)
	refs.fire = button({
		Name = "Fire",
		AnchorPoint = Vector2.new(1, 1),
		Position = UDim2.new(1, -24, 1, -190),
		Size = UDim2.fromOffset(110, 110),
		Text = "🔫",
		Visible = UserInputService.TouchEnabled,
		Parent = gui,
	}, C.bad, function() end)
	refs.fire:FindFirstChildOfClass("UICorner").CornerRadius = UDim.new(1, 0)

	-- суперудар: кнопка с заполнением снизу вверх
	local ult = button({
		Name = "Ultimate",
		AnchorPoint = Vector2.new(1, 1),
		Position = UDim2.new(1, -24, 1, UserInputService.TouchEnabled and -312 or -190),
		Size = UDim2.fromOffset(96, 96),
		Text = "",
		Visible = false,
		ClipsDescendants = true,
		Parent = gui,
	}, Color3.fromRGB(40, 24, 70), function()
		if refs.combat then
			refs.combat.tryUltimate()
		end
	end)
	ult:FindFirstChildOfClass("UICorner").CornerRadius = UDim.new(1, 0)
	refs.ultFill = new("Frame", {
		Name = "Fill",
		AnchorPoint = Vector2.new(0, 1),
		Position = UDim2.fromScale(0, 1),
		Size = UDim2.fromScale(1, 0),
		BackgroundColor3 = Config.Ultimate.color,
		BorderSizePixel = 0,
		ZIndex = 1,
		Parent = ult,
	})
	refs.ultLabel = new("TextLabel", {
		Size = UDim2.fromScale(1, 1),
		Text = UserInputService.TouchEnabled and "✨" or "✨\nQ",
		ZIndex = 3,
		Parent = ult,
	}, { textStroke() })
	refs.ult = ult

	-- экран полёта
	local flight = new("Frame", { Name = "Flight", Size = UDim2.fromScale(1, 1), BackgroundTransparency = 1, Visible = false, Parent = gui })
	refs.flight = flight
	local flightTop = new("Frame", {
		AnchorPoint = Vector2.new(0.5, 0),
		Position = UDim2.new(0.5, 0, 0, 14),
		Size = UDim2.fromOffset(560, 120),
		BackgroundTransparency = 1,
		Parent = flight,
	})
	refs.route = new("TextLabel", { Size = UDim2.new(1, 0, 0, 30), Text = "", Parent = flightTop }, { textStroke() })
	local _, progFill, progLabel = bar(flightTop, { Position = UDim2.fromOffset(0, 34), Size = UDim2.new(1, 0, 0, 26) }, C.blue)
	refs.progFill, refs.progLabel = progFill, progLabel
	local _, fDurFill, fDurLabel = bar(flightTop, { Position = UDim2.fromOffset(0, 66), Size = UDim2.new(1, 0, 0, 26) }, C.good)
	refs.fDurFill, refs.fDurLabel = fDurFill, fDurLabel
	refs.loot = new("TextLabel", {
		AnchorPoint = Vector2.new(0, 0),
		Position = UDim2.fromOffset(18, 64),
		Size = UDim2.fromOffset(240, 46),
		Text = "💎 0",
		TextColor3 = C.crystal,
		TextXAlignment = Enum.TextXAlignment.Left,
		Parent = flight,
	}, { textStroke() })
	refs.hint = new("TextLabel", {
		AnchorPoint = Vector2.new(0.5, 1),
		Position = UDim2.new(0.5, 0, 1, -20),
		Size = UDim2.fromOffset(700, 34),
		Text = UserInputService.TouchEnabled and "Джойстик: уворачивайся от астероидов, собирай 💎" or "WASD / стрелки: уворачивайся от астероидов, собирай 💎",
		TextColor3 = C.dim,
		Parent = flight,
	}, { textStroke() })
	refs.flash = new("Frame", { Size = UDim2.fromScale(1, 1), BackgroundColor3 = C.bad, BackgroundTransparency = 1, ZIndex = 20, Parent = flight })
	refs.result = new("TextLabel", {
		AnchorPoint = Vector2.new(0.5, 0.5),
		Position = UDim2.fromScale(0.5, 0.42),
		Size = UDim2.fromOffset(820, 90),
		Text = "",
		ZIndex = 40,
		Visible = false,
		Parent = gui,
	}, { textStroke() })

	-- большой текст по центру и затемнение
	refs.bigText = new("TextLabel", {
		AnchorPoint = Vector2.new(0.5, 0.5),
		Position = UDim2.fromScale(0.5, 0.35),
		Size = UDim2.fromOffset(600, 140),
		Text = "",
		TextTransparency = 1,
		ZIndex = 30,
		Parent = gui,
	}, { textStroke(), new("UIScale") })
	refs.fade = new("Frame", {
		Size = UDim2.fromScale(1, 1),
		BackgroundColor3 = Color3.new(0, 0, 0),
		BackgroundTransparency = 1,
		ZIndex = 35,
		Parent = gui,
	})
end

---------------------------------------------------------------- панели: ангар, оружие, магазин, коды
local hangarRows = {}
local weaponRows = {}
local turretRow
local panels: { [string]: Frame } = {}

local function buildPanels()
	local hangar, hangarList = makePanel("🔧 Ангар: улучшения корабля", C.accent)
	panels.hangar = hangar
	new("TextLabel", {
		Size = UDim2.new(1, -8, 0, 40),
		Text = "Улучшение идёт по таймеру. Пришельцы на корабле замедляют его: отстреливайся! 🔫",
		TextColor3 = C.dim,
		LayoutOrder = 0,
		ZIndex = 12,
		Parent = hangarList,
	})
	for i, def in Config.ShipUpgrades do
		hangarRows[def.key] = makeRow(hangarList, i, function()
			Remotes.StartUpgrade:FireServer(def.key)
			Sounds.play("Upgrade", 0.5)
		end)
	end

	local weapon, weaponList = makePanel("🔫 Оружие и турели", C.crystal)
	panels.weapon = weapon
	for i, def in Config.WeaponUpgrades do
		weaponRows[def.key] = makeRow(weaponList, i, function()
			Remotes.BuyWeapon:FireServer(def.key)
		end)
	end
	turretRow = makeRow(weaponList, 10, function()
		Remotes.BuyTurret:FireServer()
	end)

	local shop, shopList = makePanel("⭐ Магазин", C.warn)
	panels.shop = shop
	local order = 1
	for name, pass in Config.GamePasses do
		if pass.id ~= 0 then
			local row = makeRow(shopList, order, function()
				MarketplaceService:PromptGamePassPurchase(player, pass.id)
			end)
			row.title.Text = pass.icon .. " " .. pass.name
			row.info.Text = pass.desc
			row.button.Name = "Pass_" .. name
			setButton(row.button, "Купить", true, C.warn)
			order += 1
		end
	end
	if Config.Products.FullRepair.id ~= 0 then
		local row = makeRow(shopList, order, function()
			MarketplaceService:PromptProductPurchase(player, Config.Products.FullRepair.id)
		end)
		row.title.Text = Config.Products.FullRepair.icon .. " " .. Config.Products.FullRepair.name
		row.info.Text = "Корабль сразу как новый"
		setButton(row.button, "Купить", true, C.warn)
		order += 1
	end
	if Config.CrossPromo.placeId ~= 0 then
		local row = makeRow(shopList, order, function()
			Remotes.CrossPromo:FireServer()
		end)
		row.title.Text = "🌀 Играть в " .. Config.CrossPromo.title
		row.info.Text = ("+%d 💎 за первый переход"):format(Config.CrossPromo.reward)
		setButton(row.button, "Перейти", true, C.purple)
		order += 1
	end
	if order == 1 then
		new("TextLabel", { Size = UDim2.new(1, -8, 0, 40), Text = "Магазин скоро откроется ✨", TextColor3 = C.dim, ZIndex = 12, Parent = shopList })
	end

	local codes, codesList = makePanel("🔑 Коды", C.purple)
	panels.codes = codes
	codes.Size = UDim2.fromOffset(460, 230)
	local box = new("TextBox", {
		Size = UDim2.new(1, -8, 0, 56),
		BackgroundTransparency = 0,
		BackgroundColor3 = C.panel2,
		PlaceholderText = "Введи код",
		PlaceholderColor3 = C.dim,
		Text = "",
		ClearTextOnFocus = false,
		LayoutOrder = 1,
		ZIndex = 12,
		Parent = codesList,
	}, { corner(10), padding(8) })
	button({ Size = UDim2.new(1, -8, 0, 56), Text = "Активировать", LayoutOrder = 2, ZIndex = 12, Parent = codesList }, C.purple, function()
		local ok, result = pcall(function()
			return Remotes.RedeemCode:InvokeServer(box.Text)
		end)
		UI.notify(ok and result or "Ошибка", ok and string.find(result, "%+") and "success" or "warn")
		box.Text = ""
	end)

	-- кнопки справа
	local sideButtons = {
		{ "🔧 Ангар", C.accent, function()
			togglePanel(panels.hangar)
		end },
		{ "🔫 Оружие", C.blue, function()
			togglePanel(panels.weapon)
		end },
		{ "🎁 Награда", C.good, function()
			Remotes.ClaimDaily:FireServer()
		end },
		{ "⭐ Магазин", C.warn, function()
			togglePanel(panels.shop)
		end },
		{ "🔑 Коды", C.purple, function()
			togglePanel(panels.codes)
		end },
	}
	for i, info in sideButtons do
		local b = button({ Size = UDim2.new(1, 0, 0, 56), Text = info[1], LayoutOrder = i, Parent = refs.side }, info[2], info[3])
		if i == 3 then
			refs.daily = b
		end
	end
end

---------------------------------------------------------------- обновление по состоянию
local function predictedJobWork(): number?
	if not state or not state.job then
		return nil
	end
	local elapsed = os.clock() - stateTime
	return math.min(state.job.total, state.job.work + elapsed * state.repairRate * state.speedMult)
end

local function refreshPanels()
	if not state then
		return
	end
	local crystals = state.crystals
	for _, def in Config.ShipUpgrades do
		local row = hangarRows[def.key]
		local level = state.upgrades[def.key]
		local maxed = level >= def.maxLevel
		row.title.Text = ("%s %s  ур. %d/%d"):format(def.icon, def.name, level, def.maxLevel)
		if maxed then
			row.info.Text = def.statText:format(Formulas.shipStat(def.key, level)) .. " (максимум)"
			setButton(row.button, "Максимум", false)
		else
			local cost = Formulas.cost(def, level)
			row.info.Text = ("%s → %s · ⏱ %s"):format(
				def.statText:format(Formulas.shipStat(def.key, level)),
				def.statText:format(Formulas.shipStat(def.key, level + 1)),
				Formulas.formatTime(Formulas.upgradeTime(def, level) / state.speedMult)
			)
			local busy = state.job ~= nil
			local canAfford = crystals >= cost
			setButton(row.button, busy and "Занято ⏳" or ("💎 " .. Formulas.formatNumber(cost)), not busy and canAfford, C.good)
		end
	end
	for _, def in Config.WeaponUpgrades do
		local row = weaponRows[def.key]
		local level = state.weapon[def.key]
		row.title.Text = ("%s %s  ур. %d/%d"):format(def.icon, def.name, level, def.maxLevel)
		if level >= def.maxLevel then
			row.info.Text = def.statText:format(Formulas.weaponStat(def.key, level)) .. " (максимум)"
			setButton(row.button, "Максимум", false)
		else
			local cost = Formulas.cost(def, level)
			row.info.Text = def.statText:format(Formulas.weaponStat(def.key, level)) .. " → " .. def.statText:format(Formulas.weaponStat(def.key, level + 1))
			setButton(row.button, "💎 " .. Formulas.formatNumber(cost), crystals >= cost, C.blue)
		end
	end
	local nextCost = Config.Turret.costs[state.boughtTurrets + 1]
	turretRow.title.Text = ("🗼 Турели: %d/%d"):format(state.turrets, state.maxTurrets)
	turretRow.info.Text = "Сами стреляют по пришельцам у корабля"
	if nextCost then
		setButton(turretRow.button, "💎 " .. Formulas.formatNumber(nextCost), crystals >= nextCost, C.blue)
	else
		setButton(turretRow.button, "Куплено", false)
	end
end

local function refreshHud()
	if not state then
		return
	end
	refs.crystals.Text = "💎 " .. Formulas.formatNumber(state.crystals)
	local planet = Config.Planets[state.planet]
	refs.planet.Text = ("🪐 %s (%d/%d) · %s"):format(planet.name, state.planet, #Config.Planets, planet.kind or "")
	refs.galaxy.Text = ("🌌 Галактика %d · доход x%.2g"):format(state.galaxy + 1, state.multiplier)

	local ratio = state.durability / state.maxDurability
	refs.durFill.Size = UDim2.fromScale(math.clamp(ratio, 0, 1), 1)
	refs.durFill.BackgroundColor3 = ratio > 0.5 and C.good or ratio > 0.25 and C.warn or C.bad
	refs.durLabel.Text = ("🛡 Прочность %d / %d"):format(math.floor(state.durability), state.maxDurability)

	local rate = state.repairRate * state.speedMult
	if state.repairRate < 0.999 then
		refs.rate.Text = ("⚠ Пришельцы мешают! Ремонт %d%%"):format(math.floor(rate * 100 + 0.5))
		refs.rate.TextColor3 = C.bad
	else
		refs.rate.Text = state.speedMult > 1 and ("Ремонт %d%% ⚙"):format(math.floor(rate * 100)) or ""
		refs.rate.TextColor3 = C.good
	end

	-- кнопка взлёта
	local launch = refs.launch
	if state.planet >= #Config.Planets then
		setButton(launch, "🌌 НОВАЯ ГАЛАКТИКА", true, C.purple)
	elseif state.job then
		setButton(launch, "⏳ Корабль в ангаре", false)
	elseif ratio < Config.Repair.minToLaunch then
		setButton(launch, "🔧 Ремонт... ждём " .. math.floor(Config.Repair.minToLaunch * 100) .. "%", false)
	else
		setButton(launch, "🚀 ВЗЛЁТ → " .. Config.Planets[state.planet + 1].name, true, C.accent)
	end

	refs.job.Visible = state.job ~= nil
	if refs.daily then
		refs.daily.Text = state.dailyIn <= 0 and "🎁 Забрать!" or ("🎁 " .. Formulas.formatTime(state.dailyIn - (os.clock() - stateTime)))
	end
	local hasAliens = Config.Planets[state.planet].alien ~= nil
	refs.fire.Visible = UserInputService.TouchEnabled and hasAliens and not inFlight
	refs.ult.Visible = hasAliens and not inFlight
end

function UI.setCharge(value: number)
	refs.ultFill.Size = UDim2.fromScale(1, math.clamp(value, 0, 1))
	local full = value >= 1
	refs.ultFill.BackgroundColor3 = full and Color3.fromRGB(255, 200, 255) or Config.Ultimate.color
	refs.ultLabel.Text = full and (UserInputService.TouchEnabled and "✨ГОТОВ" or "✨ГОТОВ\nQ")
		or (UserInputService.TouchEnabled and "✨" or "✨\nQ")
	local stroke = refs.ult:FindFirstChildOfClass("UIStroke")
	if stroke then
		stroke.Color = full and Color3.fromRGB(255, 240, 255) or Color3.fromRGB(20, 10, 40)
		stroke.Thickness = full and 4 or 2
	end
	if full then
		local scale = refs.ult:FindFirstChildOfClass("UIScale") or new("UIScale", { Parent = refs.ult })
		scale.Scale = 1.25
		TweenService:Create(scale, TweenInfo.new(0.4, Enum.EasingStyle.Back), { Scale = 1 }):Play()
	end
end

-- плавная полоска улучшения между обновлениями от сервера
local function animateJob()
	if not state or not state.job then
		return
	end
	local work = predictedJobWork() or 0
	local job = state.job
	local def = Formulas.shipUpgrade(job.key)
	refs.jobFill.Size = UDim2.fromScale(math.clamp(work / job.total, 0, 1), 1)
	local rate = state.repairRate * state.speedMult
	local left = (job.total - work) / math.max(rate, 0.01)
	refs.jobTitle.Text = ("%s %s → ур. %d"):format(def.icon, def.name, job.toLevel)
	refs.jobLabel.Text = ("%d%% · осталось %s"):format(math.floor(work / job.total * 100), Formulas.formatTime(left))
	refs.jobFill.BackgroundColor3 = state.repairRate < 0.999 and C.bad or C.warn
end

function UI.applyState(newState)
	local first = state == nil
	local oldPlanet = state and state.planet
	state = newState
	stateTime = os.clock()
	refreshHud()
	refreshPanels()
	if first then
		UI.onFirstState(newState)
	elseif oldPlanet ~= newState.planet and not inFlight then
		UI.onPlanetChanged(newState.planet)
	end
end

function UI.getState()
	return state
end

-- переопределяются из Main
function UI.onFirstState(_s) end
function UI.onPlanetChanged(_p) end

---------------------------------------------------------------- режим полёта
function UI.setFlightMode(on: boolean, plan: any?)
	inFlight = on
	closePanels()
	for _, name in { "stats", "top", "side", "bottom" } do
		refs[name].Visible = not on
	end
	refs.fire.Visible = false
	refs.ult.Visible = false
	refs.flight.Visible = on
	refs.result.Visible = false
	if on and plan then
		refs.route.Text = ("🚀 %s → %s"):format(Config.Planets[plan.from].name, Config.Planets[plan.to].name)
		refs.loot.Text = "💎 0"
		UI.flightProgress(0)
		UI.flightDurability(plan.durability, plan.maxDurability)
	end
	if not on then
		refreshHud()
	end
end

function UI.flightProgress(p: number)
	refs.progFill.Size = UDim2.fromScale(math.clamp(p, 0, 1), 1)
	refs.progLabel.Text = ("Путь %d%%"):format(math.floor(p * 100))
end

function UI.flightDurability(value: number, max: number)
	local ratio = value / max
	refs.fDurFill.Size = UDim2.fromScale(math.clamp(ratio, 0, 1), 1)
	refs.fDurFill.BackgroundColor3 = ratio > 0.5 and C.good or ratio > 0.25 and C.warn or C.bad
	refs.fDurLabel.Text = ("🛡 Прочность %d / %d"):format(math.floor(value), max)
end

function UI.flightLoot(value: number)
	refs.loot.Text = "💎 " .. Formulas.formatNumber(value)
end

function UI.flightFlash(color: Color3)
	local flash = refs.flash
	flash.BackgroundColor3 = color
	flash.BackgroundTransparency = 0.6
	TweenService:Create(flash, TweenInfo.new(0.35), { BackgroundTransparency = 1 }):Play()
end

function UI.flightHint(on: boolean)
	refs.hint.Visible = on
end

function UI.flightResult(text: string, success: boolean)
	refs.result.Text = text
	refs.result.TextColor3 = success and C.good or C.warn
	refs.result.Visible = true
	task.delay(3.5, function()
		refs.result.Visible = false
	end)
end

---------------------------------------------------------------- запуск
function UI.init(combat)
	buildHud()
	buildPanels()
	refs.fire.MouseButton1Down:Connect(combat.fireButtonDown)
	refs.fire.MouseButton1Up:Connect(combat.fireButtonUp)
	refs.fire.MouseLeave:Connect(combat.fireButtonUp)
	refs.combat = combat
	combat.onCharge(UI.setCharge)

	Remotes.Notify.OnClientEvent:Connect(UI.notify)
	Remotes.State.OnClientEvent:Connect(UI.applyState)

	local acc = 0
	RunService.RenderStepped:Connect(function(dt)
		animateJob()
		acc += dt
		if acc > 1 then
			acc = 0
			if state and not inFlight then
				refreshHud()
			end
		end
	end)
end

return UI
