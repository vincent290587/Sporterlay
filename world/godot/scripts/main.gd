extends Node3D
## Sporterlay World: stylized rides driven by power from Sporterlay.
##
## Command line (after `--` when run from the editor binary):
##   --port=47810   UDP port Sporterlay sends power to
##   --world=valley which world: valley, riverlands, transylvania, canyon, endless, giant, painted, gallery
##   --seed=7       which variant of it to generate
##   --power=200    fixed power when Sporterlay isn't sending (testing)
##   --at=1200      start this many metres along the road
##   --shot=path.png [--frames=90]  save a screenshot and quit
##   --map=path.png  save a top-down biome map (worlds that have one)
##   --export=dir    write the generated data to dir and quit (riverlands, transylvania, giant; for world/unreal)
##   --bench=60     ride for that many seconds with vsync off, print the frame rate, quit
##   --size=1920x1080  open in a window of that size
##   --cam=x,y,z,tx,ty,tz  fixed camera at x,y,z looking at tx,ty,tz (model checks)
##   --look=90      turn the rider's view that many degrees from the road (left +), and
##   --pitch=-10    tilt it (down -), for looking around a spot
##   --quality=high low|medium|high|ultra: starting draw distances (see Lod)
##   --target-fps=60  frame rate the LOD manager keeps while riding
##   --auto-lod=on  let it adjust draw distances to the budget (off by default in --bench)
##   --fade=on      cross-fade between detail levels
## Keys: Esc quit, H hide the text, L bike light, F3 frame rate, F4 detail levels, F11 fullscreen, F2 next world,
## Up/Down manual power without Sporterlay, M or Space mark a spot to fix later (see _mark).

var worlds := {"valley": ValleyWorld, "riverlands": RiverWorld, "transylvania": TransWorld, "canyon": CanyonWorld, "endless": EndlessWorld, "giant": GiantWorld, "painted": PaintedWorld, "gallery": GalleryWorld}
var cam_override := []
var look_yaw := 0.0
var look_pitch := 0.0

var world_name := "valley"
var seed := 7
var world_node: Node3D
var link := PowerLink.new()
var rider := Rider.new()
var hud := Label.new()
var manual_power := 0.0
var args := {}
var show_fps := false
var show_lod := false
var lod := Lod.new()
var _bench := 0.0
var _bench_frames := PackedFloat32Array()
var _bench_skip := 2.0   # seconds to settle (shader compiles) before measuring
var _shot := ""
var _shot_frames := 90
var _frame := 0
var _flash := ""
var _flash_left := 0.0
var _last_mark := -10.0


func _ready() -> void:
	args = _args()
	seed = int(args.get("seed", "7"))
	world_name = args.get("world", "valley")
	if not worlds.has(world_name):
		push_warning("unknown world %s" % world_name)
		world_name = "valley"
	manual_power = float(args.get("power", "0"))
	_shot = args.get("shot", "")
	_shot_frames = int(args.get("frames", "90"))
	if args.has("size"):
		var wh: PackedStringArray = str(args.size).split("x")
		DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_WINDOWED)
		DisplayServer.window_set_size(Vector2i(int(wh[0]), int(wh[1])))
	look_yaw = deg_to_rad(float(args.get("look", "0")))
	look_pitch = deg_to_rad(float(args.get("pitch", "0")))
	if args.has("cam"):
		cam_override = Array(str(args.cam).split(",")).map(func(v: String) -> float: return float(v))
	_bench = float(args.get("bench", "0"))
	if _bench > 0.0:
		DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
		if manual_power <= 0.0:
			manual_power = 220.0

	lod.quality = str(args.get("quality", "high"))
	lod.target_fps = float(args.get("target-fps", "60"))
	lod.fade = str(args.get("fade", "on")) == "on"
	lod.auto = str(args.get("auto-lod", "off" if _bench > 0.0 else "on")) == "on"
	add_child(lod)
	link.port = int(args.get("port", "47810"))
	add_child(link)
	add_child(rider)
	_load_world(float(args.get("at", "0")))

	var layer := CanvasLayer.new()
	add_child(layer)
	var ls := LabelSettings.new()
	ls.font_size = 22
	ls.outline_size = 6
	ls.outline_color = Color(0, 0, 0, 0.55)
	hud.label_settings = ls
	hud.position = Vector2(24, 0)
	hud.anchor_top = 1.0
	hud.anchor_bottom = 1.0
	hud.offset_top = -48
	layer.add_child(hud)
	Input.mouse_mode = Input.MOUSE_MODE_HIDDEN


## Builds the chosen world under a fresh node (the old one, if any, is freed).
func _load_world(at: float) -> void:
	if world_node:
		world_node.free()
	lod.clear()
	TreeGen.reset()
	MegaKit.reset()
	world_node = Node3D.new()
	world_node.name = "World"
	add_child(world_node)
	var t0 := Time.get_ticks_msec()
	var world: Variant = worlds[world_name].new()
	world.build(world_node, seed)
	if args.has("map") and world.has_method("save_map"):
		world.save_map(args.map)
	var route: Route = world.route
	var km := "endless" if route.length > 1e8 else "%.2f km" % (route.length / 1000.0)
	print("%s %d: road %s, built in %d ms" % [world_name, seed, km, Time.get_ticks_msec() - t0])
	rider.route = route
	rider.distance = at
	rider.speed = 0.0
	rider.reset()
	rider.advance(0.0, 0.0)
	if world.has_method("attach"):
		world.attach(rider)   # streamed worlds build around the rider
	if args.has("export") and world.has_method("export_data"):
		world.export_data(ProjectSettings.globalize_path(args.export) if args.export.begins_with("res://") else args.export)
		get_tree().quit()


func _process(delta: float) -> void:
	if link.marks_pending > 0:
		link.marks_pending = 0
		_mark()
	var watts := link.power if link.connected else manual_power
	rider.advance(watts, delta)
	if look_yaw != 0.0 or look_pitch != 0.0:
		rider.camera.rotation = Vector3(look_pitch, look_yaw, 0.0)
	if cam_override.size() == 6:
		var eye := Vector3(cam_override[0], cam_override[1], cam_override[2])
		rider.transform = Transform3D(Basis(), eye).looking_at(Vector3(cam_override[3], cam_override[4], cam_override[5]), Vector3.UP)
	var src := "Sporterlay" if link.connected else (link.error if link.error != "" else "manual (Up/Down) - waiting for Sporterlay")
	var fps := "   %d fps" % Engine.get_frames_per_second() if show_fps else ""
	if show_lod:
		fps += "\n" + lod.summary()
	hud.text = "%s   %d W   %.1f km/h   %+.1f %%   %.2f km   [%s]" % [world_name.capitalize(), watts, rider.speed * 3.6, rider.grade, rider.odometer / 1000.0, src] + fps
	if _flash_left > 0.0:
		_flash_left -= delta
		hud.text = _flash + "\n" + hud.text

	if _bench > 0.0:
		if _bench_skip > 0.0:
			_bench_skip -= delta
		else:
			_bench_frames.append(delta)
			_bench -= delta
			if _bench <= 0.0:
				_report_bench()

	if _shot != "":
		_frame += 1
		if _frame == _shot_frames:
			get_viewport().get_texture().get_image().save_png(_shot)
			print("saved ", _shot, " (rider at ", rider.global_position.snapped(Vector3(0.1, 0.1, 0.1)), ")")
			get_tree().quit()


## Drop the static caches before the engine shuts down (otherwise Godot reports the
## meshes and materials they hold as leaked at exit).
func _exit_tree() -> void:
	if world_node:
		world_node.free()
	TreeGen.reset()
	MegaKit.reset()
	lod.clear()
	Lod._self = null


func _report_bench() -> void:
	var f := _bench_frames.duplicate()
	f.sort()
	var total := 0.0
	for d in f:
		total += d
	var n := f.size()
	var worst_1pc := f.slice(int(n * 0.99))
	var low := 0.0
	for d in worst_1pc:
		low += d
	low /= maxi(worst_1pc.size(), 1)
	var size := DisplayServer.window_get_size()
	var lines := []
	lines.append("bench %s: %dx%d, %d frames over %.0f s: average %.0f fps, 1%% low %.0f fps, worst frame %.1f ms, %.2f km ridden" % [
		world_name, size.x, size.y, n, total, n / total, 1.0 / low, f[n - 1] * 1000.0, rider.odometer / 1000.0])
	lines.append("  video memory %.0f MB (textures %.0f, buffers %.0f), RAM %.0f MB, %d draw calls, %.1f M primitives in the last frame" % [
		Performance.get_monitor(Performance.RENDER_VIDEO_MEM_USED) / 1048576.0,
		Performance.get_monitor(Performance.RENDER_TEXTURE_MEM_USED) / 1048576.0,
		Performance.get_monitor(Performance.RENDER_BUFFER_MEM_USED) / 1048576.0,
		Performance.get_monitor(Performance.MEMORY_STATIC) / 1048576.0,
		Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME),
		Performance.get_monitor(Performance.RENDER_TOTAL_PRIMITIVES_IN_FRAME) / 1e6])
	lines.append("  detail (%s, auto %s): %s" % [lod.quality, "on" if lod.auto else "off", lod.summary()])
	lines.append("  GPU %s, %s" % [RenderingServer.get_video_adapter_name(), OS.get_processor_name()])
	var text := "\n".join(lines)
	print(text)
	# also kept in a file, so the result can't scroll away
	var path := OS.get_user_data_dir().path_join("bench.txt")
	var file := FileAccess.open(path, FileAccess.WRITE)
	if file:
		file.store_string(text + "\n")
		file.close()
		print("  saved to ", path)
	get_tree().quit()


func _unhandled_input(event: InputEvent) -> void:
	var key := event as InputEventKey
	if key == null or not key.pressed:
		return
	match key.keycode:
		KEY_ESCAPE:
			get_tree().quit()
		KEY_H:
			hud.visible = not hud.visible
		KEY_L:
			rider.bike_light.visible = not rider.bike_light.visible
		KEY_F3:
			show_fps = not show_fps
		KEY_F4:
			show_lod = not show_lod
			hud.offset_top = -80 if show_lod else -48
		KEY_F2:
			var names := worlds.keys()
			world_name = names[(names.find(world_name) + 1) % names.size()]
			_load_world(0.0)
		KEY_F11:
			var full := DisplayServer.window_get_mode() == DisplayServer.WINDOW_MODE_FULLSCREEN
			DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_WINDOWED if full else DisplayServer.WINDOW_MODE_FULLSCREEN)
		KEY_M, KEY_SPACE:
			if not key.echo:
				_mark()
		KEY_UP:
			manual_power = minf(manual_power + 10.0, 1500.0)
		KEY_DOWN:
			manual_power = maxf(manual_power - 10.0, 0.0)


## Marks the current spot for later investigation (M/Space, or a Click button in
## Sporterlay through PowerLink): saves a screenshot to
## <user data>/marks/<time>.png and appends to marks/marks.txt the world, seed,
## distance, camera and a command line that brings the same view back. Presses
## within 2 s of each other count once (a key held or hit twice by mistake).
func _mark() -> void:
	var now := Time.get_ticks_msec() / 1000.0
	if now - _last_mark < 2.0:
		return
	_last_mark = now
	var dir := OS.get_user_data_dir().path_join("marks")
	DirAccess.make_dir_recursive_absolute(dir)
	var stamp := Time.get_datetime_string_from_system().replace(":", "-").replace("T", "_")
	var png := dir.path_join(stamp + ".png")
	var cam := rider.camera.global_transform
	var eye := cam.origin
	var look := eye - cam.basis.z * 20.0
	var at := rider.distance
	var cam_arg := "%.2f,%.2f,%.2f,%.2f,%.2f,%.2f" % [eye.x, eye.y, eye.z, look.x, look.y, look.z]
	var base := "godot --path world/godot -- --world=%s --seed=%d --size=1920x1080" % [world_name, seed]
	var lines := [
		"%s  %s seed %d at %.0f m (odometer %.2f km), %.1f km/h, %d fps" % [
			stamp, world_name, seed, at, rider.odometer / 1000.0, rider.speed * 3.6, Engine.get_frames_per_second()],
		"  screenshot  %s" % png,
		"  ride view   %s --at=%.0f --shot=out.png" % [base, at],
		"  exact view  %s --at=%.0f --cam=%s --shot=out.png" % [base, at, cam_arg],
		"  detail      %s" % lod.summary().replace("\n", " | "),
		""]
	var path := dir.path_join("marks.txt")
	var file := FileAccess.open(path, FileAccess.READ_WRITE if FileAccess.file_exists(path) else FileAccess.WRITE)
	if file:
		file.seek_end()
		file.store_string("\n".join(lines) + "\n")
		file.close()
	# PNG encoding takes a while at 1080p: do it off the render thread
	var image := get_viewport().get_texture().get_image()
	WorkerThreadPool.add_task(func() -> void: image.save_png(png))
	print("marked ", lines[0])
	_flash = "Marked %.2f km for later" % (at / 1000.0)
	_flash_left = 3.0


func _args() -> Dictionary:
	var out := {}
	for a in OS.get_cmdline_args() + OS.get_cmdline_user_args():
		if a.begins_with("--") and "=" in a:
			var kv := a.substr(2).split("=", true, 1)
			out[kv[0]] = kv[1]
	return out
