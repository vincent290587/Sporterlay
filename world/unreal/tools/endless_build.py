"""Builds the Unreal Endless level (/Game/Endless/Endless), headless:

    tools/endless_build.sh

Unlike the other levels there's nothing to export or bake: the world is generated while you
ride by AEndlessWorld (Source/SporterlayWorld/EndlessWorld.*, a C++ port of the Godot world's
generator in scripts/worlds/endless). This script only sets the level up: the template's sky
and lights, Riverlands' post process and haze, the ground and road materials, and the
EndlessWorld actor. The seed is the actor's (7), or -seed= on the command line.
"""

import math
import os
import sys

import unreal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import riverlands_build as rb   # noqa: E402  (shared: level, materials, post process)

rb.MAP = "/Game/Endless/Endless"
rb.ASSETS = "/Game/Endless"
rb.MATS = rb.ASSETS + "/Materials"
ASSETS, MATS = rb.ASSETS, rb.MATS
node, wire, log = rb.node, rb.wire, rb.log
mel, eal, actors = rb.mel, rb.eal, rb.actors
MP = unreal.MaterialProperty

ROAD_HALF_WIDTH_M = 2.6    # Route.HALF_WIDTH
ROAD_SHOULDER_M = 1.2      # AEndlessWorld.RoadShoulder
# the valley's sun (EndlessSky.LOOKS[0]): Godot pitch and yaw of the light's direction
SUN_PITCH, SUN_YAW = -38.0, -35.0

# --- props: the scatter's kinds (EndlessGen.cpp FLand::Scatter, Godot's EndlessScatter) ---
TREES = rb.TREES
PLANTS, M3D = rb.PLANTS, rb.M3D
BROADLEAF = ["Broadleaf_A", "Broadleaf_B", "Broadleaf_C"]
# leaves (linear colour, light through them): Riverlands' autumn, plus the canyon's dusty sage
LEAVES = dict(rb.AUTUMN_LEAVES, sage=((0.16, 0.20, 0.08), (0.30, 0.34, 0.10)))
# grass clumps (riverlands_prep's stylized clumps, in Riverlands' content) in other colours,
# linear tips: Godot's per-biome grass tints at Riverlands' clump brightness
CLUMP_TIPS = {"autumn": ((0.30, 0.20, 0.05), (0.26, 0.12, 0.03)),
              "dry": ((0.34, 0.23, 0.09), (0.38, 0.27, 0.11)),
              "dusk": ((0.05, 0.08, 0.025), (0.07, 0.09, 0.03))}


def plant(folder, letters):
    code = folder.rsplit("_", 1)[1]
    return [f"{PLANTS}/{folder}/Medium/{code}_tier_2/StaticMeshes/SM_{code}_Var{v}" for v in letters]


def clump(kind):
    return f"/Game/Riverlands/Materials/SM_Grass_{kind}"


ROCKS = [rb.ms3d("Granite_Boulder_rjxuY"), rb.ms3d("Nordic_Boulder_vi2gecbmw"), rb.ms3d("Mossy_Forest_Boulder_wgsqdh2"),
         rb.ms3d("Icelandic_Boulder_sjfrI")]
SANDSTONE = [f"{M3D}/Desert_American_Rock_Cliff_Sandstone_Large_01_xgnlfc0/Medium/SM_xgnlfc0_tier_2/StaticMeshes/SM_xgnlfc0_tier_2",
             rb.ms3d("Desert_Western_Cliff_Layered_XL_14_vjrmfb1ab")]
# kind: meshes, height m at scale 1 (the variants are normalised to it), sink m, centred on
# the bounds, cull m, shadows, leaves (slot 1 of the PVE models), clump colour
KINDS = {
    # trees: Riverlands' sizes (ATreeField's species)
    "broad": ([f"{TREES}/SM_{x}" for x in BROADLEAF], 17.0, 0.3, False, 1300, True, None, None),
    "pine": ([f"{TREES}/SM_{x}" for x in ("Pine_A", "Pine_B", "Spruce_A")], 20.0, 0.3, False, 1300, True, None, None),
    "orange": ([f"{TREES}/SM_{x}" for x in BROADLEAF], 17.0, 0.3, False, 1300, True, "orange", None),
    "red": ([f"{TREES}/SM_{x}" for x in BROADLEAF], 17.0, 0.3, False, 1300, True, "red", None),
    "yellow": ([f"{TREES}/SM_{x}" for x in BROADLEAF], 17.0, 0.3, False, 1300, True, "yellow", None),
    "birch": ([f"{TREES}/SM_{x}" for x in ("Birch_A", "Birch_B")], 15.0, 0.3, False, 1300, True, "birch", None),
    "spruce": ([f"{TREES}/SM_{x}" for x in ("Spruce_A", "Spruce_B")], 22.0, 0.3, False, 1300, True, None, None),
    "beech": ([f"{TREES}/SM_{x}" for x in BROADLEAF], 17.0, 0.3, False, 1300, True, None, None),
    "dead": ([f"{TREES}/SM_{x}" for x in ("Broadleaf_C", "Twisted_B")], 12.0, 0.3, False, 1000, True, "bare", None),
    "twisted": ([f"{TREES}/SM_{x}" for x in ("Twisted_A", "Twisted_B")], 9.0, 0.3, False, 1000, True, None, None),
    "juniper": ([f"{TREES}/SM_{x}" for x in ("Twisted_A", "Twisted_B")], 9.0, 0.2, False, 1300, True, "sage", None),
    "bush": ([f"{TREES}/SM_{x}" for x in ("Shrub_A", "Shrub_B")], 1.8, 0.1, False, 500, True, "orange", None),
    "desert_bush": ([f"{TREES}/SM_{x}" for x in ("Shrub_A", "Shrub_B")], 1.3, 0.1, False, 500, True, "sage", None),
    "barrel": (plant("Zamia_Palm_ulrtcjsia", "ABCDE"), 1.1, 0.05, True, 300, True, None, None),
    "pear": (plant("Zamia_Palm_ulrtcjsia", "ABCDE"), 0.9, 0.05, True, 300, True, None, None),
    # rocks: Megascans scans, the scale is the height in m (hoodoos: 5-15 m)
    "hoodoo": (SANDSTONE, 1.0, 0.08, True, 1300, True, None, None),
    "rock": (ROCKS, 1.2, 0.15, True, 1300, True, None, None),
    "sandrock": (SANDSTONE, 1.2, 0.15, True, 1300, True, None, None),
    # by the road: Megascans plants up close, stylized clumps further out
    "grass_short": (plant("Wild_Grass_sjliZ", "ABCDE"), 0.45, 0.02, True, 60, False, None, None),
    "grass_mid": ([clump("average")], 0.6, 0.0, True, 150, False, None, None),
    "grass_tall": ([clump("tall")], 1.1, 0.0, True, 150, False, None, None),
    "flowers_y": (plant("Nasturtium_rijwE", "ABC"), 0.35, 0.02, True, 60, False, None, None),
    "flowers_p": (plant("Native_Violet_ultkcfeja", "ABCDEFGH") + plant("Field_Poppy_vmcobd0ja", "ABCD"), 0.3, 0.02, True, 60, False, None, None),
    "autumn_short": (plant("Grass_Clumps_rbojr", "ABC"), 0.4, 0.02, True, 60, False, None, None),
    "autumn_mid": ([clump("average")], 0.6, 0.0, True, 150, False, None, "autumn"),
    "autumn_tall": ([clump("tall")], 1.1, 0.0, True, 150, False, None, "autumn"),
    "dusk_mid": ([clump("short")], 0.45, 0.0, True, 150, False, None, "dusk"),
    "fern": (plant("Fern_rmAsg", "ABCDEF") + plant("Beech_Fern_vmkpdbeia", "ABCDEFGH"), 0.9, 0.05, True, 80, False, None, None),
    "dry_short": ([clump("short")], 0.4, 0.0, True, 150, False, None, "dry"),
    "dry_tall": ([clump("tall")], 0.9, 0.0, True, 150, False, None, "dry"),
}


def ground_material(path):
    """The tiles' vertex colour (sRGB, as the Godot world paints it) as the base colour."""
    m = rb.fresh(path, unreal.Material, unreal.MaterialFactoryNew())
    vc = node(m, unreal.MaterialExpressionVertexColor, -600, 0)
    lin = node(m, unreal.MaterialExpressionPower, -400, 0)
    wire(m, vc, lin, "Base", "")
    lin.set_editor_property("const_exponent", 2.2)
    mel.connect_material_property(lin, "", MP.MP_BASE_COLOR)
    mel.connect_material_property(rb.scalar(m, 0.95, -400, 200), "", MP.MP_ROUGHNESS)
    mel.connect_material_property(rb.scalar(m, 0.3, -400, 300), "", MP.MP_SPECULAR)
    mel.recompile_material(m)
    return m


def hidden_material():
    m = rb.fresh(f"{MATS}/M_Hidden", unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
    m.set_editor_property("used_with_instanced_static_meshes", True)
    m.set_editor_property("used_with_nanite", True)
    mel.connect_material_property(rb.scalar(m, 0.0, -300, 0), "", MP.MP_OPACITY_MASK)
    mel.recompile_material(m)
    return m


def kinds():
    out, missing = {}, []
    leaves = {"bare": hidden_material()}
    clumps = {}
    for name, (paths, height, sink, centre, cull, shadows, leaf, tint) in KINDS.items():
        meshes = [m for m in (rb.load(p) for p in paths) if m]
        if len(meshes) < len(paths):
            missing.append(f"{name} {len(paths) - len(meshes)}/{len(paths)}")
        if not meshes:
            continue
        sp = unreal.TreeSpecies()
        sp.set_editor_property("meshes", meshes)
        sp.set_editor_property("keep_proportions", True)
        sp.set_editor_property("size_m", unreal.Vector2D(height, height))
        sp.set_editor_property("sink_m", sink)
        sp.set_editor_property("center_on_bounds", centre)
        if leaf:
            if leaf not in leaves:
                leaves[leaf] = rb.tinted_leaves(f"{MATS}/MI_Leaves_{leaf}", *LEAVES[leaf])
            mats = [None] * (rb.LEAF_SLOT + 1)
            mats[rb.LEAF_SLOT] = leaves[leaf]
            sp.set_editor_property("materials", mats)
        per_mesh = []
        for m in meshes:
            if m.get_path_name().startswith(PLANTS) or m.get_path_name().startswith(M3D):
                rb.allow_instancing(m)
            if tint:
                key = (tint, m.get_name())
                if key not in clumps:
                    clumps[key] = rb.clump_material(f"{MATS}/M_Clump_{tint}_{m.get_name()}", *CLUMP_TIPS[tint])
                per_mesh.append(clumps[key])
            elif m.get_path_name().startswith(PLANTS):
                per_mesh.append(rb.matched_plant_materials(m)[0])
            else:
                per_mesh.append(None)
        k = unreal.EndlessKind()
        k.set_editor_property("look", sp)
        k.set_editor_property("mesh_material", per_mesh)
        k.set_editor_property("cull_m", float(cull))
        k.set_editor_property("shadows", shadows)
        out[name] = k
    log(f"prop kinds: {len(out)}" + (f", missing meshes: {', '.join(missing)}" if missing else ""))
    return out


def aim_sun():
    # Godot: Basis.from_euler(pitch, yaw) * FORWARD, the way the light shines (y up)
    p, y = math.radians(SUN_PITCH), math.radians(SUN_YAW)
    d = (-math.cos(p) * math.sin(y), math.sin(p), -math.cos(p) * math.cos(y))
    rot = unreal.MathLibrary.make_rot_from_x(unreal.Vector(d[0], d[2], d[1]))
    for a in actors.get_all_level_actors():
        if isinstance(a, unreal.DirectionalLight):
            a.set_actor_rotation(rot, False)
            log(f"sun at pitch {rot.pitch:.0f}, yaw {rot.yaw:.0f}")


def main():
    unreal.AssetRegistryHelpers.get_asset_registry().search_all_assets(True)   # wait for the scan
    eal.make_directory(MATS)
    rb.new_level()
    for a in actors.get_all_level_actors():
        if isinstance(a, unreal.EndlessWorld):
            actors.destroy_actor(a)
    aim_sun()
    rb.post_process()
    rb.atmosphere()
    world = actors.spawn_actor_from_class(unreal.EndlessWorld, unreal.Vector(0, 0, 0))
    world.set_actor_label("EndlessWorld")
    world.set_editor_property("ground_material", ground_material(f"{MATS}/M_Ground"))
    world.set_editor_property("road_material", rb.road_material(f"{MATS}/M_Road", ROAD_HALF_WIDTH_M, ROAD_SHOULDER_M))
    world.set_editor_property("road_shoulder", ROAD_SHOULDER_M)
    world.set_editor_property("kinds", kinds())
    rb.levels.save_current_level()
    eal.save_directory(ASSETS, only_if_is_dirty=True, recursive=True)
    log("saved")


if __name__ == "__main__":
    rb.run(main, "endless")
