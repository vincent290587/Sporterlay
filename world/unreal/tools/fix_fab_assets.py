"""Makes some Fab downloads usable as Riverlands props, in place (they're local, git-ignored
assets): a build scale so they come out at a real size, and Nanite on so hundreds of copies
cost little. Off-centre pivots are left alone: the props TreeField centres those on their bounds
(riverlands_build.py PROPS). Safe to run again: the build scale is set absolutely, from each
asset's size as downloaded (the bounds can lag behind a scale change until the mesh is rebuilt,
and scaling those again compounded it). Close any other editor on the project first.

    UnrealEditor SporterlayWorld.uproject -ExecutePythonScript="tools/fix_fab_assets.py" \
        -RenderOffscreen -unattended -nosplash
"""

import unreal

F = "/Game/Fab"
# asset: (height in m as downloaded, at build scale 1; target height in m), or None: Nanite only
FIXES = {
    f"{F}/Guideposts/guideposts/StaticMeshes/guideposts": (43.89, 2.6),
    f"{F}/Strawberry_Fields_Forever_Tree_Stump/strawberry_fields_forever_tree_stump/StaticMeshes/strawberry_fields_forever_tree_stump": (17.10, 0.9),
    f"{F}/Orange_Moss_Boulder_Photoscan/orange_moss_boulder_photoscan/StaticMeshes/orange_moss_boulder_photoscan": (8.75, 2.2),
    f"{F}/Multi_Color_Butterfly_Bush/GLB_Multi_Color/StaticMeshes/GLB_Multi_Color": None,
    f"{F}/Animal_Carcasses_Pack/Deer": None,
    f"{F}/Animal_Carcasses_Pack/WildCat": (0.46, 0.3),          # a 3 m cat skeleton: down to ~2 m long
    f"{F}/Forest_trail_path/forest_trail_path/StaticMeshes/forest_trail_path": None,   # 1.07 M vertices
    # Transylvania (trans_build.py PROP_MODELS)
    f"{F}/Medieval_Lamp_Post_💡/medieval_lamp_post/StaticMeshes/medieval_lamp_post": None,
    f"{F}/Jack_O__Lanterns/TripoPumpkin": None,
    f"{F}/Jack_O__Lanterns/KitPumpkin1": None,
    f"{F}/Jack_O__Lanterns/EvilPumpkin1": None,
    f"{F}/Jack_O__Lanterns/LoonyPumpkin1": None,
}

sms = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)


def log(msg):
    unreal.log(f"[fix_fab] {msg}")


ENGINE_COPIES = "/Game/Fab/_EngineMaterials"
AUTHORED_PARENT = {"strawberry_fields_forever_tree_stump": "/InterchangeAssets/gltf/MaterialInstances/MI_Unlit_Opaque_DS",
                   # their copy was once left unsaved: re-made from the engine's
                   "Deer": "/InterchangeAssets/Materials/FBXLegacyPhongSurfaceMaterial",
                   "WildCat": "/InterchangeAssets/Materials/FBXLegacyPhongSurfaceMaterial"}   # /Game copies of engine materials the imports use
eal = unreal.EditorAssetLibrary
mel = unreal.MaterialEditingLibrary
COPIED = {}


def localize(mat):
    """Makes mat's whole parent chain live under /Game: glTF/FBX imports point at Interchange's
    read-only engine materials (an instance like MI_Default_Mask_DS, which carries the blend
    mode and two-sidedness, over M_Default), and those can't take the Nanite and instancing
    usage flags, so the props rendered black or grey. The engine instance and material are
    copied once into ENGINE_COPIES and the chain re-pointed; the flags go on the copied base.
    An unlit import (the stump, whose scan has its lighting baked in) stays unlit: on the lit
    material its texture didn't apply and it came out black."""
    path = mat.get_path_name().split(".")[0]
    if not path.startswith("/Game/"):
        if path in COPIED:
            return COPIED[path]
        src = path
        dst = f"{ENGINE_COPIES}/{src.rsplit('/', 1)[1]}"
        copy = unreal.load_asset(dst) if eal.does_asset_exist(dst) else eal.duplicate_asset(src, dst)
        eal.save_asset(dst, only_if_is_dirty=False)   # an unsaved copy left its users pointing at nothing
        COPIED[path] = copy
        log(f"  {src} -> {dst}")
        mat = copy
    if isinstance(mat, unreal.MaterialInstance):
        parent = mat.get_editor_property("parent")
        if parent and not parent.get_path_name().startswith("/Game/"):
            local = localize(parent)
            mel.set_material_instance_parent(mat, local)
            mel.update_material_instance(mat)
            eal.save_asset(mat.get_path_name().split(".")[0], only_if_is_dirty=False)
            log(f"  {mat.get_name()}: parent -> {local.get_path_name().split('.')[0]}")
        elif parent:
            localize(parent)
    elif isinstance(mat, unreal.Material) and mat.get_path_name().startswith("/Game/"):
        if not (mat.get_editor_property("used_with_nanite") and mat.get_editor_property("used_with_instanced_static_meshes")):
            mat.set_editor_property("used_with_nanite", True)
            mat.set_editor_property("used_with_instanced_static_meshes", True)
            mel.recompile_material(mat)
            eal.save_asset(mat.get_path_name().split(".")[0], only_if_is_dirty=False)
            log(f"  {mat.get_name()}: used with Nanite and instancing")
    return mat


# Megascans desert cliffs, made to pass for alpine rock: a child of each one's material instance
# with the sandstone red taken out, put on the mesh
CLIFFS = {
    "/Game/Fab/Megascans/3D/Desert_American_Rock_Cliff_Sandstone_Large_01_xgnlfc0/Medium/SM_xgnlfc0_tier_2/StaticMeshes/SM_xgnlfc0_tier_2": None,
    "/Game/Fab/Megascans/3D/Desert_Western_Cliff_Layered_XL_14_vjrmfb1ab/Medium/vjrmfb1ab_tier_2/StaticMeshes/vjrmfb1ab_tier_2": None,
}
CLIFF_TINT = {"Saturation": 0.25, "Brightness": 0.85}
CLIFF_COLOUR = (0.85, 0.85, 0.88)


def grey_cliff(path):
    mesh = unreal.load_asset(path)
    if not mesh:
        log(f"missing {path}")
        return
    slot = mesh.get_editor_property("static_materials")[0]
    mi = slot.get_editor_property("material_interface")
    if mi.get_name().endswith("_Alpine"):
        mi = mi.get_editor_property("parent")
    child_path = mi.get_path_name().split(".")[0] + "_Alpine"
    child = unreal.load_asset(child_path) if eal.does_asset_exist(child_path) else unreal.AssetToolsHelpers.get_asset_tools().create_asset(
        child_path.rsplit("/", 1)[1], child_path.rsplit("/", 1)[0], unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(child, mi)
    for k, v in CLIFF_TINT.items():
        mel.set_material_instance_scalar_parameter_value(child, k, v)
    mel.set_material_instance_vector_parameter_value(child, "BaseColor Tint", unreal.LinearColor(*CLIFF_COLOUR, 1.0))
    mel.update_material_instance(child)
    eal.save_asset(child_path, only_if_is_dirty=False)
    mesh.set_material(0, child)
    eal.save_asset(path, only_if_is_dirty=False)
    log(f"{path.rsplit('/', 1)[1]}: grey alpine tint ({child.get_name()})")


def fix(path, sizes):
    mesh = unreal.load_asset(path)
    if not mesh:
        log(f"missing {path}")
        return
    name = path.rsplit("/", 1)[1]
    if sizes:
        raw, height = sizes
        k = height / raw
        bs = sms.get_lod_build_settings(mesh, 0)
        s = bs.get_editor_property("build_scale3d")
        # always written: that's what rebuilds the mesh, and a scale saved without a rebuild
        # (the guidepost and stump had one) leaves the old size in the render data and bounds
        bs.set_editor_property("build_scale3d", unreal.Vector(k, k, k))
        sms.set_lod_build_settings(mesh, 0, bs)
        log(f"{name}: build scale x{s.x:.4f} -> x{k:.4f} ({raw} m -> {height} m)")
    ns = mesh.get_editor_property("nanite_settings")
    if not ns.get_editor_property("enabled"):
        ns.set_editor_property("enabled", True)
        sms.set_nanite_settings(mesh, ns, True)
        log(f"{name}: Nanite on")
    for slot in mesh.get_editor_property("static_materials"):
        mi = slot.get_editor_property("material_interface")
        if mi:
            authored = AUTHORED_PARENT.get(name)
            if authored and isinstance(mi, unreal.MaterialInstance):
                # an earlier run moved it to another parent: back to the one it came with
                local = localize(unreal.load_asset(authored))
                if mi.get_editor_property("parent") != local:
                    mel.set_material_instance_parent(mi, local)
                    mel.update_material_instance(mi)
                    eal.save_asset(mi.get_path_name().split(".")[0], only_if_is_dirty=False)
                    log(f"  {mi.get_name()}: parent back to {authored}")
            localize(mi)
    try:
        mesh.build()   # so the new scale is in the render data (and the bounds) before saving
    except AttributeError:
        pass           # not exposed: set_lod_build_settings has already rebuilt it
    eal.save_asset(path, only_if_is_dirty=False)
    b = mesh.get_bounding_box()
    sz = b.max - b.min
    log(f"{name}: now {sz.x / 100:.2f} x {sz.y / 100:.2f} x {sz.z / 100:.2f} m, centre "
        f"{(b.min.x + b.max.x) / 200:.2f},{(b.min.y + b.max.y) / 200:.2f} m, nanite "
        f"{mesh.get_editor_property('nanite_settings').get_editor_property('enabled')}")


def other_editor_open():
    """Another editor on this project (Linux) would keep its own copies and save over ours."""
    import os
    me = os.getpid()
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            cmd = open(f"/proc/{pid}/cmdline", "rb").read().decode(errors="ignore").replace("\0", " ")
        except OSError:
            continue
        if int(pid) != me and "UnrealEditor" in cmd and "SporterlayWorld.uproject" in cmd and not any(f in cmd for f in ("-game", "-ExecutePythonScript", "-ExecCmds", "-run=")):
            return pid
    return None


other = other_editor_open()
if other:
    log(f"another editor (pid {other}) has the project open: close it first; nothing changed")
    unreal.SystemLibrary.quit_editor()
    raise SystemExit
for p, hgt in FIXES.items():
    try:
        fix(p, hgt)
    except Exception as e:
        log(f"FAILED {p}: {e!r}")
for p in CLIFFS:
    try:
        grey_cliff(p)
    except Exception as e:
        log(f"FAILED {p}: {e!r}")
unreal.SystemLibrary.quit_editor()
