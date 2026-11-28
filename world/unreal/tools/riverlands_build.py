"""Builds the Riverlands level in the Unreal editor from riverlands_prep.py's output.

Run headless (tools/riverlands_build.sh does this):

    UnrealEditor SporterlayWorld.uproject -ExecutePythonScript="tools/riverlands_build.py" \
        -RenderOffscreen -unattended -nosplash

Settings come from the environment: RIVERLANDS_DIR (the prep output, default
Generated/riverlands-7) and RIVERLANDS_MAP (default /Game/Riverlands/Riverlands).

It makes, replacing what's there:
- the level, from the engine's default template (sun, sky atmosphere, sky light, height fog),
  without its floor; the sun turned to the Godot world's sun;
- two landscapes: the 1 m core with eight paint layers, and the 5 m far land under it;
- placeholder materials (plain colours per paint layer, water, road) in /Game/Riverlands/Materials;
- the water sheet as a static mesh;
- the RideRoute along the road (every 10 m) and a TreeField with every tree.
Then it saves everything and quits.
"""

import json
import os
import time

import unreal

PROJECT = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir())
DATA = os.environ.get("RIVERLANDS_DIR", os.path.join(PROJECT, "Generated", "riverlands-7"))
MAP = os.environ.get("RIVERLANDS_MAP", "/Game/Riverlands/Riverlands")
ASSETS = "/Game/Riverlands"
MATS = ASSETS + "/Materials"
TEMPLATE = "/Engine/Maps/Templates/Template_Default"
ROAD_POINT_EVERY = 5   # road.csv points (2 m apart) per spline point

# placeholder colours (linear) for the paint layers, until real materials replace them
LAYER_COLOURS = {
    "Grass": (0.16, 0.24, 0.06), "Forest": (0.12, 0.08, 0.035), "Heath": (0.32, 0.24, 0.10),
    "Wet": (0.10, 0.16, 0.05), "Rock": (0.24, 0.22, 0.20), "Scree": (0.30, 0.28, 0.24),
    "Dirt": (0.26, 0.19, 0.11), "Snow": (0.85, 0.87, 0.90),
}

assets = unreal.AssetToolsHelpers.get_asset_tools()
mel = unreal.MaterialEditingLibrary
eal = unreal.EditorAssetLibrary
actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
levels = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
land_sub = unreal.get_editor_subsystem(unreal.LandscapeEditorSubsystem)
T0 = time.time()


def log(msg):
    unreal.log(f"[riverlands {time.time() - T0:6.1f} s] {msg}")


def fresh(path, cls, factory):
    """Creates an asset, deleting one that's already there."""
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    folder, name = path.rsplit("/", 1)
    return assets.create_asset(name, folder, cls, factory)


def plain_material(path, colour, roughness, specular=0.5):
    m = fresh(path, unreal.Material, unreal.MaterialFactoryNew())
    c = mel.create_material_expression(m, unreal.MaterialExpressionConstant3Vector, -400, 0)
    c.set_editor_property("constant", unreal.LinearColor(*colour, 1.0))
    mel.connect_material_property(c, "", unreal.MaterialProperty.MP_BASE_COLOR)
    r = mel.create_material_expression(m, unreal.MaterialExpressionConstant, -400, 200)
    r.set_editor_property("r", roughness)
    mel.connect_material_property(r, "", unreal.MaterialProperty.MP_ROUGHNESS)
    s = mel.create_material_expression(m, unreal.MaterialExpressionConstant, -400, 300)
    s.set_editor_property("r", specular)
    mel.connect_material_property(s, "", unreal.MaterialProperty.MP_SPECULAR)
    mel.recompile_material(m)
    return m


def landscape_material(path, layers):
    """Weight-blended paint layers, each a plain colour (ConstLayerInput) for now."""
    m = fresh(path, unreal.Material, unreal.MaterialFactoryNew())
    blend = mel.create_material_expression(m, unreal.MaterialExpressionLandscapeLayerBlend, -500, 0)
    inputs = []
    for name in layers:
        b = unreal.LayerBlendInput()
        b.set_editor_property("layer_name", name)
        b.set_editor_property("blend_type", unreal.LandscapeLayerBlendType.LB_WEIGHT_BLEND)
        b.set_editor_property("const_layer_input", unreal.Vector(*LAYER_COLOURS[name]))
        b.set_editor_property("preview_weight", 1.0 if name == "Grass" else 0.0)
        inputs.append(b)
    blend.set_editor_property("layers", inputs)
    mel.connect_material_property(blend, "", unreal.MaterialProperty.MP_BASE_COLOR)
    r = mel.create_material_expression(m, unreal.MaterialExpressionConstant, -500, 300)
    r.set_editor_property("r", 0.92)
    mel.connect_material_property(r, "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.recompile_material(m)
    return m


def new_level():
    folder = MAP.rsplit("/", 1)[0]
    if eal.does_asset_exist(MAP):
        eal.delete_asset(MAP)
    eal.make_directory(folder)
    if not levels.new_level_from_template(MAP, TEMPLATE):
        raise RuntimeError(f"couldn't make {MAP} from {TEMPLATE}")
    for a in actors.get_all_level_actors():
        if isinstance(a, unreal.StaticMeshActor):   # the template's floor
            actors.destroy_actor(a)
    log(f"level {MAP}")


def aim_sun(info):
    # Godot's sun_dir points towards the sun; the light shines the other way
    d = info["sun_dir_unreal"]
    rot = unreal.MathLibrary.make_rot_from_x(unreal.Vector(-d[0], -d[1], -d[2]))
    for a in actors.get_all_level_actors():
        if isinstance(a, unreal.DirectionalLight):
            a.set_actor_rotation(rot, False)
            log(f"sun at pitch {rot.pitch:.0f}, yaw {rot.yaw:.0f}")


def make_landscape(spec, material, label):
    n = spec["size"]
    q = spec["quads_per_section"]
    comps = (n - 1) // q
    sx, sy, sz = spec["scale"]
    half = (n - 1) * sx / 2.0
    loc = spec["location_cm"]
    centre = unreal.Vector(loc[0] + half, loc[1] + half, loc[2])
    ls = land_sub.create_landscape(centre, unreal.Rotator(0, 0, 0), unreal.Vector(sx, sy, sz),
                                   unreal.IntPoint(comps, comps), 1, q, material)
    ls.set_actor_label(label)
    land_sub.import_heightmap_from_file(ls, "Layer", os.path.join(DATA, spec["file"]))
    log(f"{label}: {n} x {n}, {sx / 100:g} m, {comps} x {comps} components")
    return ls


def paint(ls, layers, folder):
    for name in layers:
        info_path = f"{folder}/{name}_LayerInfo"
        if eal.does_asset_exist(info_path):
            eal.delete_asset(info_path)
        li = land_sub.create_target_layer_info(name, folder)
        if name not in [str(x) for x in land_sub.get_target_layer_names(ls)]:
            land_sub.add_target_layer(ls, name, li)
        else:
            land_sub.set_target_layer_info(ls, name, li)
        land_sub.import_weightmap_from_file(ls, "Layer", name, os.path.join(DATA, "layers", f"{name}.png"))
        eal.save_loaded_asset(li)
    log(f"painted {len(layers)} layers")


def road(info, material):
    pts = []
    with open(os.path.join(DATA, info["road"])) as f:
        next(f)
        for k, line in enumerate(f):
            if k % ROAD_POINT_EVERY == 0:
                x, y, z, _b = line.split(",")
                pts.append(unreal.Vector(float(x), float(y), float(z)))
    r = actors.spawn_actor_from_class(unreal.RideRoute, unreal.Vector(0, 0, 0))
    r.set_actor_label("RideRoute")
    r.set_editor_property("road_width", info["road_half_width_m"] * 200.0)
    r.set_editor_property("road_material", material)
    r.set_points(pts, True)
    log(f"road: {len(pts)} spline points")


def water(info, material):
    mesh = unreal.WorldTools.mesh_from_buffers(os.path.join(DATA, info["water_verts"]),
                                              os.path.join(DATA, info["water_tris"]),
                                              f"{ASSETS}/Water", material, 1000.0)
    eal.save_loaded_asset(mesh)
    a = actors.spawn_actor_from_object(mesh, unreal.Vector(0, 0, 0))
    a.set_actor_label("Water")
    a.static_mesh_component.set_editor_property("cast_shadow", False)
    log("water")


def trees(info):
    t = actors.spawn_actor_from_class(unreal.TreeField, unreal.Vector(0, 0, 0))
    t.set_actor_label("Trees")
    t.set_editor_property("csv_file", os.path.join(DATA, info["trees"]))
    t.rebuild()
    log(f"trees: {t.get_tree_count()}")


def main():
    info = json.load(open(os.path.join(DATA, "landscape.json")))
    eal.make_directory(MATS)
    new_level()
    aim_sun(info)
    ground = landscape_material(f"{MATS}/M_Ground", info["layers"])
    far_mat = plain_material(f"{MATS}/M_FarLand", LAYER_COLOURS["Grass"], 0.95)
    core = make_landscape(info["core"], ground, "Landscape_Core")
    paint(core, info["layers"], f"{ASSETS}/Layers")
    make_landscape(info["far"], far_mat, "Landscape_Far")
    road(info, plain_material(f"{MATS}/M_Road", (0.05, 0.05, 0.05), 0.75))
    water(info, plain_material(f"{MATS}/M_Water", (0.01, 0.03, 0.04), 0.03, 1.0))
    trees(info)
    levels.save_current_level()
    eal.save_directory(ASSETS, only_if_is_dirty=True, recursive=True)
    log("saved")


try:
    main()
except Exception as e:   # make a failure visible in the log, then still quit
    unreal.log_error(f"[riverlands] FAILED: {e!r}")
    import traceback
    unreal.log_error(traceback.format_exc())
finally:
    if os.environ.get("RIVERLANDS_KEEP_OPEN") != "1":
        unreal.SystemLibrary.quit_editor()
