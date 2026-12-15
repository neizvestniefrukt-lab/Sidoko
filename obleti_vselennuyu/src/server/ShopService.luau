-- Покупки за кристаллы (оружие, турели), перерождение, ежедневная награда, коды,
-- геймпассы и товары за Robux, портал в Mix & Steal.

local MarketplaceService = game:GetService("MarketplaceService")
local Players = game:GetService("Players")
local TeleportService = game:GetService("TeleportService")

local Shared = game:GetService("ReplicatedStorage"):WaitForChild("Shared")
local Config = require(Shared.Config)
local Formulas = require(Shared.Formulas)
local Remotes = require(Shared.Remotes)

local DataService = require(script.Parent.DataService)
local StateService = require(script.Parent.StateService)
local ShipService = require(script.Parent.ShipService)
local WorldService = require(script.Parent.WorldService)

local ShopService = {}

---------------------------------------------------------------- за кристаллы
local function buyWeapon(player: Player, key: any)
	local session = DataService.get(player)
	local def = type(key) == "string" and Formulas.weaponUpgrade(key)
	if not session or not def then
		return
	end
	local level = session.data.weapon[key]
	if level >= def.maxLevel then
		StateService.notify(player, def.name .. ": максимальный уровень", "warn")
		return
	end
	if not StateService.spend(session, Formulas.cost(def, level)) then
		StateService.notify(player, "Не хватает кристаллов 💎", "warn")
		return
	end
	session.data.weapon[key] = level + 1
	StateService.notify(player, ("%s %s: уровень %d"):format(def.icon, def.name, level + 1), "success")
	StateService.markDirty(session)
end

local function buyTurret(player: Player)
	local session = DataService.get(player)
	if not session then
		return
	end
	local bought = session.data.turrets
	local cost = Config.Turret.costs[bought + 1]
	if not cost then
		StateService.notify(player, "Все турели уже куплены", "warn")
		return
	end
	if not StateService.spend(session, cost) then
		StateService.notify(player, "Не хватает кристаллов 💎", "warn")
		return
	end
	session.data.turrets = bought + 1
	StateService.notify(player, "🗼 Турель установлена у корабля!", "success")
	StateService.markDirty(session)
end

local function rebirth(player: Player)
	local session = DataService.get(player)
	if not session or session.flight then
		return
	end
	local data = session.data
	if data.planet < #Config.Planets then
		StateService.notify(player, "Сначала долети до Ядра галактики", "warn")
		return
	end
	data.galaxy += 1
	data.planet = 1
	data.crystals = Config.StartCrystals
	data.upgrades = { hull = 1, engine = 1, shield = 1, magnet = 1 }
	data.weapon = { damage = 1, rate = 1 }
	data.job = nil
	data.durability = Formulas.maxDurability(data.upgrades)
	ShipService.refreshShip(session, true)
	ShipService.placeCharacter(session)
	StateService.notify(
		player,
		("🌌 Галактика %d! Доход теперь x%.1f"):format(data.galaxy + 1, StateService.multiplier(session)),
		"success"
	)
	StateService.markDirty(session)
end

local function claimDaily(player: Player)
	local session = DataService.get(player)
	if not session then
		return
	end
	local data = session.data
	local readyAt = data.lastDaily + Config.Daily.cooldownHours * 3600
	if os.time() < readyAt then
		StateService.notify(player, "Награда будет через " .. Formulas.formatTime(readyAt - os.time()), "warn")
		return
	end
	data.lastDaily = os.time()
	local got = StateService.reward(session, Config.Daily.base * data.planet)
	StateService.notify(player, ("🎁 Ежедневная награда: +%d 💎"):format(got), "success")
end

local function redeemCode(player: Player, code: any): string
	local session = DataService.get(player)
	if not session or type(code) ~= "string" then
		return "Ошибка"
	end
	code = string.upper((code:gsub("%s", "")))
	local amount = Config.Codes[code]
	if not amount then
		return "Такого кода нет"
	end
	if session.data.codes[code] then
		return "Код уже использован"
	end
	session.data.codes[code] = true
	session.data.crystals += amount
	StateService.markDirty(session)
	return ("Код принят: +%d 💎"):format(amount)
end

---------------------------------------------------------------- геймпассы и товары
local function checkPasses(session)
	for name, pass in Config.GamePasses do
		if pass.id ~= 0 then
			local ok, owns = pcall(function()
				return MarketplaceService:UserOwnsGamePassAsync(session.player.UserId, pass.id)
			end)
			if ok and owns then
				session.passes[name] = true
			end
		end
	end
	StateService.markDirty(session)
end

local function passNameById(id: number): string?
	for name, pass in Config.GamePasses do
		if pass.id == id and id ~= 0 then
			return name
		end
	end
	return nil
end

local grantedReceipts: { [string]: boolean } = {}

local function processReceipt(receipt)
	local player = Players:GetPlayerByUserId(receipt.PlayerId)
	local session = player and DataService.get(player)
	if not session then
		return Enum.ProductPurchaseDecision.NotProcessedYet
	end
	if grantedReceipts[receipt.PurchaseId] then
		return Enum.ProductPurchaseDecision.PurchaseGranted
	end
	local productId = receipt.ProductId
	if productId == Config.Products.FinishUpgrade.id then
		if not ShipService.finishJob(session) then
			ShipService.fullRepair(session) -- улучшения не было: хотя бы починим корабль
		end
	elseif productId == Config.Products.FullRepair.id then
		ShipService.fullRepair(session)
	else
		return Enum.ProductPurchaseDecision.NotProcessedYet
	end
	grantedReceipts[receipt.PurchaseId] = true
	StateService.notify(session.player, "Спасибо за покупку! ⭐", "success")
	StateService.markDirty(session)
	return Enum.ProductPurchaseDecision.PurchaseGranted
end

---------------------------------------------------------------- Mix & Steal
local function crossPromo(player: Player)
	local session = DataService.get(player)
	if not session or Config.CrossPromo.placeId == 0 then
		return
	end
	if not session.data.crossPromoClaimed then
		session.data.crossPromoClaimed = true
		session.data.crystals += Config.CrossPromo.reward
		StateService.markDirty(session)
		DataService.save(player)
	end
	local ok, err = pcall(function()
		TeleportService:TeleportAsync(Config.CrossPromo.placeId, { player })
	end)
	if not ok then
		StateService.notify(player, "Телепорт не удался, попробуй ещё раз", "warn")
		warn("[Shop] teleport:", err)
	end
end

local function buildPortal()
	if Config.CrossPromo.placeId == 0 then
		return
	end
	local center = WorldService.planetCenter(1)
	local pos = center + Vector3.new(0, 7, 18)
	local ring = Instance.new("Part")
	ring.Name = "CrossPromoPortal"
	ring.Anchored = true
	ring.CanCollide = false
	ring.Shape = Enum.PartType.Cylinder
	ring.Size = Vector3.new(0.6, 11, 11)
	ring.CFrame = CFrame.new(pos) * CFrame.Angles(0, math.pi / 2, 0)
	ring.Material = Enum.Material.Neon
	ring.Color = Color3.fromRGB(255, 90, 200)
	ring.Parent = workspace.Planets
	local prompt = Instance.new("ProximityPrompt")
	prompt.ActionText = "Перейти"
	prompt.ObjectText = Config.CrossPromo.title
	prompt.HoldDuration = 0.5
	prompt.MaxActivationDistance = 14
	prompt.Parent = ring
	prompt.Triggered:Connect(crossPromo)
	local gui = Instance.new("BillboardGui")
	gui.Size = UDim2.fromOffset(260, 60)
	gui.StudsOffset = Vector3.new(0, 8, 0)
	gui.Parent = ring
	local label = Instance.new("TextLabel")
	label.Size = UDim2.fromScale(1, 1)
	label.BackgroundTransparency = 1
	label.Font = Enum.Font.FredokaOne
	label.TextScaled = true
	label.TextColor3 = Color3.new(1, 1, 1)
	label.TextStrokeTransparency = 0.3
	label.Text = ("🌀 Портал в %s\n+%d 💎 за первый переход"):format(Config.CrossPromo.title, Config.CrossPromo.reward)
	label.Parent = gui
end

function ShopService.start()
	Remotes.BuyWeapon.OnServerEvent:Connect(buyWeapon)
	Remotes.BuyTurret.OnServerEvent:Connect(buyTurret)
	Remotes.Rebirth.OnServerEvent:Connect(rebirth)
	Remotes.ClaimDaily.OnServerEvent:Connect(claimDaily)
	Remotes.CrossPromo.OnServerEvent:Connect(crossPromo)
	Remotes.RedeemCode.OnServerInvoke = redeemCode

	DataService.onLoaded(function(session)
		checkPasses(session)
	end)
	MarketplaceService.PromptGamePassPurchaseFinished:Connect(function(player, passId, purchased)
		local name = purchased and passNameById(passId)
		local session = DataService.get(player)
		if name and session then
			session.passes[name] = true
			StateService.notify(player, "Геймпасс активирован: " .. Config.GamePasses[name].name, "success")
			StateService.markDirty(session)
		end
	end)
	MarketplaceService.ProcessReceipt = processReceipt
	buildPortal()
end

return ShopService
