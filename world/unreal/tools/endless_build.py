"""Builds the Unreal Endless level (/Game/Endless/Endless), headless:

    tools/endless_build.sh

Unlike the other levels there's nothing to export or bake: the world is generated while you
ride by AEndlessWorld (Source/SporterlayWorld/EndlessWorld.*, a C++ port of the Godot world's
generator in scripts/worlds/endless). This script only sets the level up: the template's sky
and lights, Riverlands' post process and haze, the ground and road materials, and the
EndlessWorld actor. The seed is the actor's (7), or -seed= on the command line.
"""

import json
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


# ground textures (Megascans surfaces): detail on top of the Godot world's colours
GROUND_TEX = {
    "grass": ("Surfaces/Wild_Grass_oilpd0/Medium/oilpd0_tier_2/Textures/T_oilpd0_2K", 3.0),
    "gravel": ("Surfaces/Gravel_Ground_vixscfddw/Medium/vixscfddw_tier_2/Textures/T_vixscfddw_2K", 3.0),
    "rock": ("Surfaces/Layered_Rock_Cliff_thfkchjs/Medium/thfkchjs_tier_2/Textures/T_thfkchjs_2K", 8.0),
}
# grass is the Megascans albedo tinted by the vertex colour relative to the valley's own green
# (Godot's toon greens as they are came out lime): the valley gets the real grass, autumn,
# dusk and the brown patches shift from there. Gravel and rock take the vertex colour with
# the texture's light and dark.
VALLEY_GREEN = tuple(c ** 2.2 for c in (0.36, 0.52, 0.22))   # sRGB, between its two greens
GRASS_TINT_POWER = 0.5   # the tint is softened (the square root): full, autumn came out orange
GRASS_TINT_MAX = 2.5
# EndlessBiomes.color's canyon bands (sRGB) and where they change, every 1/0.11 m up
BANDS = [(0.70, 0.34, 0.20), (0.82, 0.48, 0.28), (0.90, 0.76, 0.58), (0.56, 0.38, 0.34)]
BAND_EDGES = (1.4, 2.3, 3.1)


def ground_material(path):
    """The tiles' vertex colours are the Godot world's (sRGB; alpha: canyon). Textures add
    detail under them: each texture's colour divided by its own average (its smallest mip)
    keeps the vertex colour's hue and brightness while the grass, gravel or rock shows
    through. Grass on the flat, gravel on the canyon's flats, rock on steep ground (projected
    from the side); the canyon's sandstone bands are drawn per pixel, as Godot's shader does."""
    texs = {k: [rb.load(f"{rb.MS}/{p}_{c}") for c in ("B", "N", "ORM")] for k, (p, _) in GROUND_TEX.items()}
    if not all(all(v) for v in texs.values()):
        log("ground: Megascans surfaces missing, plain vertex colour")
        return plain_ground_material(path)
    m = rb.fresh(path, unreal.Material, unreal.MaterialFactoryNew())
    E = unreal

    def N(cls, x, y, **kw):
        if cls is E.MaterialExpressionComponentMask:   # every channel said, the rest off
            kw = {c: kw.get(c, False) for c in "rgba"}
        return node(m, cls, x, y, **kw)

    def rg(v, x, y):
        e = N(E.MaterialExpressionComponentMask, x, y, r=True, g=True)
        wire(m, v, e)
        return e

    def const3(c, x, y):
        return N(E.MaterialExpressionConstant3Vector, x, y, constant=unreal.LinearColor(*c, 1.0))

    def op(cls, a, b, x, y, ao="", bo=""):
        e = N(cls, x, y)
        wire(m, a, e, "A", ao)
        wire(m, b, e, "B", bo)
        return e

    def lerp(a, b, t, x, y, ao="", bo="", to=""):
        e = N(E.MaterialExpressionLinearInterpolate, x, y)
        wire(m, a, e, "A", ao)
        wire(m, b, e, "B", bo)
        wire(m, t, e, "Alpha", to)
        return e

    def sstep(lo, hi, v, x, y):
        e = N(E.MaterialExpressionSmoothStep, x, y)
        wire(m, rb.scalar(m, lo, x - 150, y), e, "Min")
        wire(m, rb.scalar(m, hi, x - 150, y + 60), e, "Max")
        wire(m, v, e, "Value")
        return e

    def lum(v, x, y):
        return op(E.MaterialExpressionDotProduct, v, const3((0.3, 0.59, 0.11), x - 150, y + 60), x, y)

    # projections: from above for grass and gravel, from the side for rock
    wp = N(E.MaterialExpressionWorldPosition, -4000, 0)
    xy = N(E.MaterialExpressionComponentMask, -3800, 0, r=True, g=True)
    wire(m, wp, xy)
    xz = N(E.MaterialExpressionComponentMask, -3800, 100, r=True, b=True)
    wire(m, wp, xz)
    yz = N(E.MaterialExpressionComponentMask, -3800, 200, g=True, b=True)
    wire(m, wp, yz)
    nrm = N(E.MaterialExpressionVertexNormalWS, -4000, 400)
    nabs = N(E.MaterialExpressionAbs, -3800, 400)
    wire(m, nrm, nabs)
    face_y = N(E.MaterialExpressionSaturate, -3400, 400)
    d = op(E.MaterialExpressionSubtract, nabs, nabs, -3600, 400, "G", "R")
    big = N(E.MaterialExpressionMultiply, -3500, 400, const_b=1000.0)
    wire(m, d, big, "A")
    wire(m, big, face_y)
    side = lerp(yz, xz, face_y, -3200, 200)
    ny = N(E.MaterialExpressionComponentMask, -3800, 550, b=True)
    wire(m, nrm, ny)

    uvs = {}
    for k, (_, metres) in GROUND_TEX.items():
        src = side if k == "rock" else xy
        uv = N(E.MaterialExpressionMultiply, -3000, 100 * len(uvs), const_b=1.0 / (metres * 100.0))
        wire(m, src, uv, "A")
        uvs[k] = rg(uv, -2850, 100 * len(uvs))
    smp, avg = {}, {}
    for i, (k, t) in enumerate(texs.items()):
        y0 = -1200 + 700 * i
        smp[k] = [rb.tex_sample(m, tex, kind, uvs[k], -2700, y0 + 150 * j)
                  for j, (tex, kind) in enumerate(zip(t, ("colour", "normal", "masks")))]
        a = rb.tex_sample(m, t[0], "colour", uvs[k], -2700, y0 + 450)
        a.set_editor_property("mip_value_mode", unreal.TextureMipValueMode.TMVM_MIP_LEVEL)
        a.set_editor_property("const_mip_value", 12)
        avg[k] = a

    vc = N(E.MaterialExpressionVertexColor, -3000, 1500)
    vlin = N(E.MaterialExpressionPower, -2800, 1500, const_exponent=2.2)
    wire(m, vc, vlin, "Base", "")   # RGB only (the power keeps A, unused)
    vrgb = N(E.MaterialExpressionComponentMask, -2650, 1500, r=True, g=True, b=True)
    wire(m, vlin, vrgb)
    canyon = N(E.MaterialExpressionMultiply, -2800, 1650, const_b=1.0)
    wire(m, vc, canyon, "A", "A")

    # how steep: rock from 0.8 down to 0.62 (canyon 0.5) of the normal's up component
    steep = N(E.MaterialExpressionOneMinus, -2200, 700)
    st_lo = sstep(0.62, 0.8, ny, -2500, 650)
    st_canyon = sstep(0.5, 0.8, ny, -2500, 800)
    st = lerp(st_lo, st_canyon, canyon, -2350, 700)
    wire(m, st, steep)

    def mix3(k_flat_a, k_flat_b, k_steep, idx, out, x, y):
        flat = lerp(smp[k_flat_a][idx], smp[k_flat_b][idx], canyon, x, y, out, out)
        return lerp(flat, smp[k_steep][idx], steep, x + 200, y, "", out)

    tex = mix3("grass", "gravel", "rock", 0, "RGB", -1900, -400)
    flat_avg = lerp(avg["grass"], avg["gravel"], canyon, -1900, -200, "RGB", "RGB")
    tex_avg = lerp(flat_avg, avg["rock"], steep, -1700, -200, "", "RGB")
    safe_avg = N(E.MaterialExpressionMax, -1500, -200, const_b=0.004)
    wire(m, tex_avg, safe_avg, "A")
    lratio = op(E.MaterialExpressionDivide, lum(tex, -1500, -450), lum(safe_avg, -1500, -50), -1300, -450)
    not_grass = N(E.MaterialExpressionSaturate, -1450, -150)
    wire(m, op(E.MaterialExpressionAdd, canyon, steep, -1550, -150), not_grass)
    tinted = op(E.MaterialExpressionMultiply, vrgb, lratio, -1100, -450)
    rel = op(E.MaterialExpressionDivide, vrgb, const3(VALLEY_GREEN, -1300, 100), -1150, 50)
    rel_p = N(E.MaterialExpressionPower, -1100, 50, const_exponent=GRASS_TINT_POWER)
    wire(m, rel, rel_p, "Base")
    rel_c = N(E.MaterialExpressionMin, -1050, 50, const_b=GRASS_TINT_MAX)
    wire(m, rel_p, rel_c, "A")
    grass = op(E.MaterialExpressionMultiply, smp["grass"][0], rel_c, -950, -150, "RGB")
    base = lerp(grass, tinted, not_grass, -850, 0)

    # canyon bands: band = fmod(height x 0.11 + wobble, 4), a colour per band, on steep canyon ground
    zm = N(E.MaterialExpressionComponentMask, -3800, 1900, b=True)
    wire(m, wp, zm)
    zs = N(E.MaterialExpressionMultiply, -3600, 1900, const_b=0.11 / 100.0)
    wire(m, zm, zs, "A")
    wob_uv = N(E.MaterialExpressionMultiply, -3600, 2050, const_b=1.0 / 40000.0)
    wire(m, xy, wob_uv, "A")
    wob = rb.tex_sample(m, texs["rock"][0], "colour", rg(wob_uv, -3500, 2150), -3400, 2050)
    wob_s = N(E.MaterialExpressionMultiply, -3200, 2050, const_b=3.0)
    wire(m, wob, wob_s, "A", "R")
    band_in = op(E.MaterialExpressionAdd, zs, wob_s, -3000, 1950)
    band = N(E.MaterialExpressionFmod, -2800, 1950)
    wire(m, band_in, band, "A")
    wire(m, rb.scalar(m, 4.0, -3000, 2100), band, "B")
    # fmod keeps the sign: below 0 m the bands run on from 4
    neg = N(E.MaterialExpressionAdd, -2650, 2050, const_b=4.0)
    wire(m, band, neg, "A")
    band = N(E.MaterialExpressionFmod, -2500, 1950)
    wire(m, neg, band, "A")
    wire(m, rb.scalar(m, 4.0, -2650, 2150), band, "B")
    col = const3([c ** 2.2 for c in BANDS[0]], -2300, 1800)
    for i, edge in enumerate(BAND_EDGES):
        past = N(E.MaterialExpressionSubtract, -2300, 1950 + 120 * i, const_b=edge)
        wire(m, band, past, "A")
        hard = N(E.MaterialExpressionMultiply, -2150, 1950 + 120 * i, const_b=50.0)
        wire(m, past, hard, "A")
        t = N(E.MaterialExpressionSaturate, -2000, 1950 + 120 * i)
        wire(m, hard, t)
        col = lerp(col, const3([c ** 2.2 for c in BANDS[i + 1]], -2000, 1850 + 120 * i), t, -1800, 1900 + 120 * i)
    rock_l = op(E.MaterialExpressionDivide, lum(smp["rock"][0], -1600, 1700), lum(avg["rock"], -1600, 1800), -1400, 1750)
    banded = op(E.MaterialExpressionMultiply, col, rock_l, -1200, 1800)
    rock_steep = N(E.MaterialExpressionOneMinus, -1400, 1500)
    wire(m, sstep(0.5, 0.8, ny, -1600, 1450), rock_steep)
    band_w = op(E.MaterialExpressionMultiply, canyon, rock_steep, -1200, 1500)
    final = lerp(base, banded, band_w, -700, 200)
    mel.connect_material_property(final, "", MP.MP_BASE_COLOR)

    nmap = mix3("grass", "gravel", "rock", 1, "RGB", -1900, 500)
    mel.connect_material_property(nmap, "", MP.MP_NORMAL)
    for ch, prop, y in (("R", MP.MP_AMBIENT_OCCLUSION, 900), ("G", MP.MP_ROUGHNESS, 1100)):
        mel.connect_material_property(mix3("grass", "gravel", "rock", 2, ch, -1900, y), "", prop)
    mel.connect_material_property(rb.scalar(m, 0.3, -700, 1300), "", MP.MP_SPECULAR)
    mel.recompile_material(m)
    return m


def plain_ground_material(path):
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


SANDSTONE_MAT = None


def kinds():
    out, missing = {}, []
    leaves = {"bare": hidden_material()}
    clumps = {}
    for name, (paths, height, sink, centre, cull, shadows, leaf, tint) in KINDS.items():
        meshes = [m for m in (rb.load(p) for p in paths) if m]
        if leaf == "bare":
            meshes = [rb.bare_mesh(m) for m in meshes]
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
            if name in ("hoodoo", "sandrock") and SANDSTONE_MAT:
                per_mesh.append(SANDSTONE_MAT)
            elif tint:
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


# --- landmarks (AEndlessWorld.Landmarks; planned where Godot's EndlessLandmarks puts them) ---
TRANS = "/Game/Transylvania"
TRANS_DATA = os.path.join(rb.PROJECT, "Generated", "transylvania-7", "landscape.json")
CASTLE_MESHES = ["SM_CastleStone", "SM_CastleRoof", "SM_Windows_dark", "SM_Windows_warm", "SM_Windows_blood"]
WALL = rb.ms3d("Japanese_Stone_Wall_ud0sdajfa")
PILLAR = rb.ms3d("Japanese_Stone_Pillar_uddocimqx")
RUBBLE = rb.ms3d("Limestone_Rubble_ubxbejwda")
GUIDEPOST = "/Game/Fab/Guideposts/guideposts/StaticMeshes/guideposts"
PLANKS, BEAMS = "/Game/Riverlands/Materials/M_BridgePlanks", "/Game/Riverlands/Materials/M_BridgeBeams"
CUBE = "/Engine/BasicShapes/Cube"
LAKE_R, LAKE_LEVEL = 52.0, -1.6   # EndlessLandmarks.LAKE_R; the water under the frame (road height)


def rotz(v, yaw_deg):
    a = math.radians(yaw_deg)
    return (v[0] * math.cos(a) - v[1] * math.sin(a), v[0] * math.sin(a) + v[1] * math.cos(a), v[2])


def piece(mesh, at_m, yaw=0.0, scale=(1.0, 1.0, 1.0), mats=None, shadows=True, ground=False, anchor=True):
    """A landmark piece: with anchor, the middle of the mesh's footprint and its lowest point
    go to at_m (m, the landmark's frame); else its pivot does."""
    if isinstance(scale, (int, float)):
        scale = (scale, scale, scale)
    off = (0.0, 0.0, 0.0)
    if anchor:
        b = mesh.get_bounding_box()
        c = ((b.min.x + b.max.x) / 2 * scale[0], (b.min.y + b.max.y) / 2 * scale[1], b.min.z * scale[2])
        off = rotz(c, yaw)
    loc = unreal.Vector(at_m[0] * 100 - off[0], at_m[1] * 100 - off[1], at_m[2] * 100 - off[2])
    p = unreal.LandmarkPiece()
    p.set_editor_property("mesh", mesh)
    p.set_editor_property("local", unreal.Transform(loc, unreal.Rotator(0, 0, yaw), unreal.Vector(*scale)))
    if mats:
        p.set_editor_property("materials", mats)
    p.set_editor_property("shadows", shadows)
    p.set_editor_property("on_ground", ground)
    return p


def size_of(mesh):
    b = mesh.get_bounding_box()
    return ((b.max.x - b.min.x) / 100, (b.max.y - b.min.y) / 100, (b.max.z - b.min.z) / 100)


def kit(pieces):
    k = unreal.LandmarkKit()
    k.set_editor_property("pieces", [p for p in pieces if p])
    return k


def castle_kit():
    """Transylvania's castle (its meshes are in that level's coordinates): moved so its centre
    is the frame's origin (the crag's top) and turned so its forward runs along the road."""
    info = json.load(open(TRANS_DATA))
    c, f = info["castle_centre_cm"], info["castle_fwd"]
    yaw = -math.degrees(math.atan2(f[1], f[0]))
    loc = rotz((-c[0], -c[1], -c[2]), yaw)
    out = []
    for name in CASTLE_MESHES:
        mesh = rb.load(f"{TRANS}/{name}")
        if not mesh:
            continue
        p = unreal.LandmarkPiece()
        p.set_editor_property("mesh", mesh)
        p.set_editor_property("local", unreal.Transform(unreal.Vector(*loc), unreal.Rotator(0, 0, yaw), unreal.Vector(1, 1, 1)))
        p.set_editor_property("shadows", "Windows" not in name)
        out.append(p)
    return kit(out) if out else None


GATE_CLIFF = rb.ms3d("Desert_Western_Cliff_Layered_XL_14_vjrmfb1ab")
WORLD_ALIGNED = "/Engine/Functions/Engine_MaterialFunctions01/Texturing/WorldAlignedTexture"
WORLD_ALIGNED_NORMAL = "/Engine/Functions/Engine_MaterialFunctions01/Texturing/WorldAlignedNormal"
SANDSTONE_TINT = (1.25, 0.78, 0.55)   # x the layered rock's albedo: the canyon's red sandstone
SANDSTONE_TILE_CM = 800.0


def sandstone_material(path):
    """The sandstone scans came out near black here: the canyon's layered rock projected from
    the three world axes (no UVs), tinted red, for the gate and the canyon's rocks."""
    t = {k: rb.load(f"{rb.MS}/{GROUND_TEX['rock'][0]}_{k}") for k in ("B", "N")}
    if not all(t.values()):
        return None
    m = rb.fresh(path, unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("used_with_instanced_static_meshes", True)
    m.set_editor_property("used_with_nanite", True)
    outs = []
    for k, func, y in (("B", WORLD_ALIGNED, 0), ("N", WORLD_ALIGNED_NORMAL, 400)):
        to = node(m, unreal.MaterialExpressionTextureObject, -900, y, texture=t[k])
        if k == "N":
            to.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
        size = node(m, unreal.MaterialExpressionConstant3Vector, -900, y + 120,
                    constant=unreal.LinearColor(SANDSTONE_TILE_CM, SANDSTONE_TILE_CM, SANDSTONE_TILE_CM, 1))
        f = node(m, unreal.MaterialExpressionMaterialFunctionCall, -600, y)
        f.set_material_function(rb.load(func))
        wire(m, to, f, "TextureObject")
        wire(m, size, f, "TextureSize")
        outs.append(f)
    tint = node(m, unreal.MaterialExpressionMultiply, -300, 0)
    wire(m, outs[0], tint, "A", "XYZ Texture")
    wire(m, node(m, unreal.MaterialExpressionConstant3Vector, -450, 150, constant=unreal.LinearColor(*SANDSTONE_TINT, 1)), tint, "B")
    mel.connect_material_property(tint, "", MP.MP_BASE_COLOR)
    mel.connect_material_property(outs[1], "XYZ Texture", MP.MP_NORMAL)
    m.set_editor_property("tangent_space_normal", False)
    mel.connect_material_property(rb.scalar(m, 0.9, -300, 300), "", MP.MP_ROUGHNESS)
    mel.recompile_material(m)
    return m
GATE_HEIGHT_M = 26.0


def gate_kit():
    """The canyon's arch (Godot's CanyonRocks._arch): no arch here, so a gate of two layered
    sandstone cliffs either side of the road, their long side along it, the second turned round
    (the large sandstone scan leant out over the road)."""
    mesh = rb.load(GATE_CLIFF)
    if not mesh:
        return None
    sx, sy, sz = size_of(mesh)
    log(f"gate cliff: {sx:.1f} x {sy:.1f} x {sz:.1f} m")
    out = []
    for side, along, turn in ((1, -6.0, 0.0), (-1, 7.0, 180.0)):
        yaw = (0.0 if sx >= sy else 90.0) + turn
        depth = min(sx, sy)
        s = GATE_HEIGHT_M / sz
        inner = ROAD_HALF_WIDTH_M + ROAD_SHOULDER_M + 3.0
        out.append(piece(mesh, (along, side * (inner + depth * s / 2), -2.5), yaw, s,
                         [SANDSTONE_MAT] if SANDSTONE_MAT else None, ground=True))
    return kit(out)


def fort_kit():
    """The canyon's ruined fort: a yard of broken stone walls with gaps, two stumps of towers,
    rubble (Godot's comes from the Raft pack, which this side doesn't have)."""
    wall, pillar, rubble = rb.load(WALL), rb.load(PILLAR), rb.load(RUBBLE)
    if not wall:
        return None
    import random
    rng = random.Random(17)
    stone = [SANDSTONE_MAT] if SANDSTONE_MAT else None   # built from the canyon's own stone
    out = []
    wx, wy, wz = size_of(wall)
    along_x = wx >= wy
    seg = max(wx, wy)
    half = 12.0
    for side in range(4):
        a = side * 90.0
        t = -half + seg * 0.5
        while t < half:
            if rng.random() > 0.3:   # a gap now and then
                h = 3.5 * rng.uniform(0.55, 1.1) / wz
                s = 3.5 / wz
                pos = rotz((t, half, 0.0), a)
                out.append(piece(wall, pos, a + (0.0 if along_x else 90.0) + rng.uniform(-3, 3), (s, s, h), stone, ground=True))
            elif rubble:
                rs = 1.2 / size_of(rubble)[2]
                out.append(piece(rubble, rotz((t, half, 0.0), a), rng.uniform(0, 360), rs, stone, ground=True))
            t += seg * 3.5 / wz * 1.02
    if pillar:
        ps = 7.0 / size_of(pillar)[2]
        for corner in ((-half, -half), (half, half)):
            out.append(piece(pillar, (corner[0], corner[1], -0.3), rng.uniform(0, 90), (ps * 2.5, ps * 2.5, ps), stone, ground=True))
    return kit(out)


def water_disc(material, radius_m, segments=64):
    """A flat disc mesh for the lake (an engine cylinder squashed flat glared white: its
    normals don't survive a 1:6600 scale)."""
    import struct
    folder = os.path.join(rb.PROJECT, "Generated", "endless")
    os.makedirs(folder, exist_ok=True)
    r = radius_m * 100.0
    verts = [(0.0, 0.0, 0.0)] + [(r * math.cos(2 * math.pi * k / segments), r * math.sin(2 * math.pi * k / segments), 0.0)
                                 for k in range(segments)]
    # front faces up: clockwise seen from above with y down the screen (riverlands_prep's ribbon)
    tris = [(0, 1 + k, 1 + (k + 1) % segments) for k in range(segments)]
    vf, tf = os.path.join(folder, "lake_verts.f32"), os.path.join(folder, "lake_tris.i32")
    with open(vf, "wb") as f:
        f.write(b"".join(struct.pack("<3f", *v) for v in verts))
    with open(tf, "wb") as f:
        f.write(b"".join(struct.pack("<3i", *t) for t in tris))
    mesh = unreal.WorldTools.mesh_from_buffers(vf, tf, f"{ASSETS}/SM_Lake", material, 1000.0)
    eal.save_loaded_asset(mesh)
    return mesh


def lake_kit(water):
    """The autumn lake (EndlessLandmarks._lake): water over the hollow the pad digs, a jetty of
    planks on posts from the near shore (towards the road, +X)."""
    cube = rb.load(CUBE)
    out = [piece(water_disc(water, LAKE_R + 14.0), (0, 0, LAKE_LEVEL), 0, 1.0, None, False, anchor=False)]
    planks, beams = rb.load(PLANKS), rb.load(BEAMS)
    shore = LAKE_R - 2.0
    deck = LAKE_LEVEL + 0.55
    for k in range(9):
        x = shore - k * 2.0
        out.append(piece(cube, (x, 0, deck - 0.12), 0, (2.0, 2.2, 0.12), [planks] if planks else None))
        if k % 2 == 0:
            for y in (-0.9, 0.9):
                out.append(piece(cube, (x, y, deck - 3.2), 0, (0.22, 0.22, 3.1), [beams] if beams else None))
    return kit(out)


def summit_kit():
    """A cairn of four stacked boulders on the shoulder at a col's summit, a guidepost beside it."""
    out, z = [], 0.0
    for k, h in enumerate((1.0, 0.8, 0.6, 0.45)):
        mesh = rb.load(ROCKS[k % len(ROCKS)])
        if not mesh:
            continue
        s = h / size_of(mesh)[2]
        out.append(piece(mesh, (0.0, 0.0, z - 0.15), k * 77.0, s, ground=True))
        z += h * 0.75
    post = rb.load(GUIDEPOST)
    if post:
        out.append(piece(post, (1.6, 1.2, -0.1), 90.0, ground=True))
    return kit(out)


def landmarks():
    out = {}
    water = rb.water_material(f"{MATS}/M_Water")
    for name, make in (("castle", castle_kit), ("gate", gate_kit), ("fort", fort_kit),
                       ("lake", lambda: lake_kit(water)), ("summit", summit_kit)):
        k = make()
        if k:
            out[name] = k
    counts = [f"{n} {len(k.get_editor_property('pieces'))}" for n, k in out.items()]
    log("landmarks: " + ", ".join(counts))
    return out


def aim_sun():
    # Godot: Basis.from_euler(pitch, yaw) * FORWARD, the way the light shines (y up)
    p, y = math.radians(SUN_PITCH), math.radians(SUN_YAW)
    d = (-math.cos(p) * math.sin(y), math.sin(p), -math.cos(p) * math.cos(y))
    rot = unreal.MathLibrary.make_rot_from_x(unreal.Vector(d[0], d[2], d[1]))
    for a in actors.get_all_level_actors():
        if isinstance(a, unreal.DirectionalLight):
            a.set_actor_rotation(rot, False)
            # AEndlessWorld turns and tints it by biome while riding
            a.light_component.set_mobility(unreal.ComponentMobility.MOVABLE)
            log(f"sun at pitch {rot.pitch:.0f}, yaw {rot.yaw:.0f}")
        elif isinstance(a, unreal.SkyLight):
            c = a.light_component
            c.set_mobility(unreal.ComponentMobility.MOVABLE)
            rb.set_props(c, {"real_time_capture": True})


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
    global SANDSTONE_MAT
    SANDSTONE_MAT = sandstone_material(f"{MATS}/M_Sandstone")
    world.set_editor_property("kinds", kinds())
    world.set_editor_property("landmarks", landmarks())
    rb.levels.save_current_level()
    eal.save_directory(ASSETS, only_if_is_dirty=True, recursive=True)
    log("saved")


if __name__ == "__main__":
    rb.run(main, "endless")
