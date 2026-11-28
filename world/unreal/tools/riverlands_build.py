"""Builds the Riverlands level in the Unreal editor from riverlands_prep.py's output.

Run headless (tools/riverlands_build.sh does this):

    UnrealEditor SporterlayWorld.uproject -ExecutePythonScript="tools/riverlands_build.py" \
        -RenderOffscreen -unattended -nosplash

Settings come from the environment: RIVERLANDS_DIR (the prep output, default
Generated/riverlands-7) and RIVERLANDS_MAP (default /Game/Riverlands/Riverlands).

It makes, replacing what's there:
- the level (opened, or made from the engine's default template: sun, sky atmosphere, sky
  light, height fog), cleared of what an earlier run built; the sun turned to the Godot sun;
- two landscapes: the 1 m core with eight paint layers, and the 5 m far land under it;
- the ground material from Megascans surfaces per paint layer (plain colours where one is
  missing), landscape grass from the Megascans plants, asphalt on the road, all in
  /Game/Riverlands/Materials;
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


# --- Megascans ground ----------------------------------------------------------
# Paint layer -> Megascans surface (Content/Fab, added through Fab; not in git). Missing
# surfaces fall back to the plain colour above.
MS = "/Game/Fab/Megascans"
SURFACES = {
    "Grass": "Surfaces/Wild_Grass_oilpd0/Medium/oilpd0_tier_2/Textures/T_oilpd0_2K",
    "Forest": "Surfaces/Forest_Floor_sfjmafua/Medium/sfjmafua_tier_2/Textures/T_sfjmafua_2K",
    "Heath": "Surfaces/Dried_Grass_On_Moss_sb0hz1p0/Medium/sb0hz1p0_tier_2/Textures/T_sb0hz1p0_2K",
    "Wet": "Surfaces/Forest_Moss_tjjoabyr/Medium/tjjoabyr_tier_2/Textures/T_tjjoabyr_2K",
    "Rock": "Surfaces/Rock_Cliff_sisofg3a/Medium/sisofg3a_tier_2/Textures/T_sisofg3a_2K",
    "Scree": "3D/Tundra_Rocky_Ground_vjepbafmw/Medium/vjepbafmw_tier_2/Textures/T_vjepbafmw_2K",
    "Dirt": "Surfaces/Forest_Floor_whegfh0/Medium/whegfh0_tier_2/Textures/T_whegfh0_2K",
}
ROAD_SURFACE = "Surfaces/Asphalt_Road_rltw3fp0/Medium/rltw3fp0_tier_2/Textures/T_rltw3fp0_2K"
NEAR_TILE_M = {"Grass": 3.0, "Forest": 3.0, "Heath": 3.0, "Wet": 3.0, "Rock": 6.0, "Scree": 4.0, "Dirt": 3.0}
FAR_TILE_M = 23.0          # a second, larger tiling blended in with distance hides repeats
FAR_BLEND_CM = (1500.0, 6000.0)

# grass on the landscape, spawned around the camera from the paint layers
PLANTS = "/Game/Fab/Megascans/Plants"
GRASS = {
    # layer: [(mesh path without _VarX, variants, density per 10 m², scale range, end cull m)]
    "Grass": [("Wild_Grass_sjliZ/Medium/sjliZ_tier_2/StaticMeshes/SM_sjliZ", "ABCDE", 220, (0.8, 1.3), 90),
              ("Rough_Meadow_Grass_skFjJ/Medium/skFjJ_tier_2/StaticMeshes/SM_skFjJ", "ABCDE", 60, (0.8, 1.2), 90)],
    "Heath": [("Grass_Clumps_rbojr/Medium/rbojr_tier_2/StaticMeshes/SM_rbojr", "ABCDE", 80, (0.7, 1.1), 80)],
    "Wet": [("Wild_Grass_vlkhcbxia/Medium/vlkhcbxia_tier_2/StaticMeshes/SM_vlkhcbxia", "ABCDEFGH", 160, (0.9, 1.4), 80)],
    "Forest": [("Grass_Clumps_qmBr2/Medium/qmBr2_tier_2/StaticMeshes/SM_qmBr2", "ABCDE", 25, (0.7, 1.0), 70)],
}


def load(path):
    return unreal.load_asset(path) if eal.does_asset_exist(path) else None


def tex_sample(m, tex, kind, uv, x, y):
    """A texture sample with a shared (wrap) sampler, so the many layers don't run out of
    samplers. kind: colour, normal or masks (packed ORM)."""
    t = mel.create_material_expression(m, unreal.MaterialExpressionTextureSample, x, y)
    t.set_editor_property("texture", tex)
    vt = tex.get_editor_property("virtual_texture_streaming")
    st = unreal.MaterialSamplerType
    types = {"colour": (st.SAMPLERTYPE_COLOR, st.SAMPLERTYPE_VIRTUAL_COLOR),
             "normal": (st.SAMPLERTYPE_NORMAL, st.SAMPLERTYPE_VIRTUAL_NORMAL),
             "masks": (st.SAMPLERTYPE_MASKS, st.SAMPLERTYPE_VIRTUAL_MASKS)}
    t.set_editor_property("sampler_type", types[kind][1 if vt else 0])
    t.set_editor_property("sampler_source", unreal.SamplerSourceMode.SSM_WRAP_WORLD_GROUP_SETTINGS)
    mel.connect_material_expressions(uv, "", t, "UVs")
    return t


CORE_STEP_M = 1.0   # the core landscape's quad size; layer coordinates count in quads


def coords(m, metres, x, y):
    c = mel.create_material_expression(m, unreal.MaterialExpressionLandscapeLayerCoords, x, y)
    c.set_editor_property("mapping_scale", metres / CORE_STEP_M)
    return c


def layer_blend(m, layers, x, y):
    b = mel.create_material_expression(m, unreal.MaterialExpressionLandscapeLayerBlend, x, y)
    inputs = []
    for name in layers:
        li = unreal.LayerBlendInput()
        li.set_editor_property("layer_name", name)
        li.set_editor_property("blend_type", unreal.LandscapeLayerBlendType.LB_WEIGHT_BLEND)
        li.set_editor_property("const_layer_input", unreal.Vector(*LAYER_COLOURS[name]))
        li.set_editor_property("preview_weight", 1.0 if name == "Grass" else 0.0)
        inputs.append(li)
    b.set_editor_property("layers", inputs)
    return b


def megascans_ground(path, layers, grass_types):
    """Landscape material: per paint layer the Megascans albedo (near and far tiling,
    blended by distance), normal and ORM, weight-blended; grass output for the grass types."""
    m = fresh(path, unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("use_material_attributes", False)
    depth = mel.create_material_expression(m, unreal.MaterialExpressionPixelDepth, -2600, -600)
    sub = mel.create_material_expression(m, unreal.MaterialExpressionSubtract, -2400, -600)
    sub.set_editor_property("const_b", FAR_BLEND_CM[0])
    mel.connect_material_expressions(depth, "", sub, "A")
    mul = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, -2250, -600)
    mul.set_editor_property("const_b", 1.0 / (FAR_BLEND_CM[1] - FAR_BLEND_CM[0]))
    mel.connect_material_expressions(sub, "", mul, "A")
    far_t = mel.create_material_expression(m, unreal.MaterialExpressionSaturate, -2100, -600)
    mel.connect_material_expressions(mul, "", far_t, "")
    far_uv = coords(m, FAR_TILE_M, -2600, -400)

    colour = layer_blend(m, layers, -300, -200)
    normal = layer_blend(m, layers, -300, 200)
    orm = layer_blend(m, layers, -300, 600)
    used = 0
    for k, name in enumerate(layers):
        base = SURFACES.get(name)
        b, n, o = (load(f"{MS}/{base}_{c}") for c in ("B", "N", "ORM")) if base else (None, None, None)
        if not (b and n and o):
            continue
        y = -1200 + k * 450
        uv = coords(m, NEAR_TILE_M.get(name, 3.0), -2000, y)
        near = tex_sample(m, b, "colour", uv, -1700, y)
        far = tex_sample(m, b, "colour", far_uv, -1700, y + 150)
        mix = mel.create_material_expression(m, unreal.MaterialExpressionLinearInterpolate, -1400, y)
        mel.connect_material_expressions(near, "RGB", mix, "A")
        mel.connect_material_expressions(far, "RGB", mix, "B")
        mel.connect_material_expressions(far_t, "", mix, "Alpha")
        mel.connect_material_expressions(mix, "", colour, f"Layer {name}")
        nt = tex_sample(m, n, "normal", uv, -1100, y)
        mel.connect_material_expressions(nt, "RGB", normal, f"Layer {name}")
        ot = tex_sample(m, o, "masks", uv, -1100, y + 150)
        mel.connect_material_expressions(ot, "RGB", orm, f"Layer {name}")
        used += 1
    mel.connect_material_property(colour, "", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.connect_material_property(normal, "", unreal.MaterialProperty.MP_NORMAL)
    # ORM: R occlusion, G roughness, B metallic
    for ch, prop in (("R", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION), ("G", unreal.MaterialProperty.MP_ROUGHNESS)):
        mask = mel.create_material_expression(m, unreal.MaterialExpressionComponentMask, 0, 600 + (0 if ch == "R" else 120))
        mask.set_editor_property("r", ch == "R")
        mask.set_editor_property("g", ch == "G")
        mel.connect_material_expressions(orm, "", mask, "")
        mel.connect_material_property(mask, "", prop)

    if grass_types:
        out = mel.create_material_expression(m, unreal.MaterialExpressionLandscapeGrassOutput, 0, 1000)
        gi = []
        for name, gt in grass_types.items():
            g = unreal.GrassInput()
            g.set_editor_property("name", name)
            g.set_editor_property("grass_type", gt)
            gi.append(g)
        out.set_editor_property("grass_types", gi)
        for k, name in enumerate(grass_types):
            ls = mel.create_material_expression(m, unreal.MaterialExpressionLandscapeLayerSample, -300, 1000 + k * 120)
            ls.set_editor_property("parameter_name", name)
            mel.connect_material_expressions(ls, "", out, name)
    mel.recompile_material(m)
    log(f"ground material: {used} Megascans layers, {len(grass_types)} grass types")
    return m


def allow_instancing(mesh):
    """Megascans plant materials come without the instanced-mesh usage flag; the editor adds
    it when you place one by hand, a cooked or -game run can't, and falls back to grey."""
    for slot in mesh.get_editor_property("static_materials"):
        mi = slot.get_editor_property("material_interface")
        base = mi.get_base_material() if mi else None
        if base and not base.get_editor_property("used_with_instanced_static_meshes"):
            base.set_editor_property("used_with_instanced_static_meshes", True)
            mel.recompile_material(base)
            eal.save_loaded_asset(base)
            log(f"instancing allowed on {base.get_path_name()}")


def grass_types():
    out = {}
    for layer, kinds in GRASS.items():
        varieties = []
        for folder, variants, density, scale, cull_m in kinds:
            meshes = [m for m in (load(f"{PLANTS}/{folder}_Var{v}") for v in variants) if m]
            for mesh in meshes:
                allow_instancing(mesh)
                g = unreal.GrassVariety()
                g.set_editor_property("grass_mesh", mesh)
                g.set_editor_property("grass_density", unreal.PerPlatformFloat(default=density / len(meshes)))
                g.set_editor_property("start_cull_distance", unreal.PerPlatformInt(default=int(cull_m * 60)))
                g.set_editor_property("end_cull_distance", unreal.PerPlatformInt(default=int(cull_m * 100)))
                g.set_editor_property("scaling", unreal.GrassScaling.UNIFORM)
                g.set_editor_property("scale_x", unreal.FloatInterval(scale[0], scale[1]))
                g.set_editor_property("random_rotation", True)
                g.set_editor_property("align_to_surface", True)
                g.set_editor_property("cast_dynamic_shadow", False)
                varieties.append(g)
        if not varieties:
            continue
        gt = fresh(f"{MATS}/GT_{layer}", unreal.LandscapeGrassType, unreal.LandscapeGrassTypeFactory())
        gt.set_editor_property("grass_varieties", varieties)
        eal.save_loaded_asset(gt)
        out[layer] = gt
    log(f"grass types: {', '.join(out)}")
    return out


def road_material(path):
    """Asphalt projected from above in world space (the road meshes' own UVs stretch
    along each 10 m piece)."""
    b, n, o = (load(f"{MS}/{ROAD_SURFACE}_{c}") for c in ("B", "N", "ORM"))
    if not (b and n and o):
        return plain_material(path, (0.05, 0.05, 0.05), 0.75)
    m = fresh(path, unreal.Material, unreal.MaterialFactoryNew())
    wp = mel.create_material_expression(m, unreal.MaterialExpressionWorldPosition, -1400, 0)
    xy = mel.create_material_expression(m, unreal.MaterialExpressionComponentMask, -1250, 0)
    xy.set_editor_property("r", True)
    xy.set_editor_property("g", True)
    mel.connect_material_expressions(wp, "", xy, "")
    sc = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, -1100, 0)
    sc.set_editor_property("const_b", 1.0 / 400.0)
    mel.connect_material_expressions(xy, "", sc, "A")
    bt = tex_sample(m, b, "colour", sc, -800, -200)
    nt = tex_sample(m, n, "normal", sc, -800, 100)
    ot = tex_sample(m, o, "masks", sc, -800, 400)
    mel.connect_material_property(bt, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.connect_material_property(nt, "RGB", unreal.MaterialProperty.MP_NORMAL)
    mel.connect_material_property(ot, "R", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)
    mel.connect_material_property(ot, "G", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.recompile_material(m)
    return m


def new_level():
    """Opens the level, or makes it from the engine template (sun, sky atmosphere, sky light,
    height fog). Everything this script builds is removed first; the sky and lights stay."""
    if eal.does_asset_exist(MAP):
        levels.load_level(MAP)
    else:
        eal.make_directory(MAP.rsplit("/", 1)[0])
        if not levels.new_level_from_template(MAP, TEMPLATE):
            raise RuntimeError(f"couldn't make {MAP} from {TEMPLATE}")
    ours = (unreal.LandscapeProxy, unreal.StaticMeshActor, unreal.RideRoute, unreal.TreeField)
    gone = [a for a in actors.get_all_level_actors() if isinstance(a, ours)]
    for a in gone:   # the template's floor is a StaticMeshActor too
        actors.destroy_actor(a)
    log(f"level {MAP} ({len(gone)} old actors removed)")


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


def paint(ls, layers, folder, subdir="layers"):
    for name in layers:
        li = load(f"{folder}/{name}_LayerInfo") or land_sub.create_target_layer_info(name, folder)
        if name not in [str(x) for x in land_sub.get_target_layer_names(ls)]:
            land_sub.add_target_layer(ls, name, li)
        else:
            land_sub.set_target_layer_info(ls, name, li)
        land_sub.import_weightmap_from_file(ls, "Layer", name, os.path.join(DATA, subdir, f"{name}.png"))
        eal.save_loaded_asset(li)
    log(f"painted {len(layers)} layers from {subdir}")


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
    unreal.AssetRegistryHelpers.get_asset_registry().search_all_assets(True)   # wait for the scan
    info = json.load(open(os.path.join(DATA, "landscape.json")))
    eal.make_directory(MATS)
    new_level()
    aim_sun(info)
    global CORE_STEP_M
    CORE_STEP_M = info["core"]["step_m"]
    ground = megascans_ground(f"{MATS}/M_Ground", info["layers"], grass_types())
    core = make_landscape(info["core"], ground, "Landscape_Core")
    paint(core, info["layers"], f"{ASSETS}/Layers")
    far = make_landscape(info["far"], ground, "Landscape_Far")
    paint(far, info["layers"], f"{ASSETS}/Layers", info["far_layers_dir"])
    road(info, road_material(f"{MATS}/M_Road"))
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
