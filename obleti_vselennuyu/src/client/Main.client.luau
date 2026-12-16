-- Точка входа клиента.

local Players = game:GetService("Players")

local Shared = game:GetService("ReplicatedStorage"):WaitForChild("Shared")
local Config = require(Shared.Config)
local Remotes = require(Shared.Remotes)

local modules = script.Parent
local Combat = require(modules.Combat)
local Environment = require(modules.Environment)
local Flight = require(modules.Flight)
local Sounds = require(modules.Sounds)
local UI = require(modules.UI)
local VFX = require(modules.VFX)

local player = Players.LocalPlayer

UI.onFirstState = function(state)
	Environment.applyPlanet(state.planet, true)
	if state.saveError then
		UI.notify("⚠ Не удалось загрузить прогресс. Перезайди, чтобы ничего не потерять", "error")
	end
	if state.planet == 1 and state.galaxy == 0 and state.upgrades.engine == 1 then
		task.delay(1.5, function()
			UI.notify(("Привет, %s! Улучши корабль в 🔧 Ангаре или сразу жми 🚀 ВЗЛЁТ"):format(player.DisplayName), "info")
		end)
		task.delay(6, function()
			UI.notify(("Цель: облететь все %d планет и открыть новую галактику 🌌"):format(#Config.Planets), "info")
		end)
	end
end

UI.onPlanetChanged = function(planet)
	Environment.applyPlanet(planet)
end

-- колбэки назначены заранее: первое состояние может прийти, пока остальное ещё запускается
Environment.init()
VFX.init()
UI.init(Combat)
Combat.init(UI.getState)
Flight.init(UI)
Sounds.startMusic()

Remotes.ClientReady:FireServer()
