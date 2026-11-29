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
- the castle (Megascans castle wall, moss at its foot; roof; lit windows that flicker), the
  wayside crosses as exported from Godot; Fab models where Godot had torches, braziers and wall
  brackets (props.csv), jack-o'-lanterns; a filmed-fire flipbook on a camera-facing card on
  every fire;
- AFireField: a pool of flickering point lights on the fires nearest the camera;
- the forest: spruce, late-autumn beech (PVE models with rust leaves), bare dead and twisted
  trees (the leaves hidden), mossy boulders; black pools in the deepest hollows;
- ABatSwarm: the Fab bat (its rig's bind pose as a static mesh, the wings beaten by the
  material) circling the great tower and the keep, and low over the road all round.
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
MOON_GLOW = 0.4                # the disc (LRO albedo, ~0.3-0.6) at the night exposure: bright, not burnt white
MOON_HALO = 0.03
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
FLAME_GLOW = 2.5        # the flipbooks' colour at the fixed night exposure
FLAME_FPS = 30.0
FLAME_SMOKE_CUT = 4.0      # x (red - blue): grey smoke 0, orange fire 1
FLAMES = [("/Game/F_FreeFlameFx_Pack/Textures/T_Flame_8", 8), ("/Game/F_FreeFlameFx_Pack/Textures/T_Flame_4", 8)]
FLAME_MAX_TEXTURE = 4096   # the 8K flipbooks at 512 px a frame: plenty for a torch, a quarter of the memory
FAB = "/Game/Fab"
PROP_MODELS = {   # props.csv species -> model
    "lib": f"{FAB}/Megascans/3D/Historic_Medieval_Library_Torch_Metal_Rusty_02_xiwobdo/Medium/SM_xiwobdo_tier_2/StaticMeshes/SM_xiwobdo_tier_2",
    "lamp": f"{FAB}/Medieval_Lamp_Post_💡/medieval_lamp_post/StaticMeshes/medieval_lamp_post",
    "TripoPumpkin": f"{FAB}/Jack_O__Lanterns/TripoPumpkin",
    "KitPumpkin1": f"{FAB}/Jack_O__Lanterns/KitPumpkin1",
    "EvilPumpkin1": f"{FAB}/Jack_O__Lanterns/EvilPumpkin1",
    "LoonyPumpkin1": f"{FAB}/Jack_O__Lanterns/LoonyPumpkin1",
}
# jack-o'-lanterns: model -> texture prefix (the imports' material leaves the carved face unlit)
PUMPKIN_TEXTURES = {"TripoPumpkin": "TripoPumpkin_Tripo", "KitPumpkin1": "KitPumpkin_KitPumpkin",
                    "EvilPumpkin1": "EvilPumpkin_EvilPumpkin", "LoonyPumpkin1": "LoonyPumpkin_LoonyPumpkin"}
PUMPKIN_GLOW = 20.0      # the emissive map only lights the carved rims
CASTLE_WALL = "Surfaces/Castle_Wall_tbhoajkr/Medium/tbhoajkr_tier_2/Textures/T_tbhoajkr_2K"
CASTLE_MOSS = "Surfaces/Castle_Wall_tc2kbiqt/Medium/tc2kbiqt_tier_2/Textures/T_tc2kbiqt_2K"
MOSS_HEIGHT_CM = 300.0     # the mossy stone fades out this far over the courtyard level
MOSS_TINT = (0.55, 0.55, 0.45)
CASTLE_LEVEL = 4.0        # the scan's brightness around the vertex colours: keeps the palette's level
BAT_MODEL = f"{FAB}/Bat/bat/SkeletalMeshes/bat"
BAT_TEXTURE = f"{FAB}/Bat/bat/Textures/bat_texture_0"
BAT_SPAN_CM = 100.0        # so the CSV scale is the span in m (trans_prep: 25-45 cm)
BAT_SHADE = 0.18           # the scan's tan fur down to a near-black brown
BAT_BODY_SLOT = 1          # 0 is the eyes, floating over the head in the bind pose: dropped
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
    up = node(m, unreal.MaterialExpressionComponentMask, -1500, -300, r=False, g=False, b=True, a=False)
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
    # the moon: the real one (trans_prep's disc from NASA's LRO map, north up), a faint halo
    mdot = node(m, unreal.MaterialExpressionDotProduct, -1350, 700)
    wire(m, dirn, mdot, "A")
    wire(m, vec3(m, md, -1500, 700), mdot, "B")
    tex = import_texture(info["moon_texture"], f"{ASSETS}/Textures", "T_Moon") if info.get("moon_texture") else None
    if tex:
        # on a dome 20 km out the streamer would only ever load a blurry low mip
        tex.set_editor_property("never_stream", True)
        tex.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_SKYBOX)
        tex.set_editor_property("mip_gen_settings", unreal.TextureMipGenSettings.TMGS_SHARPEN5)   # ~60 px on screen
        eal.save_loaded_asset(tex)
        # the disc's UV: the direction's offset from the moon along its right and up, over its radius
        mdv = unreal.Vector(*md)
        right = unreal.Vector(0, 0, 1).cross(mdv).normal()
        upv = mdv.cross(right).normal()
        k = 0.5 / math.sin(math.radians(MOON_DISC_DEG * 0.5))
        du = node(m, unreal.MaterialExpressionDotProduct, -1350, 900)
        wire(m, dirn, du, "A")
        wire(m, vec3(m, (right.x * k, right.y * k, right.z * k), -1500, 900), du, "B")
        dv = node(m, unreal.MaterialExpressionDotProduct, -1350, 1000)
        wire(m, dirn, dv, "A")
        wire(m, vec3(m, (-upv.x * k, -upv.y * k, -upv.z * k), -1500, 1000), dv, "B")
        uv_in = node(m, unreal.MaterialExpressionAppendVector, -1200, 950)
        wire(m, du, uv_in, "A")
        wire(m, dv, uv_in, "B")
        uv = node(m, unreal.MaterialExpressionAdd, -1100, 950, const_b=0.5)
        wire(m, uv_in, uv, "A")
        ts = node(m, unreal.MaterialExpressionTextureSample, -950, 900, texture=tex)
        wire(m, uv, ts, "UVs")
        # cut to the disc by direction (the clamped texture repeats its border outwards)
        disc = node(m, unreal.MaterialExpressionSmoothStep, -950, 1050)
        wire(m, mdot, disc, "Value")
        wire(m, scalar(m, math.cos(math.radians(MOON_DISC_DEG * 0.505)), -1100, 1100), disc, "Min")
        wire(m, scalar(m, math.cos(math.radians(MOON_DISC_DEG * 0.49)), -1100, 1150), disc, "Max")
        moon = mul(m, mul(m, ts, disc, -650, 950, "RGB"), scalar(m, MOON_GLOW, -800, 1050), -500, 950)
    else:
        disc = node(m, unreal.MaterialExpressionSmoothStep, -1200, 700)
        wire(m, mdot, disc, "Value")
        wire(m, scalar(m, math.cos(math.radians(MOON_DISC_DEG * 0.5)), -1350, 800), disc, "Min")
        wire(m, scalar(m, math.cos(math.radians(MOON_DISC_DEG * 0.45)), -1350, 850), disc, "Max")
        moon = mul(m, mul(m, disc, scalar(m, 0.45, -1350, 950), -1050, 750), vec3(m, (0.85, 0.9, 1.0), -1050, 850), -900, 750)
    ms = node(m, unreal.MaterialExpressionSaturate, -1200, 1150)
    wire(m, mdot, ms)
    halo = node(m, unreal.MaterialExpressionPower, -1050, 1150, const_exponent=1500.0)
    wire(m, ms, halo, "Base")
    moon = add(m, moon, mul(m, halo, vec3(m, (MOON_HALO * 0.85, MOON_HALO * 0.9, MOON_HALO), -1050, 1250), -900, 1150), -400, 1000)
    sky = add(m, sky, moon, -300, 300)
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


def castle_stone_material(path, base_z):
    """The castle's vertex colours (Godot's stone palette) on the Megascans castle wall, the mossy
    wall blended in towards the courtyard level and below it (the crag-side foundations)."""
    m = fresh(path, unreal.Material, unreal.MaterialFactoryNew())
    vc = node(m, unreal.MaterialExpressionVertexColor, -1300, 0)
    tex = {k: load(f"{rb.MS}/{CASTLE_WALL}_{k}") for k in ("B", "N")}
    moss = {k: load(f"{rb.MS}/{CASTLE_MOSS}_{k}") for k in ("B", "N")}
    wb, wb_o = world_aligned(m, WORLD_ALIGNED, tex["B"], -1500, 200, "XYZ Texture")
    wn, wn_o = world_aligned(m, WORLD_ALIGNED_NORMAL, tex["N"], -1500, 500, "XYZ Texture")
    mb, mb_o = world_aligned(m, WORLD_ALIGNED, moss["B"], -1500, 800, "XYZ Texture")
    mn, mn_o = world_aligned(m, WORLD_ALIGNED_NORMAL, moss["N"], -1500, 1100, "XYZ Texture")
    tint = node(m, unreal.MaterialExpressionMultiply, -1150, 800)
    wire(m, mb, tint, "A", mb_o)
    wire(m, node(m, unreal.MaterialExpressionConstant3Vector, -1300, 900, constant=unreal.LinearColor(*MOSS_TINT, 1)), tint, "B")
    # moss: 1 at and below the courtyard level, 0 MOSS_HEIGHT_CM over it
    lp = local_position(m, -1500, 1400)
    z = node(m, unreal.MaterialExpressionComponentMask, -1300, 1400, r=False, g=False, b=True, a=False)
    wire(m, lp, z)
    dz = node(m, unreal.MaterialExpressionSubtract, -1150, 1400, const_b=base_z + MOSS_HEIGHT_CM)
    wire(m, z, dz, "A")
    k = node(m, unreal.MaterialExpressionMultiply, -1000, 1400, const_b=-1.0 / MOSS_HEIGHT_CM)
    wire(m, dz, k, "A")
    mask = node(m, unreal.MaterialExpressionSaturate, -850, 1400)
    wire(m, k, mask)
    albedo = node(m, unreal.MaterialExpressionLinearInterpolate, -850, 300)
    wire(m, wb, albedo, "A", wb_o)
    wire(m, tint, albedo, "B")
    wire(m, mask, albedo, "Alpha")
    normal = node(m, unreal.MaterialExpressionLinearInterpolate, -850, 600)
    wire(m, wn, normal, "A", wn_o)
    wire(m, mn, normal, "B", mn_o)
    wire(m, mask, normal, "Alpha")
    mul = node(m, unreal.MaterialExpressionMultiply, -650, 100)
    wire(m, vc, mul, "A", "RGB")
    wire(m, albedo, mul, "B")
    lvl = node(m, unreal.MaterialExpressionMultiply, -500, 100, const_b=CASTLE_LEVEL)
    wire(m, mul, lvl, "A")
    mel.connect_material_property(lvl, "", MP.MP_BASE_COLOR)
    mel.connect_material_property(normal, "", MP.MP_NORMAL)
    m.set_editor_property("tangent_space_normal", False)
    mel.connect_material_property(scalar(m, 0.85, -400, 300), "", MP.MP_ROUGHNESS)
    mel.connect_material_property(scalar(m, 0.3, -400, 400), "", MP.MP_SPECULAR)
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
    """A PNG from the prep output as a clamped sRGB texture asset."""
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
        tex.set_editor_property("address_x", unreal.TextureAddress.TA_CLAMP)
        tex.set_editor_property("address_y", unreal.TextureAddress.TA_CLAMP)
        eal.save_loaded_asset(tex)
    return tex


def flame_card_material(path, tex_path, frames):
    """A filmed fire flipbook (frames x frames, base at the bottom of each cell) on the flame
    cards from trans_prep: turned about Z to face the camera (the card is built across X; the
    vertex colour R holds its width / 200 cm), each fire its own place in the loop (G) and
    some mirrored (B). Additive: the smoke in the flipbook drops out, the fire glows."""
    tex = load(tex_path)
    if tex.get_editor_property("max_texture_size") != FLAME_MAX_TEXTURE:
        tex.set_editor_property("max_texture_size", FLAME_MAX_TEXTURE)
        eal.save_loaded_asset(tex)
    m = fresh(path, unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_ADDITIVE)
    m.set_editor_property("two_sided", True)
    E = unreal

    def op(cls, x, y, ia=None, ib=None, ia_out="", ib_out="", **kw):
        if cls == E.MaterialExpressionComponentMask:   # its flags don't all default to off
            kw = {ch: kw.get(ch, False) for ch in "rgba"}
        n = node(m, cls, x, y, **kw)
        if ia is not None:
            wire(m, ia, n, "A" if ib is not None or cls in (E.MaterialExpressionMultiply, E.MaterialExpressionAdd, E.MaterialExpressionSubtract) else "", ia_out)
        if ib is not None:
            wire(m, ib, n, "B", ib_out)
        return n

    uv = node(m, E.MaterialExpressionTextureCoordinate, -2400, 0)
    uu = op(E.MaterialExpressionComponentMask, -2250, 0, uv, r=True)
    vv = op(E.MaterialExpressionComponentMask, -2250, 100, uv, g=True)
    vc = node(m, E.MaterialExpressionVertexColor, -2550, 300)
    vc_r = op(E.MaterialExpressionComponentMask, -2400, 300, vc, r=True)
    vc_g = op(E.MaterialExpressionComponentMask, -2400, 400, vc, g=True)
    vc_b = op(E.MaterialExpressionComponentMask, -2400, 500, vc, b=True)
    # --- facing the camera: offset = (u - 0.5) * width * (camera right, level - X)
    right = node(m, E.MaterialExpressionTransform, -2100, 600)
    right.set_editor_property("transform_source_type", E.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_VIEW)
    right.set_editor_property("transform_type", E.MaterialVectorCoordTransform.TRANSFORM_WORLD)
    wire(m, node(m, E.MaterialExpressionConstant3Vector, -2250, 600, constant=E.LinearColor(1, 0, 0, 1)), right, "")
    level = op(E.MaterialExpressionMultiply, -1950, 600, right, node(m, E.MaterialExpressionConstant3Vector, -2100, 700, constant=E.LinearColor(1, 1, 0, 1)))
    rn = op(E.MaterialExpressionNormalize, -1800, 600, level)
    diff = op(E.MaterialExpressionSubtract, -1650, 600, rn, node(m, E.MaterialExpressionConstant3Vector, -1800, 700, constant=E.LinearColor(1, 0, 0, 1)))
    du = op(E.MaterialExpressionSubtract, -1950, 450, uu, const_b=0.5)
    width = op(E.MaterialExpressionMultiply, -2100, 350, vc_r, const_b=200.0)
    off = op(E.MaterialExpressionMultiply, -1800, 450, du, width)
    wpo = op(E.MaterialExpressionMultiply, -1500, 500, off, diff)
    mel.connect_material_property(wpo, "", MP.MP_WORLD_POSITION_OFFSET)
    # --- the flipbook: frame = floor(frac(t * fps / n + phase) * n), the next one blended in
    n = frames * frames
    t = node(m, E.MaterialExpressionTime, -2400, 900)
    tk = op(E.MaterialExpressionMultiply, -2250, 900, t, const_b=FLAME_FPS / n)
    ph = op(E.MaterialExpressionAdd, -2100, 900, tk, vc_g)
    fr = op(E.MaterialExpressionFrac, -1950, 900, ph)
    f = op(E.MaterialExpressionMultiply, -1800, 900, fr, const_b=float(n))
    fi = op(E.MaterialExpressionFloor, -1650, 900, f)
    blend = op(E.MaterialExpressionFrac, -1650, 1000, f)
    # mirrored: u -> 1 - u
    one_u = op(E.MaterialExpressionOneMinus, -2100, 0, uu)
    um = op(E.MaterialExpressionLinearInterpolate, -1950, 0, uu, one_u)
    wire(m, vc_b, um, "Alpha")
    inv_v = op(E.MaterialExpressionOneMinus, -2100, 100, vv)

    def cell_uv(frame, x, y):
        col = op(E.MaterialExpressionFmod, x, y, frame, node(m, E.MaterialExpressionConstant, x - 150, y + 60, r=float(frames)))
        row = op(E.MaterialExpressionFloor, x + 150, y + 100, op(E.MaterialExpressionMultiply, x, y + 100, frame, const_b=1.0 / frames))
        cu = op(E.MaterialExpressionAdd, x + 300, y, col, um)
        cv = op(E.MaterialExpressionAdd, x + 300, y + 100, row, inv_v)
        both = op(E.MaterialExpressionAppendVector, x + 450, y, cu, cv)
        return op(E.MaterialExpressionMultiply, x + 600, y, both, const_b=1.0 / frames)

    f0 = cell_uv(fi, -1400, 900)
    nxt = op(E.MaterialExpressionFmod, -1500, 1200, op(E.MaterialExpressionAdd, -1650, 1200, fi, const_b=1.0),
             node(m, E.MaterialExpressionConstant, -1650, 1300, r=float(n)))
    f1 = cell_uv(nxt, -1400, 1200)
    s0 = node(m, E.MaterialExpressionTextureSample, -600, 900, texture=tex)
    wire(m, f0, s0, "UVs")
    s1 = node(m, E.MaterialExpressionTextureSample, -600, 1200, texture=tex)
    wire(m, f1, s1, "UVs")
    rgba = op(E.MaterialExpressionLinearInterpolate, -350, 1000, s0, s1, ia_out="RGBA", ib_out="RGBA")
    wire(m, blend, rgba, "Alpha")
    rgb = op(E.MaterialExpressionComponentMask, -200, 950, rgba, r=True, g=True, b=True)
    al = op(E.MaterialExpressionComponentMask, -200, 1100, rgba, a=True)
    # the flipbook's smoke is grey: keep what's fire (red well over blue)
    red = op(E.MaterialExpressionComponentMask, -200, 1250, rgba, r=True)
    blue = op(E.MaterialExpressionComponentMask, -200, 1350, rgba, b=True)
    fire = op(E.MaterialExpressionSaturate, 100, 1300, op(E.MaterialExpressionMultiply, -50, 1300,
              op(E.MaterialExpressionSubtract, -100, 1300, red, blue), const_b=FLAME_SMOKE_CUT))
    lit = op(E.MaterialExpressionMultiply, 0, 1100, op(E.MaterialExpressionMultiply, -50, 1000, rgb, al), fire)
    glow = op(E.MaterialExpressionMultiply, 150, 1000, lit, const_b=FLAME_GLOW)
    mel.connect_material_property(glow, "", MP.MP_EMISSIVE_COLOR)
    mel.recompile_material(m)
    return m


def ensure_nanite(mesh):
    """Fab models that come without Nanite (the 30-75k triangle jack-o'-lanterns): on, saved."""
    ns = mesh.get_editor_property("nanite_settings")
    if not ns.get_editor_property("enabled"):
        ns.set_editor_property("enabled", True)
        mesh.set_editor_property("nanite_settings", ns)
        eal.save_loaded_asset(mesh)
        log(f"nanite on for {mesh.get_path_name()}")


def pumpkin_material(name, prefix):
    """The scan's colour, normal and roughness, its emissive map (the candle inside showing
    through the carved face) glowing and flickering."""
    t = {k: load(f"{FAB}/Jack_O__Lanterns/{prefix}_{k}") for k in ("BaseColor", "Normal", "OcclusionRoughnessMetallic", "Emissive")}
    m = fresh(f"{MATS}/M_Pumpkin_{name}", unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("used_with_nanite", True)
    m.set_editor_property("used_with_instanced_static_meshes", True)
    if t["BaseColor"]:
        b = node(m, unreal.MaterialExpressionTextureSample, -600, 0, texture=t["BaseColor"])
        mel.connect_material_property(b, "RGB", MP.MP_BASE_COLOR)
    if t["Normal"]:
        n = node(m, unreal.MaterialExpressionTextureSample, -600, 250, texture=t["Normal"],
                 sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
        mel.connect_material_property(n, "RGB", MP.MP_NORMAL)
    if t["OcclusionRoughnessMetallic"]:
        o = node(m, unreal.MaterialExpressionTextureSample, -600, 500, texture=t["OcclusionRoughnessMetallic"])
        mel.connect_material_property(o, "G", MP.MP_ROUGHNESS)
    if t["Emissive"]:
        e = node(m, unreal.MaterialExpressionTextureSample, -600, 750, texture=t["Emissive"])
        f = flicker(m, -700, 1000, 11.0, 0.4)
        k = node(m, unreal.MaterialExpressionMultiply, -300, 750)
        wire(m, e, k, "A", "RGB")
        wire(m, f, k, "B")
        g = node(m, unreal.MaterialExpressionMultiply, -150, 750, const_b=PUMPKIN_GLOW)
        wire(m, k, g, "A")
        mel.connect_material_property(g, "", MP.MP_EMISSIVE_COLOR)
    mel.recompile_material(m)
    return m


def props(info):
    """The Fab torches, lamp posts and jack-o'-lanterns from props.csv (an ATreeField: each model
    at its own size times the CSV scale)."""
    t = actors.spawn_actor_from_class(unreal.TreeField, unreal.Vector(0, 0, 0))
    t.set_actor_label("Props")
    t.set_editor_property("csv_file", os.path.join(DATA, info["props"]))
    t.set_editor_property("cull_distance", 120000.0)
    sp_all, missing = {}, []
    for name, path in PROP_MODELS.items():
        mesh = load(path)
        if not mesh:
            missing.append(name)
            continue
        if "Pumpkin" in name:
            ensure_nanite(mesh)
        rb.allow_instancing(mesh)
        b = mesh.get_bounding_box()
        h = (b.max.z - b.min.z) / 100.0
        sp = unreal.TreeSpecies()
        sp.set_editor_property("meshes", [mesh])
        sp.set_editor_property("keep_proportions", True)
        sp.set_editor_property("size_m", unreal.Vector2D(h, h))
        sp.set_editor_property("sink_m", 0.02)
        if name in PUMPKIN_TEXTURES:
            sp.set_editor_property("materials", [pumpkin_material(name, PUMPKIN_TEXTURES[name])])
        sp_all[name] = sp
    t.set_editor_property("species", sp_all)
    t.rebuild()
    log(f"props: {t.get_tree_count()}" + (f" (missing models: {missing})" if missing else ""))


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
    stone = castle_stone_material(f"{MATS}/M_CastleStone", info["castle_centre_cm"][2])
    roof = vcol_material(f"{MATS}/M_CastleRoof", 0.5, None, 0.5)
    place_mesh("castle_stone", [stone], "CastleStone")
    place_mesh("castle_roof", [roof], "CastleRoof")
    for k, col in WINDOW_COLOURS.items():
        if info.get("windows", {}).get(k):
            place_mesh(f"windows_{k}", [window_material(f"{MATS}/M_Windows_{k}", col)], f"Windows_{k}",
                       nanite=True, shadows=False, colours=False)
    place_mesh("fixtures", [vcol_material(f"{MATS}/M_Fixtures", 0.75)], "Fixtures")
    flames = [flame_card_material(f"{MATS}/M_Flame_{k}", path, n) for k, (path, n) in enumerate(FLAMES)]
    p = lambda s: os.path.join(DATA, s)
    vf, tf, uf, cf, gf = info["flames"]
    mesh = unreal.WorldTools.mesh_from_parts(p(vf), p(tf), f"{ASSETS}/SM_Flames", flames, p("flames_normals.f32"),
                                             p(cf), p(gf), 200.0, False, p(uf))
    eal.save_loaded_asset(mesh)
    a = actors.spawn_actor_from_object(mesh, unreal.Vector(0, 0, 0))
    a.set_actor_label("Flames")
    a.static_mesh_component.set_editor_property("cast_shadow", False)
    props(info)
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
    """The Fab bat's rig in its bind pose (wings spread) as a static mesh: turned to Godot's bat
    axes (wings along X, the head forwards along +Y, belly down), BAT_SPAN_CM across, the eyes
    dropped. The material beats the wings by distance from the body."""
    import struct
    src = os.path.join(DATA, "bat_src")
    if not unreal.WorldTools.mesh_to_buffers(load(BAT_MODEL), src):
        raise RuntimeError(f"can't read {BAT_MODEL}")
    rd = lambda s, f: list(struct.iter_unpack(f, open(f"{src}_{s}", "rb").read()))
    v, nrm, uvs, groups = rd("verts.f32", "<3f"), rd("normals.f32", "<3f"), rd("uvs.f32", "<2f"), rd("groups.i32", "<i")
    keep = [t for t, (g,) in enumerate(groups) if g == BAT_BODY_SLOT]
    body = [v[3 * t + k] for t in keep for k in range(3)]
    lo = [min(p[i] for p in body) for i in range(3)]
    hi = [max(p[i] for p in body) for i in range(3)]
    k = BAT_SPAN_CM / (hi[1] - lo[1])
    # the model: up the Z axis, wings along Y, belly towards -X. Godot's: (Y, Z, X) of it.
    cx, cy, cz = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2] + (hi[2] - lo[2]) * 0.45
    out_v, out_n, out_uv = [], [], []
    for t in keep:
        for j in range(3):
            x, y, z = v[3 * t + j]
            nx, ny, nz = nrm[3 * t + j]
            out_v += [(y - cy) * k, (z - cz) * k, (x - cx) * k]
            out_n += [ny, nz, nx]
            out_uv += list(uvs[3 * t + j])
    files = {}
    for name, fmt, data in (("verts", "f", out_v), ("normals", "f", out_n), ("uvs", "f", out_uv),
                            ("tris", "i", list(range(len(keep) * 3)))):
        files[name] = os.path.join(DATA, f"bat_{name}.{'f32' if fmt == 'f' else 'i32'}")
        with open(files[name], "wb") as f:
            f.write(struct.pack(f"<{len(data)}{fmt}", *data))
    m = fresh(f"{MATS}/M_Bat", unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("used_with_instanced_static_meshes", True)
    m.set_editor_property("two_sided", True)
    tex = load(BAT_TEXTURE)
    if tex:
        ts = node(m, unreal.MaterialExpressionTextureSample, -700, 0, texture=tex)
        dark = node(m, unreal.MaterialExpressionMultiply, -400, 0, const_b=BAT_SHADE)
        wire(m, ts, dark, "A", "RGB")
        mel.connect_material_property(dark, "", MP.MP_BASE_COLOR)
    else:
        mel.connect_material_property(node(m, unreal.MaterialExpressionConstant3Vector, -400, 0,
                                           constant=unreal.LinearColor(0.012, 0.01, 0.01, 1)), "", MP.MP_BASE_COLOR)
    mel.connect_material_property(scalar(m, 0.8, -400, 100), "", MP.MP_ROUGHNESS)
    # wingbeat: up and down by |local x|, ~7 beats a second, each bat its own phase
    lp = node(m, unreal.MaterialExpressionPreSkinnedPosition, -1200, 300)
    lx = node(m, unreal.MaterialExpressionComponentMask, -1050, 300, r=True, g=False, b=False, a=False)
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
    mesh = unreal.WorldTools.mesh_from_parts(files["verts"], files["tris"], f"{ASSETS}/SM_Bat", [m], files["normals"], "", "",
                                             200.0, False, files["uvs"])
    eal.save_loaded_asset(mesh)
    log(f"bat: {len(keep)} triangles")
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
