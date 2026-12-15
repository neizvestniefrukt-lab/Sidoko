-- Звуки. ID берутся из Config.Sounds; пока там пусто, игра просто молчит.

local SoundService = game:GetService("SoundService")

local Shared = game:GetService("ReplicatedStorage"):WaitForChild("Shared")
local Config = require(Shared.Config)

local Sounds = {}

local function soundId(name: string): string?
	local id = (Config.Sounds :: any)[name]
	if not id or id == "" then
		return nil
	end
	if string.find(id, "://") then
		return id
	end
	return "rbxassetid://" .. id
end

function Sounds.play(name: string, volume: number?, pitch: number?)
	local id = soundId(name)
	if not id then
		return
	end
	local sound = Instance.new("Sound")
	sound.SoundId = id
	sound.Volume = volume or 0.6
	sound.PlaybackSpeed = pitch or 1
	sound.Parent = SoundService
	sound:Play()
	sound.Ended:Once(function()
		sound:Destroy()
	end)
	task.delay(10, function()
		if sound.Parent then
			sound:Destroy()
		end
	end)
end

function Sounds.startMusic()
	local id = soundId("Music")
	if not id then
		return
	end
	local music = Instance.new("Sound")
	music.Name = "Music"
	music.SoundId = id
	music.Looped = true
	music.Volume = 0.25
	music.Parent = SoundService
	music:Play()
end

return Sounds
