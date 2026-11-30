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
    rb.levels.save_current_level()
    eal.save_directory(ASSETS, only_if_is_dirty=True, recursive=True)
    log("saved")


if __name__ == "__main__":
    rb.run(main, "endless")
