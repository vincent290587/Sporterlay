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


def data_file(name):
    """A generated file as the level stores it: relative to the project when DATA is inside it,
    so the level finds it on any PC (SporterlayData.h resolves it against the project dir)."""
    path = os.path.join(DATA, name)
    rel = os.path.relpath(path, PROJECT)
    return path if rel.startswith("..") else rel.replace(os.sep, "/")
MAP = os.environ.get("RIVERLANDS_MAP", "/Game/Riverlands/Riverlands")
ASSETS = "/Game/Riverlands"
MATS = ASSETS + "/Materials"
TEMPLATE = "/Engine/Maps/Templates/Template_Default"
ROAD_POINT_EVERY = 5   # road.csv points (2 m apart) per spline point

# placeholder colours (linear) for the paint layers, until real materials replace them
LAYER_COLOURS = {
    "Grass": (0.16, 0.24, 0.06), "Forest": (0.12, 0.08, 0.035), "Heath": (0.32, 0.24, 0.10),
    "Wet": (0.10, 0.16, 0.05), "Rock": (0.24, 0.22, 0.20), "Scree": (0.30, 0.28, 0.24),
    "Dirt": (0.26, 0.19, 0.11), "Snow": (0.85, 0.87, 0.90), "Bed": (0.20, 0.17, 0.12),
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
    "Bed": "Surfaces/River_Bank_Rocks_tcnjehgs/Medium/tcnjehgs_tier_2/Textures/T_tcnjehgs_2K",
}
ROAD_SURFACE = "Surfaces/Asphalt_Road_rltw3fp0/Medium/rltw3fp0_tier_2/Textures/T_rltw3fp0_2K"
NEAR_TILE_M = {"Grass": 3.0, "Forest": 3.0, "Heath": 3.0, "Wet": 3.0, "Rock": 6.0, "Scree": 4.0, "Dirt": 3.0, "Bed": 2.5}
FAR_TILE_M = 23.0          # a second, larger tiling blended in with distance hides repeats
FAR_BLEND_CM = (1500.0, 6000.0)
# the cliff scan is pale grey, so mountains read as plaster from the road: darken it and drift
# between a cool grey and a warm brown over a few hundred metres
ROCK_COOL = (0.46, 0.47, 0.50)
ROCK_WARM = (0.68, 0.56, 0.44)
ROCK_DRIFT_M = 350.0

# grass on the landscape, spawned around the camera from the paint layers
PLANTS = "/Game/Fab/Megascans/Plants"
M3D = "/Game/Fab/Megascans/3D"
GRASS = {
    # layer: [(mesh, variants, density per 10 m², scale range, end cull m)]; a mesh of "clump:<kind>"
    # is a stylized clump made by riverlands_prep.py: cheap, it fills the land out to the cull
    # distance, while the Megascans plants only fill the nearest metres
    "Grass": [("Wild_Grass_sjliZ/Medium/sjliZ_tier_2/StaticMeshes/SM_sjliZ", "ABCDE", 300, (0.8, 1.2), 35),
              ("Rough_Meadow_Grass_skFjJ/Medium/skFjJ_tier_2/StaticMeshes/SM_skFjJ", "ABCDE", 80, (0.8, 1.1), 35),
              ("clump:average", "", 900, (0.8, 1.3), 120),
              ("clump:tall", "", 120, (0.8, 1.2), 120),
              # flowers dotted through the meadow
              ("Field_Poppy_vmcobd0ja/Medium/vmcobd0ja_tier_2/StaticMeshes/SM_vmcobd0ja", "ABCDEFGH", 6, (0.8, 1.2), 45),
              ("White_Windflower_sktlN/Medium/sktlN_tier_2/StaticMeshes/SM_sktlN", "ABCDE", 4, (0.6, 1.0), 45),
              # the low-poly pack's cards, a cheap mid layer (a cut-out material: lowpoly_grass_material)
              ("/Game/Fab/Grass__pack_of_9_vars__lowpoly__game_ready_/grass", [""], 60, (0.7, 1.1), 60)],
    "Heath": [("Grass_Clumps_rbojr/Medium/rbojr_tier_2/StaticMeshes/SM_rbojr", "ABC", 120, (0.7, 1.0), 35),
              ("clump:short", "", 900, (0.8, 1.3), 110),
              ("Native_Violet_ultkcfeja/Medium/ultkcfeja_tier_2/StaticMeshes/SM_ultkcfeja", "ABCDEFGH", 8, (0.8, 1.2), 30),
              ("Field_Poppy_vmcobd0ja/Medium/vmcobd0ja_tier_2/StaticMeshes/SM_vmcobd0ja", "ABCDEFGH", 3, (0.7, 1.0), 45),
              ("Nasturtium_rijwE/Medium/rijwE_tier_2/StaticMeshes/SM_rijwE", "ABC", 3, (0.6, 0.9), 35)],
    "Wet": [("Wild_Grass_vlkhcbxia/Medium/vlkhcbxia_tier_2/StaticMeshes/SM_vlkhcbxia", "ABCDEFGH", 200, (0.9, 1.3), 35),
            ("clump:tall", "", 700, (0.8, 1.3), 110),
            ("Zamia_Palm_ulrtcjsia/Medium/ulrtcjsia_tier_2/StaticMeshes/SM_ulrtcjsia", "ABCDE", 3, (0.8, 1.3), 40)],
    "Forest": [("Grass_Clumps_qmBr2/Medium/qmBr2_tier_2/StaticMeshes/SM_qmBr2", "ABC", 40, (0.7, 1.0), 35),
               ("clump:short", "", 150, (0.7, 1.1), 80),
               # forest floor: ferns and lingonberry under the trees
               ("Fern_rmAsg/Medium/rmAsg_tier_2/StaticMeshes/SM_rmAsg", "ABCDEF", 30, (0.7, 1.2), 50),
               ("Beech_Fern_vmkpdbeia/Medium/vmkpdbeia_tier_2/StaticMeshes/SM_vmkpdbeia", "ABCDEFGH", 25, (0.8, 1.2), 40),
               ("Lingonberry_wjhjahlqx/Medium/wjhjahlqx_tier_2/StaticMeshes/SM_wjhjahlqx", "ABCDEFGH", 10, (0.8, 1.2), 25),
               # mushrooms: only seen up close
               (f"{M3D}/Bolete_Mushrooms_pdvcB/Medium/pdvcB_tier_2/StaticMeshes/pdvcB_LOD0_TIER2_00", "01234", 6, (0.8, 1.4), 15),
               (f"{M3D}/Forest_American_Wild_Mushroom_Set_01_zltidbd/Medium/SM_zltidbd_tier_2/StaticMeshes/zltidbd_LOD2_TIER2_",
                [f"{i:03d}" for i in range(12)], 6, (1.0, 1.8), 15)],
}
# stylized grass colours (linear): root, and two tip colours each clump picks between
CLUMP_ROOT = (0.06, 0.08, 0.025)   # 0.035 went near black in shade
CLUMP_SUBSURFACE = 1.2               # light through the blades, x the blade colour
# the Megascans packs are each tuned differently: Grass_Clumps lets twice the light through its
# leaves (10) and glowed yellow next to the other grasses. Every plant gets a child instance of
# its own material with these, so the packs match (and the Fab assets stay untouched)
GRASS_TRANSLUCENCY = {"Translucency Tint": (0.33, 0.50, 0.30),
                      "Translucency Controls": (1.0, 5.0, 0.6),
                      "Translucency Controls Leaves": (1.0, 5.0, 0.6)}
# (the dry tips were orange-olive beside the Megascans' yellow-green: kept nearer green)
CLUMP_TIPS = {"short": ((0.18, 0.18, 0.05), (0.12, 0.17, 0.04)),
              "average": ((0.13, 0.21, 0.04), (0.22, 0.22, 0.06)),
              "tall": ((0.11, 0.19, 0.04), (0.24, 0.21, 0.06))}


def load(path):
    return unreal.load_asset(path) if eal.does_asset_exist(path) else None


def scalar(m, value, x, y):
    c = mel.create_material_expression(m, unreal.MaterialExpressionConstant, x, y)
    c.set_editor_property("r", value)
    return c


def node(m, cls, x, y, **props):
    e = mel.create_material_expression(m, cls, x, y)
    for k, v in props.items():
        e.set_editor_property(k, v)
    return e


def wire(m, a, b, pin="", out=""):
    mel.connect_material_expressions(a, out, b, pin)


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


GRASS_025 = "/Game/Fab/025_Grass【Material___SeamlessTexture___Instance___Blueprint】/Mat_025_grass/Textures/025_basecolor_1k"
GRASS_025_SHARE = 0.45     # how much of the meadow the second grass scan covers, in patches
GRASS_PATCH_M = 60.0


def grass_patches(m, colour, uv, x, y):
    """The meadow in patches of a second grass scan (025 Grass), so one scan's tiling and tone
    don't run on for kilometres."""
    tex = load(GRASS_025)
    if not tex:
        return colour
    t = tex_sample(m, tex, "colour", uv, x - 300, y + 650)
    n = node(m, unreal.MaterialExpressionNoise, x - 300, y + 800, scale=1.0 / (GRASS_PATCH_M * 100.0),
             levels=3, output_min=0.0, output_max=1.0)
    # a soft-edged threshold: 1 where the noise is high, patches covering ~GRASS_025_SHARE
    sub = node(m, unreal.MaterialExpressionSubtract, x - 150, y + 800, const_b=1.0 - GRASS_025_SHARE - 0.1)
    wire(m, n, sub, "A")
    k = node(m, unreal.MaterialExpressionMultiply, x - 75, y + 800, const_b=5.0)
    wire(m, sub, k, "A")
    a = node(m, unreal.MaterialExpressionSaturate, x, y + 800)
    wire(m, k, a)
    out = node(m, unreal.MaterialExpressionLinearInterpolate, x, y + 600)
    wire(m, colour, out, "A")
    wire(m, t, out, "B", "RGB")
    wire(m, a, out, "Alpha")
    return out


def rock_tint(m, colour, x, y):
    """colour x a world-space noise lerp from ROCK_COOL to ROCK_WARM, also varying brightness."""
    n = node(m, unreal.MaterialExpressionNoise, x - 300, y + 300, scale=1.0 / (ROCK_DRIFT_M * 100.0),
             levels=4, output_min=0.0, output_max=1.0)
    cool = node(m, unreal.MaterialExpressionConstant3Vector, x - 300, y + 450, constant=unreal.LinearColor(*ROCK_COOL, 1))
    warm = node(m, unreal.MaterialExpressionConstant3Vector, x - 300, y + 550, constant=unreal.LinearColor(*ROCK_WARM, 1))
    tint = node(m, unreal.MaterialExpressionLinearInterpolate, x - 150, y + 400)
    wire(m, cool, tint, "A")
    wire(m, warm, tint, "B")
    wire(m, n, tint, "Alpha")
    out = node(m, unreal.MaterialExpressionMultiply, x, y + 200)
    wire(m, colour, out, "A")
    wire(m, tint, out, "B")
    return out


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
        if name == "Rock":
            mix = rock_tint(m, mix, -1250, y)
        if name == "Grass":
            mix = grass_patches(m, mix, uv, -1250, y)
        mel.connect_material_expressions(mix, "", colour, f"Layer {name}")
        nt = tex_sample(m, n, "normal", uv, -1100, y)
        mel.connect_material_expressions(nt, "RGB", normal, f"Layer {name}")
        if name == "Rock" and "Snow" in layers:   # snow has no scan: let it take the rock's relief
            mel.connect_material_expressions(nt, "RGB", normal, "Layer Snow")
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


def clump_material(path, tip_a, tip_b):
    """Plain stylized grass: root to tip colour ramp along UV.y, a tip colour per clump
    (PerInstanceRandom), the engine's simple grass wind weighted by height, no textures."""
    m = fresh(path, unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("two_sided", True)
    m.set_editor_property("used_with_instanced_static_meshes", True)
    # the Megascans grasses are two-sided foliage: lit from behind they glow, so default-lit
    # clumps beside them looked like dark cardboard
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE)
    tc = node(m, unreal.MaterialExpressionTextureCoordinate, -1400, 0)
    v = node(m, unreal.MaterialExpressionComponentMask, -1250, 0, g=True)
    wire(m, tc, v)
    rnd = node(m, unreal.MaterialExpressionPerInstanceRandom, -1400, 300)
    a = node(m, unreal.MaterialExpressionConstant3Vector, -1250, 200, constant=unreal.LinearColor(*tip_a, 1))
    b = node(m, unreal.MaterialExpressionConstant3Vector, -1250, 350, constant=unreal.LinearColor(*tip_b, 1))
    tip = node(m, unreal.MaterialExpressionLinearInterpolate, -1000, 250)
    wire(m, a, tip, "A")
    wire(m, b, tip, "B")
    wire(m, rnd, tip, "Alpha")
    root = node(m, unreal.MaterialExpressionConstant3Vector, -1000, 50, constant=unreal.LinearColor(*CLUMP_ROOT, 1))
    ramp = node(m, unreal.MaterialExpressionPower, -1000, -100, const_exponent=0.6)
    wire(m, v, ramp, "Base")
    col = node(m, unreal.MaterialExpressionLinearInterpolate, -700, 100)
    wire(m, root, col, "A")
    wire(m, tip, col, "B")
    wire(m, ramp, col, "Alpha")
    mel.connect_material_property(col, "", unreal.MaterialProperty.MP_BASE_COLOR)
    sss = node(m, unreal.MaterialExpressionMultiply, -500, 200, const_b=CLUMP_SUBSURFACE)
    wire(m, col, sss, "A")
    mel.connect_material_property(sss, "", unreal.MaterialProperty.MP_SUBSURFACE_COLOR)
    mel.connect_material_property(scalar(m, 0.85, -700, 300), "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.connect_material_property(scalar(m, 0.0, -700, 400), "", unreal.MaterialProperty.MP_SPECULAR)
    # the blades' normals all point up (lit like the ground under them); a two-sided material
    # flips the normal on back faces, which pointed it down and drew the far side of every
    # blade black, so the sign is multiplied back in
    up = node(m, unreal.MaterialExpressionConstant3Vector, -1000, 850, constant=unreal.LinearColor(0, 0, 1, 1))
    sign = node(m, unreal.MaterialExpressionTwoSidedSign, -1000, 950)
    unflip = node(m, unreal.MaterialExpressionMultiply, -700, 900)
    wire(m, up, unflip, "A")
    wire(m, sign, unflip, "B")
    mel.connect_material_property(unflip, "", unreal.MaterialProperty.MP_NORMAL)
    wind = node(m, unreal.MaterialExpressionMaterialFunctionCall, -700, 600)
    wind.set_material_function(unreal.load_asset("/Engine/Functions/Engine_MaterialFunctions01/WindFunctions/SimpleGrassWind"))
    wire(m, scalar(m, 0.35, -1000, 550), wind, "WindIntensity")
    wire(m, v, wind, "WindWeight")
    wire(m, scalar(m, 0.6, -1000, 700), wind, "WindSpeed")
    mel.connect_material_property(wind, "", unreal.MaterialProperty.MP_WORLD_POSITION_OFFSET)
    mel.recompile_material(m)
    return m


def clump_meshes(info):
    out = {}
    for kind, files in info.get("grass_clumps", {}).items():
        verts, tris, uvs = (os.path.join(DATA, f) for f in files)
        mat = clump_material(f"{MATS}/M_Grass_{kind}", *CLUMP_TIPS[kind])
        mesh = unreal.WorldTools.mesh_from_buffers(verts, tris, f"{MATS}/SM_Grass_{kind}", mat, 1000.0, uvs)
        eal.save_loaded_asset(mesh)
        out[f"clump:{kind}"] = mesh
    return out


MATCHED = {}


LOWPOLY_GRASS = "/Game/Fab/Grass__pack_of_9_vars__lowpoly__game_ready_/grass"
LOWPOLY_DIR = "/Game/Fab/Grass__pack_of_9_vars__lowpoly__game_ready_"


def lowpoly_grass_material():
    """The low-poly grass pack's cards came in on an opaque FBX material (solid quads): a
    two-sided foliage material cut out by the pack's alpha atlas, lit like the other grasses."""
    path = f"{MATS}/Grass/M_LowpolyGrass"
    if path in MATCHED:
        return MATCHED[path]
    m = fresh(path, unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("two_sided", True)
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE)
    m.set_editor_property("used_with_instanced_static_meshes", True)
    tc = node(m, unreal.MaterialExpressionTextureCoordinate, -900, 0)
    albedo = node(m, unreal.MaterialExpressionTextureSample, -600, -100, texture=load(f"{LOWPOLY_DIR}/Grass_atlas_albedo"))
    alpha = node(m, unreal.MaterialExpressionTextureSample, -600, 200, texture=load(f"{LOWPOLY_DIR}/Grass_atlas_alpha"))
    wire(m, tc, albedo, "UVs")
    wire(m, tc, alpha, "UVs")
    mel.connect_material_property(albedo, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.connect_material_property(alpha, "R", unreal.MaterialProperty.MP_OPACITY_MASK)
    sss = node(m, unreal.MaterialExpressionMultiply, -300, 50, const_b=CLUMP_SUBSURFACE)
    wire(m, albedo, sss, "A", "RGB")
    mel.connect_material_property(sss, "", unreal.MaterialProperty.MP_SUBSURFACE_COLOR)
    mel.connect_material_property(scalar(m, 0.85, -300, 300), "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.connect_material_property(scalar(m, 0.1, -300, 400), "", unreal.MaterialProperty.MP_SPECULAR)
    mel.recompile_material(m)
    eal.save_loaded_asset(m)
    MATCHED[path] = m
    return m


def matched_plant_materials(mesh):
    """Override list for a Megascans plant: a child of each slot's instance with the shared
    GRASS_TRANSLUCENCY (made fresh once per run; the variants of a plant share theirs)."""
    out = []
    for slot in mesh.get_editor_property("static_materials"):
        mi = slot.get_editor_property("material_interface")
        path = f"{MATS}/Grass/{mi.get_name()}_Matched"
        child = MATCHED.get(path)
        if not child:
            child = MATCHED[path] = fresh(path, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
            mel.set_material_instance_parent(child, mi)
            for name, v in GRASS_TRANSLUCENCY.items():
                mel.set_material_instance_vector_parameter_value(child, name, unreal.LinearColor(*v, 1.0))
            mel.update_material_instance(child)
            eal.save_loaded_asset(child)
        out.append(child)
    return out


def grass_types(clumps):
    out = {}
    for layer, kinds in GRASS.items():
        varieties = []
        for folder, variants, density, scale, cull_m in kinds:
            override = None
            if folder.startswith("clump:"):
                meshes = [clumps[folder]] if folder in clumps else []
            elif folder.startswith("/Game/"):   # explicit meshes: folder is a path prefix, variants its suffixes
                meshes = [m for m in (load(folder + v) for v in variants) if m]
                if folder == LOWPOLY_GRASS:
                    override = [lowpoly_grass_material()]
            else:
                meshes = [m for m in (load(f"{PLANTS}/{folder}_Var{v}") for v in variants) if m]
            for mesh in meshes:
                allow_instancing(mesh)
                g = unreal.GrassVariety()
                g.set_editor_property("grass_mesh", mesh)
                if override:
                    g.set_editor_property("override_materials", override)
                elif not folder.startswith("clump:"):
                    g.set_editor_property("override_materials", matched_plant_materials(mesh))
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


def road_material(path, half_width_m, shoulder_m):
    """The road ribbon: asphalt in the middle with a worn, uneven edge, the landscape's dirt on
    the shoulders (same texture and tiling as its Dirt layer, so they meet without a seam),
    and the outer shoulder dithered out into the landscape. Textures are projected from above
    in world space; the ribbon's U (0..1 across) only says where across the road a pixel is."""
    asphalt = [load(f"{MS}/{ROAD_SURFACE}_{c}") for c in ("B", "N", "ORM")]
    dirt = [load(f"{MS}/{SURFACES['Dirt']}_{c}") for c in ("B", "N", "ORM")]
    if not all(asphalt) or not all(dirt):
        return plain_material(path, (0.05, 0.05, 0.05), 0.75)
    m = fresh(path, unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
    m.set_editor_property("two_sided", True)
    full = half_width_m + shoulder_m
    edge_u = shoulder_m / (2 * full)          # where the asphalt starts, in U from either side

    wp = node(m, unreal.MaterialExpressionWorldPosition, -2400, 0)
    xy = node(m, unreal.MaterialExpressionComponentMask, -2250, 0, r=True, g=True)
    wire(m, wp, xy)
    uv_road = node(m, unreal.MaterialExpressionMultiply, -2100, -100, const_b=1.0 / 400.0)
    wire(m, xy, uv_road, "A")
    uv_dirt = node(m, unreal.MaterialExpressionMultiply, -2100, 100, const_b=1.0 / (NEAR_TILE_M["Dirt"] * 100.0))
    wire(m, xy, uv_dirt, "A")
    a_s = [tex_sample(m, t, k, uv_road, -1800, -600 + 200 * i) for i, (t, k) in enumerate(zip(asphalt, ("colour", "normal", "masks")))]
    d_s = [tex_sample(m, t, k, uv_dirt, -1800, 100 + 200 * i) for i, (t, k) in enumerate(zip(dirt, ("colour", "normal", "masks")))]

    # distance from the nearer side, in U
    tc = node(m, unreal.MaterialExpressionTextureCoordinate, -2400, 700)
    u = node(m, unreal.MaterialExpressionComponentMask, -2250, 700, r=True)
    wire(m, tc, u)
    one_minus = node(m, unreal.MaterialExpressionOneMinus, -2100, 800)
    wire(m, u, one_minus)
    side = node(m, unreal.MaterialExpressionMin, -1950, 700)
    wire(m, u, side, "A")
    wire(m, one_minus, side, "B")
    # a worn edge: the dirt's own brightness pushes the asphalt's border in and out a little
    wobble = node(m, unreal.MaterialExpressionMultiply, -1700, 900, const_b=edge_u * 0.5)
    wire(m, d_s[0], wobble, "A", "R")
    edge = node(m, unreal.MaterialExpressionSubtract, -1550, 750)
    wire(m, side, edge, "A")
    wire(m, wobble, edge, "B")
    ramp = node(m, unreal.MaterialExpressionSubtract, -1400, 750, const_b=edge_u * 0.8)
    wire(m, edge, ramp, "A")
    scale = node(m, unreal.MaterialExpressionMultiply, -1250, 750, const_b=1.0 / (edge_u * 0.4))
    wire(m, ramp, scale, "A")
    t_asphalt = node(m, unreal.MaterialExpressionSaturate, -1100, 750)
    wire(m, scale, t_asphalt)

    for k, (prop, out) in enumerate(((unreal.MaterialProperty.MP_BASE_COLOR, "RGB"),
                                     (unreal.MaterialProperty.MP_NORMAL, "RGB"))):
        mix = node(m, unreal.MaterialExpressionLinearInterpolate, -700, -300 + 300 * k)
        wire(m, d_s[k], mix, "A", out)
        wire(m, a_s[k], mix, "B", out)
        wire(m, t_asphalt, mix, "Alpha")
        mel.connect_material_property(mix, "", prop)
    for ch, prop in (("R", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION), ("G", unreal.MaterialProperty.MP_ROUGHNESS)):
        mix = node(m, unreal.MaterialExpressionLinearInterpolate, -700, 300 + (0 if ch == "R" else 150))
        wire(m, d_s[2], mix, "A", ch)
        wire(m, a_s[2], mix, "B", ch)
        wire(m, t_asphalt, mix, "Alpha")
        mel.connect_material_property(mix, "", prop)

    # the outer half of the shoulder dithers out into the landscape, along a ragged line: the
    # dirt's brightness scales the distance, so darker patches end sooner
    fade = node(m, unreal.MaterialExpressionMultiply, -1250, 1000, const_b=1.0 / (edge_u * 0.6))
    wire(m, side, fade, "A")
    rag = node(m, unreal.MaterialExpressionAdd, -1250, 1150, const_b=0.4)
    wire(m, d_s[0], rag, "A", "R")
    ragged = node(m, unreal.MaterialExpressionMultiply, -1100, 1050)
    wire(m, fade, ragged, "A")
    wire(m, rag, ragged, "B")
    fade_s = node(m, unreal.MaterialExpressionSaturate, -950, 1000)
    wire(m, ragged, fade_s)
    dither = node(m, unreal.MaterialExpressionMaterialFunctionCall, -800, 1000)
    dither.set_material_function(unreal.load_asset("/Engine/Functions/Engine_MaterialFunctions02/Utility/DitherTemporalAA"))
    wire(m, fade_s, dither, "Alpha Threshold")
    mel.connect_material_property(dither, "", unreal.MaterialProperty.MP_OPACITY_MASK)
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
    ours = (unreal.LandscapeProxy, unreal.StaticMeshActor, unreal.RideRoute, unreal.TreeField,
            unreal.PostProcessVolume)
    gone = [a for a in actors.get_all_level_actors() if isinstance(a, ours)]
    for a in gone:   # the template's floor is a StaticMeshActor too
        actors.destroy_actor(a)
    log(f"level {MAP} ({len(gone)} old actors removed)")


EXPOSURE_BIAS = -0.7   # EV under the template's auto exposure: sunlit road and grass came out glaring
BLOOM = 0.35           # the default 0.675 haloed the bright sky through the leaves


def post_process():
    """One unbound volume over the whole level: the template's light, a little darker."""
    v = actors.spawn_actor_from_class(unreal.PostProcessVolume, unreal.Vector(0, 0, 0))
    v.set_actor_label("PostProcess")
    v.set_editor_property("unbound", True)
    s = v.get_editor_property("settings")
    s.set_editor_property("override_auto_exposure_bias", True)
    s.set_editor_property("auto_exposure_bias", EXPOSURE_BIAS)
    s.set_editor_property("override_bloom_intensity", True)
    s.set_editor_property("bloom_intensity", BLOOM)
    v.set_editor_property("settings", s)
    log(f"post process: exposure {EXPOSURE_BIAS:+} EV, bloom {BLOOM}")


AERIAL_PERSPECTIVE = 4.0   # x the real atmosphere: at 1.0 ranges 10 km off kept full contrast
FOG = {"fog_density": 0.006, "fog_height_falloff": 0.06, "start_distance": 1500.0,
       "fog_max_opacity": 0.85}   # thin haze in the valleys that thickens with distance
FOG_Z_CM = 10000.0                # fog density is measured from here (valley floors ~0-200 m)


def set_props(obj, props):
    done = []
    for k, v in props.items():
        try:
            obj.set_editor_property(k, v)
            done.append(k)
        except Exception as e:   # names move between engine versions; leave that one at its default
            log(f"  {obj.get_name()}: no {k} ({e})")
    return done


def atmosphere():
    """Distance haze: the sky atmosphere's aerial perspective blues and flattens far ridges,
    the height fog adds a little murk low down."""
    for a in actors.get_all_level_actors():
        if isinstance(a, unreal.SkyAtmosphere):
            set_props(a.get_component_by_class(unreal.SkyAtmosphereComponent),
                      {"aerial_pespective_view_distance_scale": AERIAL_PERSPECTIVE})
        elif isinstance(a, unreal.ExponentialHeightFog):
            loc = a.get_actor_location()
            a.set_actor_location(unreal.Vector(loc.x, loc.y, FOG_Z_CM), False, False)
            set_props(a.get_component_by_class(unreal.ExponentialHeightFogComponent), FOG)
    log(f"atmosphere: aerial perspective x{AERIAL_PERSPECTIVE}, fog {FOG['fog_density']}")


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
    """The ribbon the rider sees, and the RideRoute the rider follows (it draws no road
    itself here)."""
    verts, tris, uvs = (os.path.join(DATA, f) for f in info["road_mesh"])
    mesh = unreal.WorldTools.mesh_from_buffers(verts, tris, f"{ASSETS}/Road", material, 1000.0, uvs)
    eal.save_loaded_asset(mesh)
    a = actors.spawn_actor_from_object(mesh, unreal.Vector(0, 0, 0))
    a.set_actor_label("Road")
    # it lies a few cm over the ground: its own shadow there drew a dark line along the edge
    a.static_mesh_component.set_editor_property("cast_shadow", False)

    pts = []
    with open(os.path.join(DATA, info["road"])) as f:
        next(f)
        for k, line in enumerate(f):
            if k % ROAD_POINT_EVERY == 0:
                x, y, z, _b = line.split(",")
                pts.append(unreal.Vector(float(x), float(y), float(z)))
    r = actors.spawn_actor_from_class(unreal.RideRoute, unreal.Vector(0, 0, 0))
    r.set_actor_label("RideRoute")
    r.set_editor_property("road_mesh", None)
    r.set_points(pts, True)
    log(f"road: {len(pts)} spline points")


WATER_DEEP = (0.012, 0.035, 0.04)   # linear: the colour of deep water
WATER_FADE_CM = 220.0                # depth over which it goes from clear to WATER_OPACITY[1]
WATER_OPACITY = (0.18, 0.9)


def water_material(path):
    """Translucent water lit per pixel (reflections): clear at the waterline, where the bed and
    the bank show through, darkening with depth (DepthFade on the scene depth)."""
    m = fresh(path, unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    m.set_editor_property("translucency_lighting_mode", unreal.TranslucencyLightingMode.TLM_SURFACE_PER_PIXEL_LIGHTING)
    col = node(m, unreal.MaterialExpressionConstant3Vector, -500, 0, constant=unreal.LinearColor(*WATER_DEEP, 1.0))
    mel.connect_material_property(col, "", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.connect_material_property(node(m, unreal.MaterialExpressionConstant, -500, 150, r=0.04), "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.connect_material_property(node(m, unreal.MaterialExpressionConstant, -500, 250, r=1.0), "", unreal.MaterialProperty.MP_SPECULAR)
    fade = node(m, unreal.MaterialExpressionDepthFade, -700, 400, fade_distance_default=WATER_FADE_CM, opacity_default=1.0)
    k = node(m, unreal.MaterialExpressionLinearInterpolate, -450, 400, const_a=WATER_OPACITY[0], const_b=WATER_OPACITY[1])
    wire(m, fade, k, "Alpha")
    mel.connect_material_property(k, "", unreal.MaterialProperty.MP_OPACITY)
    mel.recompile_material(m)
    return m


# bridges (riverlands_prep.bridges): UVs in metres. The Megascans beams are unwrapped scans, so
# each material tiles one rectangle of its texture (u0, v0, u1, v1) every (u, v) metres:
# the deck's boards (their grain along v, so the planks lie across the road), the beam's faces
BRIDGE_PLANKS = ("3D/Old_Wooden_Beam_vkbhcbg/Medium/vkbhcbg_tier_2/Textures/T_vkbhcbg_2K", (0.0, 0.36, 1.0, 0.98), (2.2, 4.2))
BRIDGE_BEAMS = ("3D/Wooden_Beam_uebpbetfa/Medium/uebpbetfa_tier_2/Textures/T_uebpbetfa_2K", (0.0, 0.1, 1.0, 1.0), (1.5, 3.0))
BRIDGE_STONE = ("3D/Japanese_Stone_Wall_ud0sdajfa/Medium/ud0sdajfa_tier_2/Textures/T_ud0sdajfa_2K", (0.0, 0.0, 1.0, 1.0), (3.0, 3.0))


def uv_surface_material(path, spec, fallback):
    """A Megascans B/N/ORM set on the mesh's UVs (metres): the rectangle spec[1] of the texture
    repeated every spec[2] metres."""
    prefix, (u0, v0, u1, v1), (tu, tv) = spec
    tex = {k: load(f"{MS}/{prefix}_{k}") for k in ("B", "N", "ORM")}
    if not all(tex.values()):
        return plain_material(path, fallback, 0.8)
    m = fresh(path, unreal.Material, unreal.MaterialFactoryNew())
    uv = node(m, unreal.MaterialExpressionTextureCoordinate, -1300, 200, u_tiling=1.0 / tu, v_tiling=1.0 / tv)
    fr = node(m, unreal.MaterialExpressionFrac, -1150, 200)
    wire(m, uv, fr)
    size = node(m, unreal.MaterialExpressionConstant2Vector, -1150, 320, r=u1 - u0, g=v1 - v0)
    mul = node(m, unreal.MaterialExpressionMultiply, -1000, 200)
    wire(m, fr, mul, "A")
    wire(m, size, mul, "B")
    off = node(m, unreal.MaterialExpressionConstant2Vector, -1000, 320, r=u0, g=v0)
    add = node(m, unreal.MaterialExpressionAdd, -850, 200)
    wire(m, mul, add, "A")
    wire(m, off, add, "B")
    # Megascans textures stream as virtual textures: tex_sample picks the matching sampler
    outs = {k: tex_sample(m, tex[k], kind, add, -600, y)
            for k, (y, kind) in {"B": (0, "colour"), "N": (300, "normal"), "ORM": (600, "masks")}.items()}
    mel.connect_material_property(outs["B"], "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.connect_material_property(outs["N"], "RGB", unreal.MaterialProperty.MP_NORMAL)
    mel.connect_material_property(outs["ORM"], "R", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)
    mel.connect_material_property(outs["ORM"], "G", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.recompile_material(m)
    errors = unreal.WorldTools.material_errors(m)
    if errors:
        unreal.log_warning(f"{path}: {errors}")
    return m


def bridges(info):
    name = info.get("bridges")
    if not name or not os.path.exists(os.path.join(DATA, f"{name}_verts.f32")):
        return
    p = lambda s: os.path.join(DATA, f"{name}_{s}")
    mats = [uv_surface_material(f"{MATS}/M_BridgePlanks", BRIDGE_PLANKS, (0.18, 0.12, 0.07)),
            uv_surface_material(f"{MATS}/M_BridgeStone", BRIDGE_STONE, (0.3, 0.29, 0.27)),
            uv_surface_material(f"{MATS}/M_BridgeBeams", BRIDGE_BEAMS, (0.2, 0.14, 0.08))]
    mesh = unreal.WorldTools.mesh_from_parts(p("verts.f32"), p("tris.i32"), f"{ASSETS}/SM_Bridges", mats,
                                             p("normals.f32"), "", p("groups.i32"), 200.0, True, p("uvs.f32"))
    eal.save_loaded_asset(mesh)
    a = actors.spawn_actor_from_object(mesh, unreal.Vector(0, 0, 0))
    a.set_actor_label("Bridges")
    log("bridges")
    # the roadside fences, in the beams' timber
    f = info.get("fences")
    if f and os.path.exists(os.path.join(DATA, f"{f}_verts.f32")):
        q = lambda s_: os.path.join(DATA, f"{f}_{s_}")
        mesh = unreal.WorldTools.mesh_from_parts(q("verts.f32"), q("tris.i32"), f"{ASSETS}/SM_Fences", [mats[2]],
                                                 q("normals.f32"), "", q("groups.i32"), 200.0, True, q("uvs.f32"))
        eal.save_loaded_asset(mesh)
        a = actors.spawn_actor_from_object(mesh, unreal.Vector(0, 0, 0))
        a.set_actor_label("Fences")
        log("fences")


def water(info, material):
    mesh = unreal.WorldTools.mesh_from_buffers(os.path.join(DATA, info["water_verts"]),
                                              os.path.join(DATA, info["water_tris"]),
                                              f"{ASSETS}/Water", material, 1000.0)
    eal.save_loaded_asset(mesh)
    a = actors.spawn_actor_from_object(mesh, unreal.Vector(0, 0, 0))
    a.set_actor_label("Water")
    a.static_mesh_component.set_editor_property("cast_shadow", False)
    log("water")


TREES = "/Game/Riverlands/Trees"   # made by riverlands_trees.py
TREE_MODELS = {   # species in trees.csv: models (SM_<name>), placeholders where none exist yet
    "broadleaf": ["Broadleaf_A", "Broadleaf_B", "Broadleaf_C"],
    "birch": ["Birch_A", "Birch_B"],
    "pine": ["Pine_A", "Pine_B"],
    "spruce": ["Spruce_A", "Spruce_B"],
    "twisted": ["Twisted_A", "Twisted_B"],
    "dead": ["Broadleaf_C"],
}
# Godot's autumn: prep splits the broadleaves by palette (broadleaf_<palette>), birches are gold
# and twisted trees red. Their PVE leaves are greyed first (the "Controls" vectors are
# saturation, brightness, gamma), then tinted: tinting the green straight turned it brown.
# (leaf colour, light through the leaves), linear; None keeps the model's own green. The light
# through them is what makes a tree against the sun glow gold instead of brown
AUTUMN_LEAVES = {
    "green": None,
    "yellow": ((1.0, 0.60, 0.015), (1.6, 0.96, 0.02)),
    "orange": ((1.0, 0.30, 0.01), (1.6, 0.45, 0.01)),
    "red": ((0.92, 0.05, 0.015), (1.8, 0.07, 0.01)),
    "birch": ((1.0, 0.72, 0.04), (1.6, 1.12, 0.06)),
}
TREE_LEAVES = {"birch": "birch", "twisted": "red"}
TREE_PALETTES = ("green", "yellow", "orange", "red")   # riverlands_prep.AUTUMN_PALETTES
LEAF_SLOT = 1   # PVE deciduous models: 0 bark, 1 leaves, 2 bark
PVE_LEAVES = "/ProceduralVegetationEditor/SampleAssets/StarterContent/DeciduousTree_01/Materials/MI_LeafTree_01_Foliage"


def bare_mesh(mesh):
    """SM_X_Bare: a copy of a PVE tree for leafless trees (leaves hidden by an opacity-0
    material, M_Hidden). Under Nanite Foliage the models keep their shape as voxels far off, and
    voxels ignore the opacity mask, so hidden leaves came back at a distance. The copy keeps
    triangles at every distance. The original is shared with the leafy species and isn't touched."""
    path = mesh.get_path_name().split(".")[0]
    if path.endswith("_Bare"):
        return mesh
    copy = load(path + "_Bare") or eal.duplicate_asset(path, path + "_Bare")
    if not copy:
        raise RuntimeError(f"can't copy {path}")
    none = unreal.NaniteShapePreservation.NONE
    ns = copy.get_editor_property("nanite_settings")
    if ns.get_editor_property("shape_preservation") != none:
        ns.set_editor_property("shape_preservation", none)
        unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem).set_nanite_settings(copy, ns, True)
        if copy.get_editor_property("nanite_settings").get_editor_property("shape_preservation") != none:
            raise RuntimeError(f"{path}_Bare still keeps its shape as voxels")
        eal.save_loaded_asset(copy)
        log(f"{path}_Bare: made, no voxels")
    return copy


def tinted_leaves(path, c, glow=None):
    """The PVE deciduous leaves in colour c (linear): base colour, back side and the light
    through them. With glow (the colour of that light) the leaf texture is greyed first, so
    the colours alone set the hue."""
    mi = fresh(path, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(mi, load(PVE_LEAVES))
    vec = {"BaseColor Tint Leaves": c, "BaseColor Tint Leaf Backside": c,
           "Translucency Tint": glow or (c[0] * 0.8, c[1] * 0.6, c[2] * 0.4)}
    if glow:
        vec.update({"BaseColor Controls Leaves": (0.0, 1.0, 1.0), "BaseColor Controls Leaf Backside": (0.0, 0.7, 1.0),
                    "Translucency Controls": (0.0, 1.5, 1.1)})
    for name, v in vec.items():
        mel.set_material_instance_vector_parameter_value(mi, name, unreal.LinearColor(*v, 1.0))
    mel.update_material_instance(mi)
    eal.save_loaded_asset(mi)
    return mi


def trees(info):
    t = actors.spawn_actor_from_class(unreal.TreeField, unreal.Vector(0, 0, 0))
    t.set_actor_label("Trees")
    t.set_editor_property("csv_file", data_file(info["trees"]))
    species = t.get_editor_property("species")
    # (csv species, model group, leaves)
    wanted = [(n, n, TREE_LEAVES.get(n)) for n in TREE_MODELS] + [(f"broadleaf_{p}", "broadleaf", p) for p in TREE_PALETTES]
    leaves, found = {}, []
    for name, group, leaf in wanted:
        meshes = [m for m in (load(f"{TREES}/SM_{x}") for x in TREE_MODELS[group]) if m]
        if group not in species or not meshes:
            continue
        sp = species[group] if name == group else unreal.TreeSpecies()
        sp.set_editor_property("size_m", species[group].get_editor_property("size_m"))
        sp.set_editor_property("meshes", meshes)
        sp.set_editor_property("keep_proportions", True)
        if AUTUMN_LEAVES.get(leaf):
            if leaf not in leaves:
                leaves[leaf] = tinted_leaves(f"{MATS}/MI_Leaves_{leaf}", *AUTUMN_LEAVES[leaf])
            mats = [None] * (LEAF_SLOT + 1)
            mats[LEAF_SLOT] = leaves[leaf]
            sp.set_editor_property("materials", mats)
        species[name] = sp
        found.append(f"{name} {len(meshes)}")
    t.set_editor_property("species", species)
    t.rebuild()
    log(f"trees: {t.get_tree_count()} (models: {', '.join(found) or 'none, placeholders'})")


# roadside props (props.csv from riverlands_prep.py, species "<kind><variant>"): per kind the
# meshes in the order of prep's PROP_KINDS weights, the share of a prop's height sunk into the
# ground, and the cull distance. Megascans scans are real size: a prop's scale is relative to it.
FAB = "/Game/Fab"   # the non-Megascans ones made usable by tools/fix_fab_assets.py
def ms3d(folder, tier=None):
    code = folder.rsplit("_", 1)[1]
    return f"{M3D}/{folder}/Medium/{code}_tier_2/StaticMeshes/{tier or code + '_tier_2'}"
PROPS = {
    "boulder": ([ms3d("Nordic_Forest_Cluster_Medium_xisgcic"), ms3d("Nordic_Forest_Ledge_Moss_Small_02_tlnvecpfa"),
                 ms3d("Granite_Boulder_rjxuY"), ms3d("Icelandic_Boulder_sjfrI"), ms3d("Nordic_Boulder_vi2gecbmw"),
                 ms3d("Mossy_Forest_Boulder_wgsqdh2"), ms3d("Japanese_Mossy_Boulder_ve1hda1"),
                 f"{FAB}/Orange_Moss_Boulder_Photoscan/orange_moss_boulder_photoscan/StaticMeshes/orange_moss_boulder_photoscan"], 0.2),
    "rubble": ([ms3d("Limestone_Rubble_ubxbejwda"), ms3d("Sandstone_Rocky_Ground_vd3oeic"), ms3d("Tundra_Rocky_Ground_vjepbafmw")], 0.1),
    "deadwood": ([ms3d("Fallen_Log_rjjw2"), ms3d("Fallen_Pine_Tree_rfgxx"), ms3d("Fallen_Pine_Tree_rfixH"),
                  ms3d("Nordic_Forest_Tree_Fallen_Medium_tkerbglda"), ms3d("Mossy_Tree_Branch_qdupS")], 0.1),
    "flowerbush": ([f"{FAB}/Multi_Color_Butterfly_Bush/GLB_Multi_Color/StaticMeshes/GLB_Multi_Color"], 0.05),
    "guidepost": ([f"{FAB}/Guideposts/guideposts/StaticMeshes/guideposts"], 0.15),
    "marker": ([ms3d("Japanese_Stone_Pillar_uddocimqx")], 0.12),
    "memorial": ([ms3d("Japanese_Gravestone_ucmmfjgfa")], 0.08),
    "bones": ([f"{FAB}/Animal_Carcasses_Pack/Deer", f"{FAB}/Animal_Carcasses_Pack/WildCat"], 0.15),
    "cliff": ([ms3d("Desert_Western_Cliff_Layered_XL_14_vjrmfb1ab"),
               f"{M3D}/Desert_American_Rock_Cliff_Sandstone_Large_01_xgnlfc0/Medium/SM_xgnlfc0_tier_2/StaticMeshes/SM_xgnlfc0_tier_2"], 0.45),
    "trail": ([f"{FAB}/Forest_trail_path/forest_trail_path/StaticMeshes/forest_trail_path"], 0.5),
    "planks": ([f"{M3D}/Urban_Shanty_Town_Fence_Wood_Modular_01_zglgcaagq/Medium/SM_zglgcaagq_tier_2/StaticMeshes/zglgcaagq_LOD2_TIER2_00{i}"
                for i in range(3)], 0.03),
    "shrub": ([f"{TREES}/SM_Shrub_A", f"{TREES}/SM_Twisted_B"], 0.05),
    "wall": ([ms3d("Japanese_Stone_Wall_ud0sdajfa")], 0.05),
    "fence_rail": ([ms3d("Modular_Fence_ufflaitdw", "ufflaitdw_LOD0_TIER2_001")], 0.08),
    "fence_post": ([ms3d("Modular_Fence_ufflaitdw", "ufflaitdw_LOD0_TIER2_000")], 0.08),
}
PROPS_CULL_M = 400.0
PIVOT_AT_END = {"fence_rail", "planks"}   # placed by their pivot; everything else by the middle of its bounds


def props(info):
    """Rocks, deadwood, shrubs, fences and walls along the road: a second TreeField (placed by
    height, keeping proportions, the lowest point sunk into the ground), one species per mesh
    so each keeps its natural size."""
    if not info.get("props"):
        return
    t = actors.spawn_actor_from_class(unreal.TreeField, unreal.Vector(0, 0, 0))
    t.set_actor_label("Props")
    t.set_editor_property("csv_file", data_file(info["props"]))
    t.set_editor_property("cull_distance", PROPS_CULL_M * 100.0)
    species, missing = {}, []
    for kind, (paths, sink) in PROPS.items():
        for v, path in enumerate(paths):
            mesh = load(path)
            if not mesh:
                missing.append(f"{kind}{v}")
                continue
            allow_instancing(mesh)
            b = mesh.get_bounding_box()
            height = (b.max.z - b.min.z) / 100.0
            sp = unreal.TreeSpecies()
            sp.set_editor_property("meshes", [mesh])
            sp.set_editor_property("keep_proportions", True)
            sp.set_editor_property("size_m", unreal.Vector2D(height, height))
            sp.set_editor_property("sink_m", sink * height)
            sp.set_editor_property("center_on_bounds", kind not in PIVOT_AT_END)
            species[f"{kind}{v}"] = sp
    t.set_editor_property("species", species)
    t.rebuild()
    log(f"props: {t.get_tree_count()} from {len(species)} meshes" + (f", missing {missing}" if missing else ""))


def main():
    unreal.AssetRegistryHelpers.get_asset_registry().search_all_assets(True)   # wait for the scan
    info = json.load(open(os.path.join(DATA, "landscape.json")))
    eal.make_directory(MATS)
    new_level()
    aim_sun(info)
    post_process()
    atmosphere()
    global CORE_STEP_M
    CORE_STEP_M = info["core"]["step_m"]
    ground = megascans_ground(f"{MATS}/M_Ground", info["layers"], grass_types(clump_meshes(info)))
    core = make_landscape(info["core"], ground, "Landscape_Core")
    paint(core, info["layers"], f"{ASSETS}/Layers")
    far = make_landscape(info["far"], ground, "Landscape_Far")
    paint(far, info["layers"], f"{ASSETS}/Layers", info["far_layers_dir"])
    road(info, road_material(f"{MATS}/M_Road", info["road_half_width_m"], info["road_shoulder_m"]))
    water(info, water_material(f"{MATS}/M_Water"))
    bridges(info)
    trees(info)
    props(info)
    levels.save_current_level()
    eal.save_directory(ASSETS, only_if_is_dirty=True, recursive=True)
    log("saved")


def run(entry, tag):
    """Runs a build entry point; a failure is logged, then the editor quits all the same."""
    try:
        entry()
    except Exception as e:   # make a failure visible in the log, then still quit
        unreal.log_error(f"[{tag}] FAILED: {e!r}")
        import traceback
        unreal.log_error(traceback.format_exc())
    finally:
        if os.environ.get("RIVERLANDS_KEEP_OPEN") != "1":
            unreal.SystemLibrary.quit_editor()


# run as the editor's script; imported (trans_build.py uses its helpers), it only defines them
if __name__ == "__main__":
    run(main, "riverlands")
