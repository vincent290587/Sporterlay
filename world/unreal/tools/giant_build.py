"""Builds the Unreal Giant Wetland (/Game/Giant/Giant) from tools/giant_prep.py's output,
headless:

    tools/giant_build.sh [seed]     (prep, then this script in the editor)

The Godot world (scripts/worlds/giant) is the generator; this places its land, boardwalk,
water and plants in Unreal, reusing Riverlands' pieces (riverlands_build.py: Megascans ground
and grass by paint layer, landscapes, timber surfaces, the water material, the PVE trees).

- the boardwalk: one mesh (deck planks, beams) from prep, the RideRoute along its line;
- the water: a plane at GiantLand.WATER in a tea-brown version of Riverlands' water;
- trees at 10x: the PVE models sized to Godot's (land broadleaves and pines, olive swamp trees
  and bare snags standing in the water), the swamp trees' prop roots (Godot's root meshes);
- giant ferns (Megascans ferns at 10-50 m), reeds along the shores, lily pads baked in prep.
Needs the tree models (riverlands_trees.sh) and the Megascans in Content/Fab.
"""

import json
import os
import sys

import unreal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import riverlands_build as rb   # noqa: E402  (shared: materials, landscapes, grass, water, trees)

PROJECT = rb.PROJECT
DATA = os.environ.get("GIANT_DIR", os.path.join(PROJECT, "Generated", "giant-7"))
rb.DATA = DATA
rb.MAP = "/Game/Giant/Giant"
rb.ASSETS = "/Game/Giant"
rb.MATS = rb.ASSETS + "/Materials"
ASSETS, MATS = rb.ASSETS, rb.MATS
node, wire, scalar, load, fresh, log = rb.node, rb.wire, rb.scalar, rb.load, rb.fresh, rb.log
mel, eal, actors = rb.mel, rb.eal, rb.actors
MP = unreal.MaterialProperty

# swamp water: between Godot's murk and its tea-green shallows (sRGB 0.26, 0.32, 0.20), linear
WATER_DEEP = (0.022, 0.03, 0.012)
# the roots' bark, linear: Godot's dark bark (sRGB ~93, 70, 50) lifted 2.4x, which its toon light
# does and Unreal's doesn't. A constant: the instanced roots drew their vertex colours as black
ROOT_BARK = (0.26, 0.15, 0.08)

# lily pads by material group (linear): Godot's LILY_DARK and LILY_LIGHT, white-pink blooms
LILY_COLOURS = [(0.047, 0.147, 0.019), (0.133, 0.343, 0.055), (1.0, 0.72, 0.74)]

TREES = rb.TREES
# species in trees.csv: (models, sink m, leaves) -- the CSV scale is the tree's height in m
TREE_SPECIES = {
    "broadleaf": (["Broadleaf_A", "Broadleaf_B", "Broadleaf_C"], 1.5, None),
    "pine": (["Pine_A", "Pine_B", "Spruce_A", "Spruce_B"], 1.5, None),
    "swamp": (["Broadleaf_B", "Twisted_A"], 0.5, "olive"),
    "snag": (["Broadleaf_C"], 0.5, "bare"),
}
# Godot's SWAMP_DARK..SWAMP_LIGHT crowns, linear; the light through them
OLIVE = ((0.10, 0.15, 0.035), (0.35, 0.40, 0.06))
TREE_CULL_M = 12000.0
ROOTS_CULL_M = 1600.0
FERNS = {   # fern<k>: Megascans fern (the CSV scale is the fern's width in m)
    "fern0": rb.PLANTS + "/Fern_rmAsg/Medium/rmAsg_tier_2/StaticMeshes/SM_rmAsg_VarA",
    "fern1": rb.PLANTS + "/Beech_Fern_vmkpdbeia/Medium/vmkpdbeia_tier_2/StaticMeshes/SM_vmkpdbeia_VarA",
}
FERNS_CULL_M = 1500.0
REEDS = {   # reed<k>: the CSV scale is the height in m
    "reed0": rb.PLANTS + "/Wild_Grass_vlkhcbxia/Medium/vlkhcbxia_tier_2/StaticMeshes/SM_vlkhcbxia_VarA",
    "reed1": rb.PLANTS + "/Wild_Grass_vlkhcbxia/Medium/vlkhcbxia_tier_2/StaticMeshes/SM_vlkhcbxia_VarC",
}
REEDS_CULL_M = 450.0


def ride_route(info):
    """The RideRoute the rider follows, along the boardwalk's deck."""
    pts = []
    with open(os.path.join(DATA, info["road"])) as f:
        next(f)
        for k, line in enumerate(f):
            if k % rb.ROAD_POINT_EVERY == 0:
                x, y, z, _w = line.split(",")
                pts.append(unreal.Vector(float(x), float(y), float(z)))
    r = actors.spawn_actor_from_class(unreal.RideRoute, unreal.Vector(0, 0, 0))
    r.set_actor_label("RideRoute")
    r.set_editor_property("road_mesh", None)
    r.set_points(pts, True)
    log(f"ride route: {len(pts)} spline points")


def place(name, mesh, label, shadows=True):
    eal.save_loaded_asset(mesh)
    a = actors.spawn_actor_from_object(mesh, unreal.Vector(0, 0, 0))
    a.set_actor_label(label)
    a.static_mesh_component.set_editor_property("cast_shadow", shadows)
    return a


def boardwalk(info):
    p = lambda s: os.path.join(DATA, f"{info['boardwalk']}_{s}")
    mats = [rb.uv_surface_material(f"{MATS}/M_DeckPlanks", rb.BRIDGE_PLANKS, (0.18, 0.12, 0.07)),
            rb.uv_surface_material(f"{MATS}/M_DeckBeams", rb.BRIDGE_BEAMS, (0.2, 0.14, 0.08))]
    mesh = unreal.WorldTools.mesh_from_parts(p("verts.f32"), p("tris.i32"), f"{ASSETS}/SM_Boardwalk", mats,
                                             p("normals.f32"), "", p("groups.i32"), 200.0, True, p("uvs.f32"))
    place("boardwalk", mesh, "Boardwalk")
    log("boardwalk")


def lily_pads(info):
    p = lambda s: os.path.join(DATA, f"{info['pads']}_{s}")
    # by material group: vertex colours came out black on these meshes (Nanite or not)
    mats = [rb.plain_material(f"{MATS}/M_LilyPad{k}", c, 0.45, 0.4) for k, c in enumerate(LILY_COLOURS)]
    mesh = unreal.WorldTools.mesh_from_parts(p("verts.f32"), p("tris.i32"), f"{ASSETS}/SM_LilyPads", mats,
                                             p("normals.f32"), "", p("groups.i32"), 200.0, True, p("uvs.f32"))
    place("pads", mesh, "LilyPads", shadows=False)
    log("lily pads")


def hidden_material():
    m = fresh(f"{MATS}/M_Hidden", unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
    m.set_editor_property("used_with_instanced_static_meshes", True)
    m.set_editor_property("used_with_nanite", True)
    mel.connect_material_property(scalar(m, 0.0, -300, 0), "", MP.MP_OPACITY_MASK)
    mel.recompile_material(m)
    return m


def field(label, csv, cull_m, shadows=True):
    t = actors.spawn_actor_from_class(unreal.TreeField, unreal.Vector(0, 0, 0))
    t.set_actor_label(label)
    t.set_editor_property("csv_file", rb.data_file(csv))
    t.set_editor_property("cull_distance", cull_m * 100.0)
    t.set_editor_property("cast_shadows", shadows)
    return t


def species(meshes, size, sink, keep=True, materials=None):
    sp = unreal.TreeSpecies()
    sp.set_editor_property("meshes", meshes)
    sp.set_editor_property("keep_proportions", keep)
    sp.set_editor_property("size_m", unreal.Vector2D(*size))
    sp.set_editor_property("sink_m", sink)
    if materials:
        sp.set_editor_property("materials", materials)
    return sp


def trees(info):
    t = field("Trees", info["trees"], TREE_CULL_M)
    sp, found = {}, []
    leaves = {"olive": rb.tinted_leaves(f"{MATS}/MI_Leaves_olive", *OLIVE), "bare": hidden_material()}
    for name, (models, sink, leaf) in TREE_SPECIES.items():
        meshes = [m for m in (load(f"{TREES}/SM_{x}") for x in models) if m]
        if leaf == "bare":
            meshes = [rb.bare_mesh(m) for m in meshes]
        if not meshes:
            continue
        mats = None
        if leaf:
            mats = [None] * (rb.LEAF_SLOT + 1)
            mats[rb.LEAF_SLOT] = leaves[leaf]
        sp[name] = species(meshes, (1.0, 1.0), sink, materials=mats)
        found.append(f"{name} {len(meshes)}")
    t.set_editor_property("species", sp)
    t.rebuild()
    log(f"trees: {t.get_tree_count()} ({', '.join(found)})")

    bark = rb.plain_material(f"{MATS}/M_Roots", ROOT_BARK, 0.85, 0.2)
    bark.set_editor_property("used_with_instanced_static_meshes", True)
    bark.set_editor_property("used_with_nanite", True)
    mel.recompile_material(bark)
    r = field("Roots", info["roots"], ROOTS_CULL_M)
    rs = {}
    for k, name in enumerate(info["root_meshes"]):
        p = lambda s: os.path.join(DATA, f"{name}_{s}")
        mesh = unreal.WorldTools.mesh_from_parts(p("verts.f32"), p("tris.i32"), f"{ASSETS}/SM_Roots_{k}", [bark],
                                                 p("normals.f32"), p("colors.u8"), "", 200.0, True, p("uvs.f32"))
        eal.save_loaded_asset(mesh)
        b = mesh.get_bounding_box()
        h = (b.max.z - b.min.z) / 100.0   # m, for a trunk of radius 1: the CSV scale is the trunk radius
        rs[f"root{k}"] = species([mesh], (h, h), 0.0)
    r.set_editor_property("species", rs)
    r.rebuild()
    log(f"roots: {r.get_tree_count()}")


def plants(label, csv, paths, cull_m, sink, by_width, shadows):
    t = field(label, csv, cull_m, shadows)
    sp = {}
    for name, path in paths.items():
        mesh = load(path)
        if not mesh:
            log(f"  {label}: no {path}")
            continue
        rb.allow_instancing(mesh)
        b = mesh.get_bounding_box()
        w, h = max(b.max.x - b.min.x, b.max.y - b.min.y) / 100.0, (b.max.z - b.min.z) / 100.0
        # keeping proportions only the height counts: by width, a height of h / w per m across
        size = (1.0, h / max(w, 0.01)) if by_width else (1.0, 1.0)
        sp[name] = species([mesh], size, sink, materials=rb.matched_plant_materials(mesh))
        sp[name].set_editor_property("center_on_bounds", True)
    t.set_editor_property("species", sp)
    t.rebuild()
    log(f"{label.lower()}: {t.get_tree_count()}")


def main():
    unreal.AssetRegistryHelpers.get_asset_registry().search_all_assets(True)   # wait for the scan
    info = json.load(open(os.path.join(DATA, "landscape.json")))
    eal.make_directory(MATS)
    rb.new_level()
    rb.aim_sun(info)
    rb.post_process()
    rb.atmosphere()
    rb.CORE_STEP_M = info["core"]["step_m"]
    ground = rb.megascans_ground(f"{MATS}/M_Ground", info["layers"], rb.grass_types(rb.clump_meshes(info)))
    core = rb.make_landscape(info["core"], ground, "Landscape_Core")
    rb.paint(core, info["layers"], f"{ASSETS}/Layers")
    far = rb.make_landscape(info["far"], ground, "Landscape_Far")
    rb.paint(far, info["layers"], f"{ASSETS}/Layers", info["far_layers_dir"])
    ride_route(info)
    boardwalk(info)
    rb.WATER_DEEP = WATER_DEEP
    rb.water(info, rb.water_material(f"{MATS}/M_Water"))
    lily_pads(info)
    trees(info)
    plants("Ferns", info["ferns"], FERNS, FERNS_CULL_M, 0.3, True, True)
    plants("Reeds", info["reeds"], REEDS, REEDS_CULL_M, 0.1, False, False)
    rb.levels.save_current_level()
    eal.save_directory(ASSETS, only_if_is_dirty=True, recursive=True)
    log("saved")


if __name__ == "__main__":
    rb.run(main, "giant")
