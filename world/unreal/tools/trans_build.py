"""Builds the Unreal Transylvania level from tools/trans_prep.py's output: the Godot world's
dusk ride to the vampire's castle, made real. Run headless:

    UnrealEditor SporterlayWorld.uproject -ExecutePythonScript="tools/trans_build.py" \
        -RenderOffscreen -unattended -nosplash

(TRANS_DIR picks another prep output; tools/trans_build.sh runs prep and this.) What it makes,
in /Game/Transylvania/Transylvania:

- night: the moon as the directional light behind the castle as seen from the climb, an
  afterglow below the horizon off to the side lighting only the sky, stars and the moon's disc
  on an additive sky dome, a fixed dark exposure;
- mist: the height fog's second layer lies in the hollows below the mist line, a thin
  volumetric haze everywhere (the torches get halos);
- the 1 m core landscape and the far Carpathians with Riverlands' Megascans ground and grass
  (riverlands_build), the road ribbon and the RideRoute;
- the castle (stone, roof, lit windows that flicker), torches, braziers, wall brackets and
  wayside crosses, all as exported from Godot, and flames on every one;
- AFireField: a pool of flickering point lights on the fires nearest the camera;
- the forest: spruce, late-autumn beech (PVE models with rust leaves), bare dead and twisted
  trees (the leaves hidden), mossy boulders; black pools in the deepest hollows;
- ABatSwarm: bats circling the great tower and the keep, and low over the road all round.
"""

import json
import math
import os
import sys

import unreal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import riverlands_build as rb   # noqa: E402  (shared: materials, landscapes, road, grass)

PROJECT = rb.PROJECT
DATA = os.environ.get("TRANS_DIR", os.path.join(PROJECT, "Generated", "transylvania-7"))
rb.DATA = DATA
rb.MAP = "/Game/Transylvania/Transylvania"
rb.ASSETS = "/Game/Transylvania"
rb.MATS = rb.ASSETS + "/Materials"
ASSETS, MATS = rb.ASSETS, rb.MATS
node, wire, scalar, load, fresh, log = rb.node, rb.wire, rb.scalar, rb.load, rb.fresh, rb.log
mel, eal, actors = rb.mel, rb.eal, rb.actors
MP = unreal.MaterialProperty

# --- light and air ------------------------------------------------------------
MOON_LUX = 0.6
MOON_COLOUR = (0.58, 0.66, 0.92)
AFTERGLOW_LUX = 0.35              # a sun just under the horizon: lights the sky, not the ground
AFTERGLOW_COLOUR = (1.0, 0.45, 0.3)
AFTERGLOW_PITCH = 4.0             # degrees under the horizon
EXPOSURE_EV100 = -2.5             # fixed: the night stays dark, torches stand out
BLOOM = 0.5
SATURATION = 0.85
HAZE = {"fog_density": 0.006, "fog_height_falloff": 0.2, "start_distance": 0.0, "fog_max_opacity": 1.0}
HAZE_COLOUR = (0.045, 0.05, 0.09)
MIST = {"fog_density": 0.22, "fog_height_falloff": 0.45, "fog_height_offset": 0.0}   # below the mist line
VOLUMETRIC = {"volumetric_fog_scattering_distribution": 0.3, "volumetric_fog_extinction_scale": 0.8,
              "volumetric_fog_distance": 14000.0, "volumetric_fog_start_distance": 0.0}
VOLUMETRIC_ALBEDO = (0.28, 0.3, 0.42)   # brighter glowed pink in the sky light
SKY_DOME_CM = 2.0e6               # star dome radius (20 km, past the far land)
STAR_DENSITY = 900.0              # noise frequency on the unit sphere: more, smaller stars
MOON_DISC_DEG = 3.0
SKY_LIGHT = 7.0                    # x the captured sky: Godot's blue ambient (0.16, 0.18, 0.32 at 0.45)
STAR_GLOW = 3.0
STAR_CELLS = 300.0   # stars: cells per unit of direction; one in STAR_SHARE holds a star
STAR_SHARE = 0.004

# --- the forest -------------------------------------------------------------------
TREES = "/Game/Riverlands/Trees"   # PVE models made by riverlands_trees.py
# species in trees.csv: (models, height in m of a tree with CSV scale 1, leaves: None = as
# modelled, "autumn" / "autumn_dark" = rust, "bare" = hidden)
TREE_SPECIES = {
    "spruce": (["Spruce_A", "Spruce_B", "Pine_A", "Pine_B"], 19.0, None),
    "beech": (["Broadleaf_A", "Broadleaf_B", "Birch_A"], 15.0, "autumn"),
    "beech_dark": (["Broadleaf_C", "Birch_B"], 15.0, "autumn_dark"),
    "dead": (["Broadleaf_C", "Birch_B", "Broadleaf_A"], 12.0, "bare"),
    "twisted": (["Twisted_A", "Broadleaf_B"], 10.0, "bare"),
}
AUTUMN = {"autumn": (0.80, 0.36, 0.12), "autumn_dark": (0.48, 0.22, 0.09)}
FOLIAGE_SLOT = 1   # PVE deciduous models: 0 bark, 1 leaves, 2 bark
M3D = "/Game/Fab/Megascans/3D"
ROCKS = [rb.ms3d("Mossy_Forest_Boulder_wgsqdh2"), rb.ms3d("Nordic_Forest_Cluster_Medium_xisgcic"),
         rb.ms3d("Granite_Boulder_rjxuY"), rb.ms3d("Icelandic_Boulder_sjfrI"),
         rb.ms3d("Japanese_Mossy_Boulder_ve1hda1"), rb.ms3d("Nordic_Boulder_vi2gecbmw")]

# --- fire -------------------------------------------------------------------------
FIRE_POOL = 24
FIRE_SHADOWED = 4
FIRE_INTENSITY = (45.0, 90.0, 10.0)   # candela: torch, brazier, candle
FIRE_RADIUS = (1700.0, 2400.0, 800.0)
WINDOW_GLOW = 9.0
FLAME_GLOW = 1.6        # at the fixed night exposure, 40 burnt every flame white
# the storm
STORM_GAP_S = (15.0, 45.0)
FLASH_LUX = 2.2
BOLT_GLOW = 30.0


def clear_ours():
    gone = [a for a in actors.get_all_level_actors()
            if isinstance(a, (unreal.FireField, unreal.BatSwarm, unreal.LightningStorm))
            or (isinstance(a, unreal.DirectionalLight) and a.get_actor_label() == "Afterglow")]
    for a in gone:
        actors.destroy_actor(a)


def rot_towards(d):
    """A rotation whose X axis points along d."""
    return unreal.MathLibrary.make_rot_from_x(unreal.Vector(*d))


def night(info):
    md = info["moon_dir_unreal"]
    yaw = math.degrees(math.atan2(md[1], md[0]))
    for a in actors.get_all_level_actors():
        if isinstance(a, unreal.DirectionalLight):
            a.set_actor_rotation(rot_towards((-md[0], -md[1], -md[2])), False)
            c = a.light_component
            rb.set_props(c, {"intensity": MOON_LUX, "light_color": unreal.Color(*[int(v * 255) for v in MOON_COLOUR], 255),
                             "atmosphere_sun_light": True, "atmosphere_sun_light_index": 0, "cast_shadows": True,
                             # the atmosphere's own disc bloomed into a huge halo: the sky dome draws the moon
                             "atmosphere_sun_disk_color_scale": unreal.LinearColor(0, 0, 0, 1)})
            log(f"moon: yaw {yaw:.0f}, {MOON_LUX} lux")
        elif isinstance(a, unreal.SkyLight):
            # it captures the sky dome (an "is sky" material) as it renders: the ambient is its blue
            rb.set_props(a.light_component, {"intensity": SKY_LIGHT, "real_time_capture": True,
                                             "mobility": unreal.ComponentMobility.MOVABLE})
        elif isinstance(a, unreal.SkyAtmosphere):
            # the physical atmosphere lit by a low moon came out a dusky purple-brown: the dome
            # draws Godot's navy night sky instead
            actors.destroy_actor(a)
    return   # (the afterglow is painted on the sky dome now; there's no atmosphere for a light to colour)
    gy = math.radians(yaw + 115.0)
    p = math.radians(AFTERGLOW_PITCH)
    glow = actors.spawn_actor_from_class(unreal.DirectionalLight, unreal.Vector(0, 0, 50000))
    glow.set_actor_label("Afterglow")
    glow.set_actor_rotation(rot_towards((-math.cos(gy) * math.cos(p), -math.sin(gy) * math.cos(p), math.sin(p))), False)
    rb.set_props(glow.light_component, {"intensity": AFTERGLOW_LUX,
                                        "light_color": unreal.Color(*[int(v * 255) for v in AFTERGLOW_COLOUR], 255),
                                        "atmosphere_sun_light": True, "atmosphere_sun_light_index": 1,
                                        "cast_shadows": False, "mobility": unreal.ComponentMobility.MOVABLE})


def post():
    v = actors.spawn_actor_from_class(unreal.PostProcessVolume, unreal.Vector(0, 0, 0))
    v.set_actor_label("PostProcess")
    v.set_editor_property("unbound", True)
    s = v.get_editor_property("settings")
    for k, val in {"auto_exposure_min_brightness": EXPOSURE_EV100, "auto_exposure_max_brightness": EXPOSURE_EV100,
                   "auto_exposure_bias": 0.0, "bloom_intensity": BLOOM, "vignette_intensity": 0.55,
                   "color_saturation": unreal.Vector4(SATURATION, SATURATION, SATURATION, 1.0)}.items():
        try:
            s.set_editor_property("override_" + k, True)
            s.set_editor_property(k, val)
        except Exception as e:
            log(f"  post process: no {k} ({e})")
    v.set_editor_property("settings", s)
    log(f"post process: exposure fixed at EV100 {EXPOSURE_EV100}, bloom {BLOOM}")


def fog(info):
    for a in actors.get_all_level_actors():
        if isinstance(a, unreal.ExponentialHeightFog):
            a.set_actor_location(unreal.Vector(0, 0, info["mist_z_cm"]), False, False)
            c = a.get_component_by_class(unreal.ExponentialHeightFogComponent)
            rb.set_props(c, HAZE)
            rb.set_props(c, {"fog_inscattering_luminance": unreal.LinearColor(*HAZE_COLOUR, 1.0)})
            second = c.get_editor_property("second_fog_data")
            for k, v in MIST.items():
                second.set_editor_property(k, v)
            c.set_editor_property("second_fog_data", second)
            rb.set_props(c, {"enable_volumetric_fog": True, "volumetric_fog_albedo": unreal.Color(
                *[int(v * 255) for v in VOLUMETRIC_ALBEDO], 255)})
            rb.set_props(c, VOLUMETRIC)
        elif isinstance(a, unreal.VolumetricCloud):
            actors.destroy_actor(a)   # moonlit clouds came out as grey day cloud: the sky stays clear
    log("fog: haze, mist below the mist line, volumetric")


SKY_MPC = None


def sky_parameters():
    """The storm's link to the sky material: Flash (0..1) and FlashDir (towards the strike)."""
    global SKY_MPC
    path = f"{MATS}/MPC_Sky"
    mpc = fresh(path, unreal.MaterialParameterCollection, unreal.MaterialParameterCollectionFactoryNew())
    sp = unreal.CollectionScalarParameter()
    sp.set_editor_property("parameter_name", "Flash")
    sp.set_editor_property("default_value", 0.0)
    vp = unreal.CollectionVectorParameter()
    vp.set_editor_property("parameter_name", "FlashDir")
    vp.set_editor_property("default_value", unreal.LinearColor(1, 0, 0, 0))
    mpc.set_editor_property("scalar_parameters", [sp])
    mpc.set_editor_property("vector_parameters", [vp])
    eal.save_loaded_asset(mpc)
    SKY_MPC = mpc
    return mpc


# Godot's night sky colours (TransWorld), times SKY_EXPOSED: the fixed night exposure multiplies
# emissive ~4.7x, and Godot's dark navy came out bright violet
SKY_EXPOSED = 0.22
SKY_TOP = tuple(c * SKY_EXPOSED for c in (0.012, 0.016, 0.045))
SKY_HORIZON = tuple(c * SKY_EXPOSED for c in (0.07, 0.07, 0.13))
SKY_GROUND = tuple(c * SKY_EXPOSED for c in (0.03, 0.03, 0.05))
AFTERGLOW_SKY = tuple(c * SKY_EXPOSED * 0.5 for c in (0.22, 0.06, 0.07))   # the last red off to one side, low down


def vec3(m, c, x, y):
    return node(m, unreal.MaterialExpressionConstant3Vector, x, y, constant=unreal.LinearColor(c[0], c[1], c[2], 1))


def mul(m, a, b, x, y, a_out="", b_out=""):
    n = node(m, unreal.MaterialExpressionMultiply, x, y)
    wire(m, a, n, "A", a_out)
    wire(m, b, n, "B", b_out)
    return n


def add(m, a, b, x, y):
    n = node(m, unreal.MaterialExpressionAdd, x, y)
    wire(m, a, n, "A")
    wire(m, b, n, "B")
    return n


def sky_material(info):
    """Godot's night sky on an opaque sky dome (the sky light captures it, so the ambient is
    its blue): a navy gradient, the afterglow, stars, the moon with darker seas and a halo,
    and the storm's flash. Directions come from the camera vector (a float: world positions
    20 km out are large-world values, and the stars aliased into a sparkling streak)."""
    m = fresh(f"{MATS}/M_NightSky", unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property("two_sided", True)
    rb.set_props(m, {"is_sky": True})
    cv = node(m, unreal.MaterialExpressionCameraVectorWS, -1800, 0)
    dirn = node(m, unreal.MaterialExpressionMultiply, -1650, 0, const_b=-1.0)   # camera -> pixel
    wire(m, cv, dirn, "A")
    up = node(m, unreal.MaterialExpressionComponentMask, -1500, -300, b=True)
    wire(m, dirn, up)
    # gradient: ground below the horizon, horizon colour to the top colour going up
    t_up = node(m, unreal.MaterialExpressionSmoothStep, -1350, -300)
    wire(m, up, t_up, "Value")
    wire(m, scalar(m, 0.0, -1500, -200), t_up, "Min")
    wire(m, scalar(m, 0.45, -1500, -150), t_up, "Max")
    above = node(m, unreal.MaterialExpressionLinearInterpolate, -1150, -350)
    wire(m, vec3(m, SKY_HORIZON, -1350, -450), above, "A")
    wire(m, vec3(m, SKY_TOP, -1350, -400), above, "B")
    wire(m, t_up, above, "Alpha")
    t_dn = node(m, unreal.MaterialExpressionSmoothStep, -1350, -100)
    wire(m, up, t_dn, "Value")
    wire(m, scalar(m, -0.12, -1500, -50), t_dn, "Min")
    wire(m, scalar(m, 0.0, -1500, 0), t_dn, "Max")
    sky = node(m, unreal.MaterialExpressionLinearInterpolate, -950, -250)
    wire(m, vec3(m, SKY_GROUND, -1150, -200), sky, "A")
    wire(m, above, sky, "B")
    wire(m, t_dn, sky, "Alpha")
    # afterglow: towards glow_dir (115 degrees round from the moon), low on the horizon
    md = info["moon_dir_unreal"]
    gy = math.atan2(md[1], md[0]) + math.radians(115.0)
    gdot = node(m, unreal.MaterialExpressionDotProduct, -1350, 150)
    wire(m, dirn, gdot, "A")
    wire(m, vec3(m, (math.cos(gy), math.sin(gy), 0.0), -1500, 150), gdot, "B")
    gs = node(m, unreal.MaterialExpressionSaturate, -1200, 150)
    wire(m, gdot, gs)
    gp = node(m, unreal.MaterialExpressionPower, -1050, 150, const_exponent=3.0)
    wire(m, gs, gp, "Base")
    low = node(m, unreal.MaterialExpressionOneMinus, -1050, 250)
    wire(m, t_up, low)
    glow = mul(m, mul(m, gp, low, -900, 200), vec3(m, AFTERGLOW_SKY, -900, 300), -750, 200)
    sky = add(m, sky, glow, -600, -100)
    # stars: the direction cut into cells, a hash per cell, a dot in the middle of the few that
    # hold one, gone towards the horizon (the engine's noise drew a sparkling streak along one line)
    p = node(m, unreal.MaterialExpressionMultiply, -1500, 450, const_b=STAR_CELLS)
    wire(m, dirn, p, "A")
    cell = node(m, unreal.MaterialExpressionFloor, -1350, 450)
    wire(m, p, cell)
    h1 = node(m, unreal.MaterialExpressionDotProduct, -1200, 450)
    wire(m, cell, h1, "A")
    wire(m, vec3(m, (12.9898, 78.233, 45.164), -1350, 520), h1, "B")
    h2 = node(m, unreal.MaterialExpressionSine, -1050, 450, period=6.283)
    wire(m, h1, h2)
    h3 = node(m, unreal.MaterialExpressionMultiply, -900, 450, const_b=43758.5453)
    wire(m, h2, h3, "A")
    rnd = node(m, unreal.MaterialExpressionFrac, -750, 450)
    wire(m, h3, rnd)
    has = node(m, unreal.MaterialExpressionSubtract, -600, 450, const_b=1.0 - STAR_SHARE)
    wire(m, rnd, has, "A")
    has2 = node(m, unreal.MaterialExpressionMultiply, -450, 450, const_b=1.0 / STAR_SHARE)
    wire(m, has, has2, "A")
    has3 = node(m, unreal.MaterialExpressionSaturate, -300, 450)
    wire(m, has2, has3)   # 0..1: brighter the rarer
    fr = node(m, unreal.MaterialExpressionFrac, -1350, 600)
    wire(m, p, fr)
    off = node(m, unreal.MaterialExpressionSubtract, -1200, 600, const_b=0.5)
    wire(m, fr, off, "A")
    dist = node(m, unreal.MaterialExpressionLength, -1050, 600)
    wire(m, off, dist)
    dot_ = node(m, unreal.MaterialExpressionSmoothStep, -900, 600)
    wire(m, dist, dot_, "Value")
    wire(m, scalar(m, 0.3, -1050, 680), dot_, "Min")
    wire(m, scalar(m, 0.05, -1050, 720), dot_, "Max")
    star = mul(m, has3, dot_, -150, 500)
    stars = mul(m, mul(m, star, t_up, -50, 450), scalar(m, STAR_GLOW, -200, 600), 50, 450)
    sky = add(m, sky, stars, -450, 0)
    # the moon: a disc with seas and a soft halo
    mdot = node(m, unreal.MaterialExpressionDotProduct, -1350, 700)
    wire(m, dirn, mdot, "A")
    wire(m, vec3(m, md, -1500, 700), mdot, "B")
    disc = node(m, unreal.MaterialExpressionSmoothStep, -1200, 700)
    wire(m, mdot, disc, "Value")
    wire(m, scalar(m, math.cos(math.radians(MOON_DISC_DEG * 0.5)), -1350, 800), disc, "Min")
    wire(m, scalar(m, math.cos(math.radians(MOON_DISC_DEG * 0.45)), -1350, 850), disc, "Max")
    seas = node(m, unreal.MaterialExpressionNoise, -1350, 950, scale=70.0, levels=3, output_min=0.5, output_max=1.0)
    wire(m, dirn, seas, "Position")
    moon = mul(m, mul(m, disc, seas, -1050, 750), scalar(m, 0.8, -1200, 1000), -900, 750)   # brighter blooms the seas away
    ms = node(m, unreal.MaterialExpressionSaturate, -1200, 1100)
    wire(m, mdot, ms)
    halo = node(m, unreal.MaterialExpressionPower, -1050, 1100, const_exponent=1500.0)
    wire(m, ms, halo, "Base")
    moon = add(m, moon, mul(m, halo, scalar(m, 0.12, -1050, 1200), -900, 1100), -750, 900)
    sky = add(m, sky, mul(m, moon, vec3(m, (0.85, 0.9, 1.0), -750, 1000), -600, 900), -300, 300)
    # lightning: the sky lights up a little, much more towards the strike
    mpc = sky_parameters()
    fl = node(m, unreal.MaterialExpressionCollectionParameter, -1350, 1350, collection=mpc, parameter_name="Flash")
    fd = node(m, unreal.MaterialExpressionCollectionParameter, -1500, 1450, collection=mpc, parameter_name="FlashDir")
    fdot = node(m, unreal.MaterialExpressionDotProduct, -1350, 1450)
    wire(m, dirn, fdot, "A")
    wire(m, fd, fdot, "B")
    fs = node(m, unreal.MaterialExpressionSaturate, -1200, 1450)
    wire(m, fdot, fs)
    fp = node(m, unreal.MaterialExpressionPower, -1050, 1450, const_exponent=6.0)
    wire(m, fs, fp, "Base")
    fa = node(m, unreal.MaterialExpressionAdd, -900, 1450, const_b=0.08)
    wire(m, mul(m, fp, scalar(m, 1.2, -1050, 1550), -950, 1500), fa, "A")
    flash = mul(m, mul(m, fa, fl, -750, 1400), vec3(m, (0.35, 0.38, 0.5), -750, 1500), -600, 1400)
    sky = add(m, sky, flash, -150, 600)
    mel.connect_material_property(sky, "", MP.MP_EMISSIVE_COLOR)
    mel.recompile_material(m)
    return m


def sky_dome(info):
    sphere = load("/Engine/BasicShapes/Sphere")
    a = actors.spawn_actor_from_object(sphere, unreal.Vector(0, 0, 0))
    a.set_actor_label("NightSky")
    k = SKY_DOME_CM / 50.0
    a.set_actor_scale3d(unreal.Vector(k, k, k))
    c = a.static_mesh_component
    c.set_material(0, sky_material(info))
    c.set_editor_property("cast_shadow", False)
    rb.set_props(c, {"bounds_scale": 1.0, "affect_distance_field_lighting": False, "visible_in_ray_tracing": False})
    log("night sky: stars and moon")


# --- meshes from Godot ------------------------------------------------------------

WORLD_ALIGNED = "/Engine/Functions/Engine_MaterialFunctions01/Texturing/WorldAlignedTexture"
WORLD_ALIGNED_NORMAL = "/Engine/Functions/Engine_MaterialFunctions01/Texturing/WorldAlignedNormal"
STONE_TILE_CM = 300.0


def world_aligned(m, func, tex, x, y, out):
    """A texture projected from the three world axes and blended (no UVs, no stretching on
    walls, which the castle's projected UVs smeared into streaks)."""
    to = node(m, unreal.MaterialExpressionTextureObject, x - 300, y, texture=tex)
    if func == WORLD_ALIGNED_NORMAL:
        to.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    size = node(m, unreal.MaterialExpressionConstant3Vector, x - 300, y + 120,
                constant=unreal.LinearColor(STONE_TILE_CM, STONE_TILE_CM, STONE_TILE_CM, 1))
    f = node(m, unreal.MaterialExpressionMaterialFunctionCall, x, y)
    f.set_material_function(load(func))
    wire(m, to, f, "TextureObject")
    wire(m, size, f, "TextureSize")
    return f, out


def vcol_material(path, roughness, texture=None, specular=0.3):
    """Vertex colour (the Godot palette), optionally times a Megascans albedo projected from
    the world axes, with its normal map."""
    m = fresh(path, unreal.Material, unreal.MaterialFactoryNew())
    vc = node(m, unreal.MaterialExpressionVertexColor, -900, 0)
    colour = vc
    out = "RGB"
    if texture:
        b, n = load(f"{rb.MS}/{texture}_B"), load(f"{rb.MS}/{texture}_N")
        if b and n:
            tb, tb_out = world_aligned(m, WORLD_ALIGNED, b, -1100, 200, "XYZ Texture")
            tn, tn_out = world_aligned(m, WORLD_ALIGNED_NORMAL, n, -1100, 500, "XYZ Texture")
            # the scan's own brightness around the vertex colour: x2.2 keeps the palette's level
            mul = node(m, unreal.MaterialExpressionMultiply, -700, 100)
            wire(m, vc, mul, "A", "RGB")
            wire(m, tb, mul, "B", tb_out)
            k = node(m, unreal.MaterialExpressionMultiply, -550, 100, const_b=3.0)
            wire(m, mul, k, "A")
            colour, out = k, ""
            mel.connect_material_property(tn, tn_out, MP.MP_NORMAL)
            m.set_editor_property("tangent_space_normal", False)   # WorldAlignedNormal gives world-space normals
    mel.connect_material_property(colour, out, MP.MP_BASE_COLOR)
    mel.connect_material_property(scalar(m, roughness, -400, 300), "", MP.MP_ROUGHNESS)
    mel.connect_material_property(scalar(m, specular, -400, 400), "", MP.MP_SPECULAR)
    mel.recompile_material(m)
    return m


def local_position(m, x, y):
    """The pixel's position relative to the object (a float vector): WorldPosition alone is
    large-world (double) and a dot product with it fails to compile, PreSkinnedPosition only
    exists in the vertex shader."""
    wp = node(m, unreal.MaterialExpressionWorldPosition, x, y)
    op = node(m, unreal.MaterialExpressionObjectPositionWS, x, y + 100)
    d = node(m, unreal.MaterialExpressionSubtract, x + 150, y + 50)
    wire(m, wp, d, "A")
    wire(m, op, d, "B")
    return d


def flicker(m, x, y, speed=9.0, depth=0.18):
    """A slow, uneven flicker per place: 1 - depth .. 1, phase from the world position."""
    t = node(m, unreal.MaterialExpressionTime, x - 450, y)
    wp = local_position(m, x - 600, y + 100)
    ph = node(m, unreal.MaterialExpressionDotProduct, x - 300, y + 100)
    wire(m, wp, ph, "A")
    wire(m, node(m, unreal.MaterialExpressionConstant3Vector, x - 450, y + 200, constant=unreal.LinearColor(0.013, 0.017, 0.011, 1)), ph, "B")
    a = node(m, unreal.MaterialExpressionMultiply, x - 300, y, const_b=speed)
    wire(m, t, a, "A")
    s1 = node(m, unreal.MaterialExpressionAdd, x - 150, y)
    wire(m, a, s1, "A")
    wire(m, ph, s1, "B")
    sin1 = node(m, unreal.MaterialExpressionSine, x, y, period=6.283)
    wire(m, s1, sin1)
    a2 = node(m, unreal.MaterialExpressionMultiply, x - 300, y + 300, const_b=speed * 0.47)
    wire(m, t, a2, "A")
    s2 = node(m, unreal.MaterialExpressionAdd, x - 150, y + 300)
    wire(m, a2, s2, "A")
    wire(m, ph, s2, "B")
    sin2 = node(m, unreal.MaterialExpressionSine, x, y + 300, period=6.283)
    wire(m, s2, sin2)
    prod = node(m, unreal.MaterialExpressionMultiply, x + 150, y + 100)
    wire(m, sin1, prod, "A")
    wire(m, sin2, prod, "B")
    # prod in -1..1 -> 1 - depth .. 1
    k = node(m, unreal.MaterialExpressionMultiply, x + 300, y + 100, const_b=depth * 0.5)
    wire(m, prod, k, "A")
    out = node(m, unreal.MaterialExpressionAdd, x + 450, y + 100, const_b=1.0 - depth * 0.5)
    wire(m, k, out, "A")
    return out


WINDOW_COLOURS = {"warm": (1.0, 0.45, 0.12), "blood": (0.9, 0.03, 0.02), "dark": (0.0, 0.0, 0.0)}


def window_material(path, colour):
    """Lit windows of one colour (warm, blood red, or dark: plain black) glowing, flickering."""
    m = fresh(path, unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property("two_sided", True)
    vc = node(m, unreal.MaterialExpressionConstant3Vector, -600, 0, constant=unreal.LinearColor(*colour, 1))
    f = flicker(m, -900, 300, 6.0, 0.35)
    a = node(m, unreal.MaterialExpressionMultiply, -300, 0)
    wire(m, vc, a, "A")
    wire(m, f, a, "B")
    k = node(m, unreal.MaterialExpressionMultiply, -150, 0, const_b=WINDOW_GLOW)
    wire(m, a, k, "A")
    mel.connect_material_property(k, "", MP.MP_EMISSIVE_COLOR)
    mel.recompile_material(m)
    return m


def import_texture(rel, dest, name):
    t = unreal.AssetImportTask()
    t.set_editor_property("filename", os.path.join(DATA, rel))
    t.set_editor_property("destination_path", dest)
    t.set_editor_property("destination_name", name)
    t.set_editor_property("automated", True)
    t.set_editor_property("replace_existing", True)
    t.set_editor_property("save", True)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([t])
    tex = load(f"{dest}/{name}")
    if tex:
        tex.set_editor_property("srgb", True)
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_EDITOR_ICON)
        tex.set_editor_property("address_x", unreal.TextureAddress.TA_CLAMP)
        tex.set_editor_property("address_y", unreal.TextureAddress.TA_CLAMP)
        eal.save_loaded_asset(tex)
    return tex


def flame_material(path, info):
    """Additive flames on the exported crossed quads (UV v = 0 at the base): trans_prep's
    teardrop texture, swaying more towards the tip, flickering. (Computing the shape in nodes
    came out as solid lit cards.)"""
    tex = import_texture(info["flame_texture"], f"{ASSETS}/Textures", "T_Flame")
    m = fresh(path, unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_ADDITIVE)
    m.set_editor_property("two_sided", True)
    uv = node(m, unreal.MaterialExpressionTextureCoordinate, -1400, 0)
    v = node(m, unreal.MaterialExpressionComponentMask, -1250, 150, g=True)
    wire(m, uv, v)
    t = node(m, unreal.MaterialExpressionTime, -1400, 300)
    tv = node(m, unreal.MaterialExpressionMultiply, -1250, 300, const_b=9.0)
    wire(m, t, tv, "A")
    wp = local_position(m, -1550, 450)
    ph0 = node(m, unreal.MaterialExpressionDotProduct, -1250, 450)
    wire(m, wp, ph0, "A")
    wire(m, node(m, unreal.MaterialExpressionConstant3Vector, -1400, 550, constant=unreal.LinearColor(0.021, 0.017, 0.0, 1)), ph0, "B")
    vv = node(m, unreal.MaterialExpressionMultiply, -1250, 380, const_b=6.0)
    wire(m, v, vv, "A")
    ph = node(m, unreal.MaterialExpressionAdd, -1100, 350)
    wire(m, tv, ph, "A")
    wire(m, vv, ph, "B")
    ph2 = node(m, unreal.MaterialExpressionAdd, -950, 400)
    wire(m, ph, ph2, "A")
    wire(m, ph0, ph2, "B")
    sw = node(m, unreal.MaterialExpressionSine, -800, 400, period=6.283)
    wire(m, ph2, sw)
    amp = node(m, unreal.MaterialExpressionMultiply, -650, 400)
    wire(m, sw, amp, "A")
    vk = node(m, unreal.MaterialExpressionMultiply, -800, 500, const_b=0.07)
    wire(m, v, vk, "A")
    wire(m, vk, amp, "B")
    shift = node(m, unreal.MaterialExpressionMultiply, -500, 400)   # (amp, 0): sideways only
    wire(m, amp, shift, "A")
    wire(m, node(m, unreal.MaterialExpressionConstant2Vector, -650, 550, r=1.0, g=0.0), shift, "B")
    uv2 = node(m, unreal.MaterialExpressionAdd, -350, 100)
    wire(m, uv, uv2, "A")
    wire(m, shift, uv2, "B")
    ts = node(m, unreal.MaterialExpressionTextureSample, -150, 0, texture=tex)
    wire(m, uv2, ts, "UVs")
    f = flicker(m, -500, 700, 13.0, 0.35)
    lit = node(m, unreal.MaterialExpressionMultiply, 100, 100)
    wire(m, ts, lit, "A", "RGB")
    wire(m, f, lit, "B")
    k = node(m, unreal.MaterialExpressionMultiply, 250, 100, const_b=FLAME_GLOW)
    wire(m, lit, k, "A")
    mel.connect_material_property(k, "", MP.MP_EMISSIVE_COLOR)
    mel.recompile_material(m)
    return m


def place_mesh(name, materials, label, nanite=True, uvs=False, shadows=True, colours=True):
    p = lambda s: os.path.join(DATA, f"{name}_{s}")
    mesh = unreal.WorldTools.mesh_from_parts(p("verts.f32"), p("tris.i32"), f"{ASSETS}/SM_{label}", materials,
                                             p("normals.f32"), p("colors.u8") if colours else "", "", 200.0, nanite,
                                             p("uvs.f32") if uvs else "")
    eal.save_loaded_asset(mesh)
    a = actors.spawn_actor_from_object(mesh, unreal.Vector(0, 0, 0))
    a.set_actor_label(label)
    a.static_mesh_component.set_editor_property("cast_shadow", shadows)
    return a


def castle_and_fire(info):
    stone = vcol_material(f"{MATS}/M_CastleStone", 0.85, rb.SURFACES["Rock"])
    roof = vcol_material(f"{MATS}/M_CastleRoof", 0.5, None, 0.5)
    place_mesh("castle_stone", [stone], "CastleStone")
    place_mesh("castle_roof", [roof], "CastleRoof")
    for k, col in WINDOW_COLOURS.items():
        if info.get("windows", {}).get(k):
            place_mesh(f"windows_{k}", [window_material(f"{MATS}/M_Windows_{k}", col)], f"Windows_{k}",
                       nanite=True, shadows=False, colours=False)
    place_mesh("fixtures", [vcol_material(f"{MATS}/M_Fixtures", 0.75)], "Fixtures")
    place_mesh("flames", [flame_material(f"{MATS}/M_Flame", info)], "Flames", nanite=False, uvs=True, shadows=False)
    f = actors.spawn_actor_from_class(unreal.FireField, unreal.Vector(0, 0, 0))
    f.set_actor_label("Fire")
    for k, v in {"csv_file": os.path.join(DATA, info["fires"]), "pool": FIRE_POOL, "shadowed": FIRE_SHADOWED,
                 "intensity": unreal.Vector(*FIRE_INTENSITY), "radius": unreal.Vector(*FIRE_RADIUS)}.items():
        f.set_editor_property(k, v)
    log("castle, fixtures, flames, fire lights")


# --- forest, rocks, water, bats ---------------------------------------------------

def leaf_material(kind):
    path = f"{MATS}/MI_Leaves_{kind}"
    if kind == "bare":
        m = fresh(f"{MATS}/M_Hidden", unreal.Material, unreal.MaterialFactoryNew())
        m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
        m.set_editor_property("used_with_instanced_static_meshes", True)
        m.set_editor_property("used_with_nanite", True)
        mel.connect_material_property(scalar(m, 0.0, -300, 0), "", MP.MP_OPACITY_MASK)
        mel.recompile_material(m)
        return m
    parent = load("/ProceduralVegetationEditor/SampleAssets/StarterContent/DeciduousTree_01/Materials/MI_LeafTree_01_Foliage")
    mi = fresh(path, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(mi, parent)
    c = AUTUMN[kind]
    mel.set_material_instance_vector_parameter_value(mi, "BaseColor Tint Leaves", unreal.LinearColor(*c, 1.0))
    mel.set_material_instance_vector_parameter_value(mi, "BaseColor Tint Leaf Backside", unreal.LinearColor(*c, 1.0))
    mel.set_material_instance_vector_parameter_value(mi, "Translucency Tint", unreal.LinearColor(c[0] * 0.8, c[1] * 0.6, c[2] * 0.4, 1.0))
    mel.update_material_instance(mi)
    eal.save_loaded_asset(mi)
    return mi


def forest(info):
    t = actors.spawn_actor_from_class(unreal.TreeField, unreal.Vector(0, 0, 0))
    t.set_actor_label("Trees")
    t.set_editor_property("csv_file", os.path.join(DATA, info["trees"]))
    species, found = {}, []
    leaves = {}
    for name, (models, height, leaf) in TREE_SPECIES.items():
        meshes = [m for m in (load(f"{TREES}/SM_{x}") for x in models) if m]
        if not meshes:
            continue
        sp = unreal.TreeSpecies()
        sp.set_editor_property("meshes", meshes)
        sp.set_editor_property("keep_proportions", True)
        sp.set_editor_property("size_m", unreal.Vector2D(height * 0.6, height))
        sp.set_editor_property("sink_m", 0.3)
        if leaf:
            if leaf not in leaves:
                leaves[leaf] = leaf_material(leaf)
            mats = [None] * (FOLIAGE_SLOT + 1)
            mats[FOLIAGE_SLOT] = leaves[leaf]
            sp.set_editor_property("materials", mats)
        species[name] = sp
        found.append(f"{name} {len(meshes)}")
    t.set_editor_property("species", species)
    t.rebuild()
    log(f"trees: {t.get_tree_count()} ({', '.join(found)})")

    r = actors.spawn_actor_from_class(unreal.TreeField, unreal.Vector(0, 0, 0))
    r.set_actor_label("Rocks")
    r.set_editor_property("csv_file", os.path.join(DATA, info["rocks"]))
    r.set_editor_property("cull_distance", 60000.0)
    rs = {}
    for v, path in enumerate(ROCKS):
        mesh = load(path)
        if not mesh:
            continue
        rb.allow_instancing(mesh)
        sp = unreal.TreeSpecies()
        sp.set_editor_property("meshes", [mesh])
        sp.set_editor_property("keep_proportions", True)
        sp.set_editor_property("size_m", unreal.Vector2D(1.0, 1.0))   # the CSV scale is the height in m
        sp.set_editor_property("sink_m", 0.2)
        sp.set_editor_property("center_on_bounds", True)
        rs[f"rock{v}"] = sp
    r.set_editor_property("species", rs)
    r.rebuild()
    log(f"rocks: {r.get_tree_count()}")


def pools(info):
    plane = load("/Engine/BasicShapes/Plane")
    a = actors.spawn_actor_from_object(plane, unreal.Vector(0, 0, info["water_z_cm"]))
    a.set_actor_label("Pools")
    a.set_actor_scale3d(unreal.Vector(4100.0, 4100.0, 1.0))   # 4.1 km: the core and a margin
    a.static_mesh_component.set_material(0, rb.plain_material(f"{MATS}/M_BlackWater", (0.004, 0.006, 0.01), 0.04, 1.0))
    a.static_mesh_component.set_editor_property("cast_shadow", False)


def bat_mesh():
    """A body and two scalloped wings along X (cm), like Godot's TransBats; the material beats
    the wings by distance from the body."""
    import struct
    v = [(0, 25, 0), (8, -20, 0), (-8, -20, 0)]
    t = [(0, 1, 2)]
    for s in (-1, 1):
        base = len(v)
        v += [(s * 7, 12, 0), (s * 7, -15, 0), (s * 75, 5, 5), (s * 42, -14, 0), (s * 66, -12, 2)]
        rf, rbk, tip, mid, out = range(base, base + 5)
        t += [(rf, tip, mid), (rf, mid, rbk), (mid, tip, out)]
    # both faces: a bat seen from below must not vanish
    t += [(a, c, b) for a, b, c in t]
    pv = os.path.join(DATA, "bat_verts.f32")
    pt = os.path.join(DATA, "bat_tris.i32")
    with open(pv, "wb") as f:
        f.write(struct.pack(f"<{len(v) * 3}f", *[c for p in v for c in p]))
    with open(pt, "wb") as f:
        f.write(struct.pack(f"<{len(t) * 3}i", *[c for p in t for c in p]))
    m = fresh(f"{MATS}/M_Bat", unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("used_with_instanced_static_meshes", True)
    m.set_editor_property("two_sided", True)
    mel.connect_material_property(node(m, unreal.MaterialExpressionConstant3Vector, -400, 0,
                                       constant=unreal.LinearColor(0.012, 0.01, 0.01, 1)), "", MP.MP_BASE_COLOR)
    mel.connect_material_property(scalar(m, 0.9, -400, 100), "", MP.MP_ROUGHNESS)
    # wingbeat: up and down by |local x|, ~7 beats a second, each bat its own phase
    lp = node(m, unreal.MaterialExpressionPreSkinnedPosition, -1200, 300)
    lx = node(m, unreal.MaterialExpressionComponentMask, -1050, 300, r=True)
    wire(m, lp, lx)
    ax = node(m, unreal.MaterialExpressionAbs, -900, 300)
    wire(m, lx, ax)
    tm = node(m, unreal.MaterialExpressionTime, -1200, 450)
    tk = node(m, unreal.MaterialExpressionMultiply, -1050, 450, const_b=44.0)
    wire(m, tm, tk, "A")
    rnd = node(m, unreal.MaterialExpressionPerInstanceRandom, -1200, 550)
    rk = node(m, unreal.MaterialExpressionMultiply, -1050, 550, const_b=6.283)
    wire(m, rnd, rk, "A")
    ph = node(m, unreal.MaterialExpressionAdd, -900, 500)
    wire(m, tk, ph, "A")
    wire(m, rk, ph, "B")
    sn = node(m, unreal.MaterialExpressionSine, -750, 500, period=6.283)
    wire(m, ph, sn)
    amt = node(m, unreal.MaterialExpressionMultiply, -600, 400)
    wire(m, ax, amt, "A")
    wire(m, sn, amt, "B")
    k = node(m, unreal.MaterialExpressionMultiply, -450, 400, const_b=0.7)
    wire(m, amt, k, "A")
    up = node(m, unreal.MaterialExpressionAppendVector, -300, 400)
    wire(m, node(m, unreal.MaterialExpressionConstant2Vector, -450, 500), up, "A")
    wire(m, k, up, "B")
    mel.connect_material_property(up, "", MP.MP_WORLD_POSITION_OFFSET)
    mel.recompile_material(m)
    mesh = unreal.WorldTools.mesh_from_parts(pv, pt, f"{ASSETS}/SM_Bat", [m], "", "", "", 200.0, False, "")
    eal.save_loaded_asset(mesh)
    return mesh


def bats(info):
    b = actors.spawn_actor_from_class(unreal.BatSwarm, unreal.Vector(0, 0, 0))
    b.set_actor_label("Bats")
    b.set_editor_property("csv_file", os.path.join(DATA, info["bats"]))
    b.set_editor_property("bat_mesh", bat_mesh())
    log("bats")


def import_sounds(info):
    tasks = []
    for rel in info.get("thunder", []):
        t = unreal.AssetImportTask()
        t.set_editor_property("filename", os.path.join(DATA, rel))
        t.set_editor_property("destination_path", f"{ASSETS}/Sounds")
        t.set_editor_property("automated", True)
        t.set_editor_property("replace_existing", True)
        t.set_editor_property("save", True)
        tasks.append(t)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks(tasks)
    return [s for s in (load(f"{ASSETS}/Sounds/{os.path.splitext(os.path.basename(r))[0]}") for r in info.get("thunder", [])) if s]


def bolt_material():
    m = fresh(f"{MATS}/M_Bolt", unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property("used_with_instanced_static_meshes", True)
    k = node(m, unreal.MaterialExpressionConstant3Vector, -400, 0, constant=unreal.LinearColor(0.8, 0.85, 1.0, 1))
    g = node(m, unreal.MaterialExpressionMultiply, -200, 0, const_b=BOLT_GLOW)
    wire(m, k, g, "A")
    mel.connect_material_property(g, "", MP.MP_EMISSIVE_COLOR)
    mel.recompile_material(m)
    return m


def storm(info):
    s = actors.spawn_actor_from_class(unreal.LightningStorm, unreal.Vector(0, 0, 0))
    s.set_actor_label("Storm")
    sounds = import_sounds(info)
    for k, v in {"gap": unreal.Vector2D(*STORM_GAP_S), "flash_lux": FLASH_LUX, "bolt_mesh": load("/Engine/BasicShapes/Cylinder"),
                 "bolt_material": bolt_material(), "sky_parameters": SKY_MPC, "thunder": sounds}.items():
        s.set_editor_property(k, v)
    log(f"storm: lightning every {STORM_GAP_S[0]:.0f}-{STORM_GAP_S[1]:.0f} s, {len(sounds)} thunder sounds")


def main():
    unreal.AssetRegistryHelpers.get_asset_registry().search_all_assets(True)
    info = json.load(open(os.path.join(DATA, "landscape.json")))
    eal.make_directory(MATS)
    rb.new_level()
    clear_ours()
    night(info)
    post()
    fog(info)
    sky_dome(info)
    rb.CORE_STEP_M = info["core"]["step_m"]
    ground = rb.megascans_ground(f"{MATS}/M_Ground", info["layers"], rb.grass_types(rb.clump_meshes(info)))
    core = rb.make_landscape(info["core"], ground, "Landscape_Core")
    rb.paint(core, info["layers"], f"{ASSETS}/Layers")
    far = rb.make_landscape(info["far"], ground, "Landscape_Far")
    rb.paint(far, info["layers"], f"{ASSETS}/Layers", info["far_layers_dir"])
    rb.road(info, rb.road_material(f"{MATS}/M_Road", info["road_half_width_m"], info["road_shoulder_m"]))
    pools(info)
    castle_and_fire(info)
    forest(info)
    bats(info)
    storm(info)
    rb.levels.save_current_level()
    eal.save_directory(ASSETS, only_if_is_dirty=True, recursive=True)
    for a in eal.list_assets(MATS, recursive=False):
        mat = load(a.split(".")[0])
        if isinstance(mat, unreal.Material):
            errs = unreal.WorldTools.material_errors(mat)
            if errs:
                unreal.log_error(f"[transylvania] {mat.get_name()} doesn't compile: {list(errs)}")
    log("saved")


if __name__ == "__main__":
    rb.run(main, "transylvania")
