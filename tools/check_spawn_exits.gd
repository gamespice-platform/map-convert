extends SceneTree

## Fails when a solid prop blocks a spawn exit of a converted world, with the collision the game itself builds.
## A spawn exit is a solid func_door with a spawn within [constant NEAR] metres. A player-sized box is walked through
## the doorway (the door itself left out, as it opens) against the world brushes alone and then with
## [method GSMapBspMesh.build_prop_collision] added: a door the brushes leave passable and the props close is a failure.
## Run inside a project that has the gs_map addon, on an imported copy of the worlds with their model store:
##   godot --headless --path <project> --script check_spawn_exits.gd -- <world prefix> [<world prefix> ...]
## A prefix is worlds/<id>/<id>. Exit 1 when any exit is sealed, 2 when a world cannot be read.

const NEAR := 16.0
const BODY := Vector3(0.6, 1.4, 0.6)
const STEP_UP := 0.35
const REACH := 1.2
const WORLD_LAYER := 1
const PROP_LAYER := 2


func _initialize() -> void:
	_run.call_deferred()


func _run() -> void:
	var failed := 0
	var broken := 0
	for prefix in OS.get_cmdline_user_args():
		var res := GSMapBspMesh.load_prefix(prefix)
		if not res.ok:
			print("BROKEN %s: cannot load" % prefix)
			broken += 1
			continue
		var n: int = await _check(prefix.get_file(), res.value)
		failed += n
	print("check_spawn_exits: %d sealed exit(s), %d unreadable world(s)" % [failed, broken])
	quit(2 if broken > 0 else (1 if failed > 0 else 0))


func _check(id: String, mesh: GSMapBspMesh) -> int:
	var doors: Array[Dictionary] = []
	var spawns: Array = mesh.manifest.get("spawns", [])
	for m: Dictionary in mesh.manifest.get("movers", []):
		if not str(m.get("classname", "")).begins_with("func_door") or not bool(m.get("solid", true)) or not m.has("mins"):
			continue
		var lo := _v(m["mins"])
		var hi := _v(m["maxs"])
		# trapdoors and shutters too low or narrow to walk through are not exits
		if hi.y - lo.y < BODY.y or maxf(hi.x - lo.x, hi.z - lo.z) < BODY.x + 0.2:
			continue
		var centre := (lo + hi) * 0.5
		for s: Dictionary in spawns:
			if _v(s.get("position", s.get("at", s.get("origin", [1e9, 1e9, 1e9])))).distance_to(centre) < NEAR:
				doors.append({"lo": lo, "hi": hi, "name": "%s#%d %s" % [m.get("classname"), int(m.get("entity", -1)), m.get("targetname", "")]})
				break
	if doors.is_empty():
		print("OK %s: no spawn door (%d spawns)" % [id, spawns.size()])
		return 0

	var world := StaticBody3D.new()
	world.collision_layer = WORLD_LAYER
	for h: Dictionary in mesh.hull_shapes(0):
		var cs := CollisionShape3D.new()
		cs.shape = h["shape"]
		world.add_child(cs)
	root.add_child(world)
	var props := mesh.build_prop_collision()
	if props != null:
		props.collision_layer = PROP_LAYER
		root.add_child(props)
	for i in 3:
		await physics_frame
	var space := root.world_3d.direct_space_state

	var sealed := 0
	for d in doors:
		var lo: Vector3 = d["lo"]
		var hi: Vector3 = d["hi"]
		var thin := 0 if hi.x - lo.x < hi.z - lo.z else 2
		var wide := 2 - thin
		var lanes := 0
		var open_world := 0
		var open_full := 0
		var blockers := {}
		var at := lo[wide] + BODY.x * 0.5 + 0.02
		while at <= hi[wide] - BODY.x * 0.5 - 0.02 or lanes == 0:
			lanes += 1
			var from := (lo + hi) * 0.5
			from[wide] = at
			# the floor in a doorway is often above the door brush's foot: try each height the body still fits under the lintel
			var passed_world := false
			var passed_full := false
			var y := lo.y + STEP_UP
			while y <= maxf(hi.y - BODY.y, lo.y + STEP_UP) + 0.001 and not passed_full:
				from.y = y + BODY.y * 0.5
				if _walk(space, from, thin, WORLD_LAYER, {}):
					passed_world = true
					passed_full = _walk(space, from, thin, WORLD_LAYER | PROP_LAYER, blockers)
				y += 0.1
			open_world += int(passed_world)
			open_full += int(passed_full)
			at += 0.15
		var verdict := "OK"
		if open_world == 0:
			verdict = "NOTE brushes alone block"
		elif open_full == 0:
			verdict = "SEALED"
			sealed += 1
		if verdict != "OK" or open_full < open_world:
			print("%s %s %s: lanes %d, past brushes %d, past props %d, props hit %s" % [
					verdict if verdict != "OK" else "NARROWED", id, d["name"], lanes, open_world, open_full,
					_names(mesh, blockers)])
	print("%s %s: %d spawn door(s), %d sealed" % ["FAIL" if sealed > 0 else "OK", id, doors.size(), sealed])
	world.free()
	if props != null:
		props.free()
	return sealed


## Whether the body crosses the doorway along [param axis]; prop shapes it meets are collected in [param blockers].
func _walk(space: PhysicsDirectSpaceState3D, centre: Vector3, axis: int, mask: int, blockers: Dictionary) -> bool:
	var shape := BoxShape3D.new()
	shape.size = BODY
	var q := PhysicsShapeQueryParameters3D.new()
	q.shape = shape
	q.collision_mask = mask
	var step := -REACH
	while step <= REACH + 0.001:
		var p := centre
		p[axis] += step
		q.transform = Transform3D(Basis.IDENTITY, p)
		var hits := space.intersect_shape(q, 8)
		if not hits.is_empty():
			for h in hits:
				var body := h["collider"] as StaticBody3D
				if body.collision_layer == PROP_LAYER:
					blockers[(body.get_child(int(h["shape"])) as CollisionShape3D).position] = true
			return false
		step += 0.15
	return true


func _names(mesh: GSMapBspMesh, blockers: Dictionary) -> String:
	var out := {}
	for pos: Vector3 in blockers:
		var best := "?"
		var dist := INF
		for r: Dictionary in mesh.manifest.get("props", []):
			var b: Dictionary = r.get("collide", r.get("bounds", r))
			var d := pos.distance_to(_v(b.get("at", r.get("at", [0, 0, 0]))))
			if d < dist and int(r.get("solid", 0)) in GSMapBspMesh.SOLID_BOX:
				dist = d
				best = "%s as %s" % [str(r.get("model", "?")).get_file(), r.get("stand_in", "box")]
		out[best] = int(out.get(best, 0)) + 1
	return str(out)


static func _v(a: Variant) -> Vector3:
	var l := a as Array
	return Vector3(l[0], l[1], l[2])
