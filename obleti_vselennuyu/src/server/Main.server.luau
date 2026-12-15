-- Точка входа сервера. Порядок важен: DataService запускается последним,
-- когда все остальные сервисы уже подписались на загрузку игроков.

local Players = game:GetService("Players")

Players.CharacterAutoLoads = true

local services = script.Parent
local DataService = require(services.DataService)
local WorldService = require(services.WorldService)
local StateService = require(services.StateService)
local ShipService = require(services.ShipService)
local AlienService = require(services.AlienService)
local ShopService = require(services.ShopService)

WorldService.start()
StateService.start()
ShipService.start()
AlienService.start()
ShopService.start()
DataService.start()

print("[Облети вселенную] сервер запущен")
