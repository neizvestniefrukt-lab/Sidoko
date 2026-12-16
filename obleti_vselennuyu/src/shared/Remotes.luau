-- Все сетевые события в одном месте. Сервер их создаёт, клиент ждёт.

local ReplicatedStorage = game:GetService("ReplicatedStorage")
local RunService = game:GetService("RunService")

local EVENTS = {
	-- сервер -> клиент
	"State", -- полный снимок прогресса игрока для интерфейса
	"Notify", -- всплывающее сообщение
	"FlightStart", -- план полёта (объекты на трассе)
	"FlightEnded", -- итог полёта
	"Beam", -- луч лазера (чтобы видели все)
	"AlienDied", -- эффект исчезновения пришельца
	"Durability", -- прочность во время полёта
	"Charge", -- заряд суперудара 0..1
	"UltimateFX", -- кто-то применил суперудар: эффекты у всех
	-- клиент -> сервер
	"StartUpgrade",
	"Launch",
	"FlightReport",
	"Fire",
	"Ultimate",
	"BuyWeapon",
	"BuyTurret",
	"Rebirth",
	"ClaimDaily",
	"CrossPromo",
	"ClientReady",
}

local FUNCTIONS = {
	"RedeemCode",
}

local Remotes = {}
local isServer = RunService:IsServer()

local folder: Instance
if isServer then
	folder = ReplicatedStorage:FindFirstChild("Remotes") or Instance.new("Folder")
	folder.Name = "Remotes"
	folder.Parent = ReplicatedStorage
else
	folder = ReplicatedStorage:WaitForChild("Remotes")
end

local function get(name: string, className: string)
	if isServer then
		local remote = folder:FindFirstChild(name)
		if not remote then
			remote = Instance.new(className)
			remote.Name = name
			remote.Parent = folder
		end
		return remote
	end
	return folder:WaitForChild(name)
end

for _, name in EVENTS do
	Remotes[name] = get(name, "RemoteEvent")
end
for _, name in FUNCTIONS do
	Remotes[name] = get(name, "RemoteFunction")
end

return Remotes
