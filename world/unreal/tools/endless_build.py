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
    world.set_editor_property("kinds", kinds())
    rb.levels.save_current_level()
    eal.save_directory(ASSETS, only_if_is_dirty=True, recursive=True)
    log("saved")


if __name__ == "__main__":
    rb.run(main, "endless")
