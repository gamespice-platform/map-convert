extends Node

## Prints the boxes a converted world's solid props collide as, one `PROPBOX {...}` line per prop, for
## `bake_prop_hulls.py` to put in a game manifest's hull table. The boxes are the ones gs-map's
## [method GSMapBspMesh.build_prop_collision] makes, with its 6 m limit lifted to [constant MAX_SIDE]: a train car is
## 12 m long and is what a player walks on, not a room the brushes already cover.
##
## A scene script, so it runs headless wherever a suite does. Copy it and its .tscn into the tools/ of a project that
## has the gs_map addon, with the world under res:// and the library models its licence names under STORE:
## [codeblock]
## godot --headless --path . res://tools/prop_boxes.tscn -- res://worlds_dm/<id>/<id> [--store=res://prop_store]
## [/codeblock]
## Put a .gdignore in the store: the models are read as files, never imported. A solid model that does not load fails the run (exit 1): a prop is never left out without a word.

const MAX_SIDE := 16.0

## Whether each stand-in loaded, so a map's hundredth crate is not read twice more.
var _known := {}


func _ready() -> void:
	var store := "res://prop_store"
	var failed := 0
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("--store="):
			store = arg.trim_prefix("--store=")
	GSMapBspMesh.solid_max_side = MAX_SIDE
	# Only shapes are read here, so no level of detail and no texture work.
	GSMapBspMesh.model_lod_min_tris = 1 << 40
	GSMapBspMesh.model_texture_max = -1
	for arg in OS.get_cmdline_user_args():
		if not arg.begins_with("--"):
			var bad := _print_boxes(arg, ProjectSettings.globalize_path(store))
			print("PROPBOXES id=%s failed=%d" % [arg.get_file(), bad])
			failed += bad
	print("PROPBOXES failed=%d" % failed)
	get_tree().quit(1 if failed > 0 else 0)


## Prints every solid prop of the world at [param prefix]. Returns how many could not be measured.
func _print_boxes(prefix: String, store: String) -> int:
	var read: GSResult = GSMapBspMesh.load_prefix(prefix)
	if not read.ok:
		printerr("prop_boxes: %s: %s" % [prefix, read.error.message])
		return 1

	var mesh := read.value as GSMapBspMesh
	mesh.model_library = store
	var props: Array = mesh.manifest.get("props", [])
	var bad := 0

	for i in props.size():
		var rec: Dictionary = props[i]
		if not int(rec.get("solid", 0)) in GSMapBspMesh.SOLID_BOX:
			continue
		if not _loads(mesh, rec):
			printerr("prop_boxes: %s: prop %d (%s) does not load" % [prefix.get_file(), i, rec.get("stand_in", "")])
			bad += 1
			continue

		# One prop at a time, so each box is known to be this prop's.
		# The boxes of a simulated prop are wanted too: a game without the simulation keeps them.
		var still := rec.duplicate()
		still.erase("phys")
		mesh.manifest["props"] = [still]
		var body := mesh.build_prop_collision()
		var boxes := []
		if body != null:
			for child in body.get_children():
				var cs := child as CollisionShape3D
				var t := cs.transform
				boxes.append([_row((cs.shape as BoxShape3D).size), _row(t.origin), _row(t.basis.x), _row(t.basis.y), _row(t.basis.z)])
			body.free()
		print("PROPBOX %s" % JSON.stringify({"id": prefix.get_file(), "prop": i, "boxes": boxes}))

	mesh.manifest["props"] = props
	return bad


## Whether the prop's library model can be read; a record that carries its own box needs none.
func _loads(mesh: GSMapBspMesh, rec: Dictionary) -> bool:
	if rec.has("box") or rec.has("collide"):
		return true
	# A stand-in the addon itself ships ("radio", "vehicles/sedan"). The game never draws a proxy box for one, so
	# build_prop_collision() gives its real box, or nothing where the game draws nothing.
	if not str(rec.get("stand_in", "")).begins_with("lib/"):
		return true
	var id := str(rec.get("stand_in", ""))
	if not _known.has(id):
		var model: Node3D = mesh.call(&"_library_model", id)
		_known[id] = model != null
		if model != null:
			model.free()
	return _known[id]


static func _row(v: Vector3) -> Array:
	return [snappedf(v.x, 0.0001), snappedf(v.y, 0.0001), snappedf(v.z, 0.0001)]
