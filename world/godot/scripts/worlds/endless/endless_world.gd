class_name EndlessWorld
extends RefCounted
## An endless road through a world built as you ride (EndlessStream): the road is
## generated from the seed ahead of the rider, ground tiles on worker threads. The
## same seed always gives the same road.

const TITLE := "Endless"

var route := StreamRoute.new()
var land := EndlessLand.new()
var stream := EndlessStream.new()
var sky := EndlessSky.new()
var kit := EndlessKit.new()
var landmarks := EndlessLandmarks.new()


func build(parent: Node3D, seed: int) -> void:
	land.setup(seed)
	route.setup(seed, land.base_height, land.climbs.height_at, land.climbs.on_climb, land.climbs.switchback)
	var plan := []
	for k in range(1, 7):
		plan.append("%s at %.1f km" % [EndlessBiomes.NAMES[land.biomes.kinds[k]], land.biomes.starts[k] / 1000.0])
	print("  ahead: valley, then ", ", ".join(plan))
	var cols := []
	for c: Array in land.climbs.summits(0, 60000.0):
		cols.append("%.1f km (+%d m over %.1f km)" % [float(c[1]) / 1000.0, int(c[2]), float(c[3]) / 1000.0])
	print("  cols at: ", ", ".join(cols))
	var sbs := []
	for i in land.climbs.sb_starts.size():
		if land.climbs.sb_starts[i] < 60000.0:
			sbs.append("%.1f-%.1f km" % [land.climbs.sb_starts[i] / 1000.0, land.climbs.sb_ends[i] / 1000.0])
	print("  switchbacks at: ", ", ".join(sbs))
	sky.name = "Sky"
	sky.biomes = land.biomes
	var weather := EndlessWeather.new()
	weather.setup(seed, land.biomes)
	sky.weather = weather
	var wx := []
	for k in range(1, 9):
		wx.append("%s at %.1f km" % [EndlessWeather.NAMES[weather.kinds[k]], weather.starts[k] / 1000.0])
	print("  weather: fair, then ", ", ".join(wx))
	parent.add_child(sky)
	kit.setup(seed)
	landmarks.name = "Landmarks"
	landmarks.route = route
	landmarks.land = land
	landmarks.seed = seed
	parent.add_child(landmarks)
	stream.landmarks = landmarks
	var night := EndlessNight.new()
	night.name = "Night"
	parent.add_child(night)
	stream.night = night
	stream.name = "Stream"
	stream.kit = kit
	stream.route = route
	stream.land = land
	parent.add_child(stream)


## Called once the rider is placed: build what's around it before the first frame.
func attach(rider: Rider) -> void:
	stream.rider = rider
	landmarks.rider = rider
	sky.rider = rider
	sky.update(rider.distance)
	stream.prime(rider.distance)
