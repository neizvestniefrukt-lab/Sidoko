-- СГЕНЕРИРОВАНО blender/models.py, руками не править: перезапусти скрипт.
-- Положение и размер каждого модуля корабля относительно центра корабля (стады).
-- Ось -Z это нос корабля (LookVector), +Y это верх.

local ShipLayout = {}

ShipLayout.Modules = {
	Antenna_1 = { center = Vector3.new(0.0, 2.285, 2.2), size = Vector3.new(0.5724, 2.07, 0.5444) },
	Antenna_2 = { center = Vector3.new(0.0, 2.4163, 1.975), size = Vector3.new(1.807, 2.3325, 1.6454) },
	Antenna_3 = { center = Vector3.new(0.0, 2.8953, 2.2), size = Vector3.new(2.5811, 3.2905, 0.5954) },
	Booster = { center = Vector3.new(-0.0, -0.0, 14.35), size = Vector3.new(6.5902, 6.5902, 16.1) },
	Engine_1 = { center = Vector3.new(0.0, -0.35, 4.7), size = Vector3.new(4.6456, 1.1456, 4.6) },
	Engine_2 = { center = Vector3.new(0.0, 0.3185, 4.95), size = Vector3.new(5.626, 2.863, 5.9) },
	Engine_3 = { center = Vector3.new(0.0, 0.044, 5.1), size = Vector3.new(6.1461, 2.524, 6.6) },
	Hull_1 = { center = Vector3.new(0.0, 0.2226, -1.0), size = Vector3.new(2.7716, 2.7548, 12.0) },
	Hull_2 = { center = Vector3.new(0.0, 0.9014, -1.8), size = Vector3.new(3.1412, 4.2972, 13.6) },
	Hull_3 = { center = Vector3.new(0.0, 0.4, -2.7), size = Vector3.new(4.566, 3.5, 15.4) },
	Wings_1 = { center = Vector3.new(0.0, -0.425, 1.5), size = Vector3.new(8.8, 0.35, 4.6) },
	Wings_2 = { center = Vector3.new(0.0, -0.475, 1.45), size = Vector3.new(11.8, 0.65, 6.7) },
	Wings_3 = { center = Vector3.new(0.0, -0.5, 1.6), size = Vector3.new(14.3021, 0.7021, 6.4) },
}

-- Сопла двигателей: тут код рисует неоновое свечение и огонь.
ShipLayout.Nozzles = {
	[1] = { { pos = Vector3.new(-1.75, -0.35, 7.0), radius = 0.45 }, { pos = Vector3.new(1.75, -0.35, 7.0), radius = 0.45 } },
	[2] = { { pos = Vector3.new(-2.0, -0.3, 7.9), radius = 0.62 }, { pos = Vector3.new(2.0, -0.3, 7.9), radius = 0.62 } },
	[3] = { { pos = Vector3.new(-2.2, -0.3, 8.4), radius = 0.637 }, { pos = Vector3.new(2.2, -0.3, 8.4), radius = 0.637 }, { pos = Vector3.new(0.0, 0.55, 8.4), radius = 0.525 } },
}

-- Размеры остальных моделей (пришельцы, астероиды, декор).
ShipLayout.Props = {
	Alien_Drone = Vector3.new(3.6955, 2.7, 3.6955),
	Alien_Ember = Vector3.new(2.3097, 3.7, 2.6612),
	Alien_Iceling = Vector3.new(3.5871, 3.4001, 3.666),
	Alien_Jelly = Vector3.new(3.4238, 4.1553, 3.6726),
	Alien_Saucer = Vector3.new(4.733, 2.1, 4.733),
	Alien_Sporik = Vector3.new(3.614, 3.0, 3.8),
	Asteroid_1 = Vector3.new(5.6899, 5.5422, 5.7415),
	Asteroid_2 = Vector3.new(5.8657, 4.3535, 5.6971),
	Asteroid_3 = Vector3.new(6.2787, 4.9314, 6.8695),
	Blaster = Vector3.new(0.3811, 1.1333, 2.6676),
	Crystal = Vector3.new(1.2124, 2.8, 1.4),
	LaunchTower = Vector3.new(6.45, 30.0, 4.5),
	RepairKit = Vector3.new(2.2, 1.6, 1.46),
	Rock_1 = Vector3.new(8.5786, 4.2673, 7.4881),
	Rock_2 = Vector3.new(10.8197, 7.7576, 13.6858),
	ShroomTree = Vector3.new(8.5595, 9.4, 9.0),
	Spike = Vector3.new(2.4249, 8.0, 2.8),
	Turret_Base = Vector3.new(2.9934, 2.6, 2.9934),
	Turret_Head = Vector3.new(1.7888, 1.6, 3.6208),
}

return ShipLayout
