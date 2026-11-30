"""Grows the Riverlands tree models with the Procedural Vegetation Editor (PVE, an experimental
engine plugin) and exports them as static meshes to /Game/Riverlands/Trees.

Run once, headless (the level build only places them; tools/riverlands_build.py):

    UnrealEditor SporterlayWorld.uproject -ExecutePythonScript="tools/riverlands_trees.py" \
        -RenderOffscreen -unattended -nosplash

Each model is a copy of one of PVE's shipped sample plants with a grower preset and a seed of
our own, so the same script always makes the same trees. RIVERLANDS_TREES=name,name limits
the run to those models. Each model is grown (ExecuteGraph), then exported, one at a time from a ticker,
since both are asynchronous.
"""

import os
import time

import unreal

pve = unreal.get_editor_subsystem(unreal.ProceduralVegetationEditorSubsystem)
eal = unreal.EditorAssetLibrary
OUT = "/Game/Riverlands/Trees"
GRAPHS = "/Game/Riverlands/Trees/Graphs"
SAMPLES = "/ProceduralVegetationEditor/SampleAssets/StarterContent"
PRESETS = SAMPLES + "/Presets"
SAMPLE = {
    "deciduous": f"{SAMPLES}/DeciduousTree_01/PVE_Sample_Deciduous_Tree_01",
    "conifer": f"{SAMPLES}/ConiferTree_01/PVE_Sample_Conifer_Tree_01",
    "shrub": f"{SAMPLES}/Deciduous_Shrub_01/PVE_Sample_Deciduous_Shrub_01",
}
# model name: (sample, grower preset or None for the sample's own, seed)
MODELS = {
    "Broadleaf_A": ("deciduous", "PVE_Preset_Leaf_Tree_01", 11),
    "Broadleaf_B": ("deciduous", "PVE_Preset_Leaf_Tree_02", 12),
    "Broadleaf_C": ("deciduous", None, 13),
    "Birch_A": ("deciduous", "PVE_Preset_Leaf_Tree_04", 21),
    "Birch_B": ("deciduous", "PVE_Preset_Leaf_Tree_04", 22),
    "Pine_A": ("conifer", None, 31),
    "Pine_B": ("conifer", None, 32),     # PVE_Preset_Pine_01 grew a 60 m-wide cedar-like tree
    "Spruce_A": ("conifer", None, 41),   # PVE_Preset_Spruce_01: 60 m wide, too
    "Spruce_B": ("conifer", None, 42),   # PVE_Preset_Spruce_02: 22 m wide, 2.7 M triangles, and a
                                         # 30 min Nanite build on a PC's first start
    "Twisted_A": ("shrub", "PVE_Preset_Leaf_Tree_04", 51),
    "Twisted_B": ("shrub", None, 52),
    "Shrub_A": ("shrub", None, 61),   # roadside bushes (riverlands_build.py PROPS), scaled down
    "Shrub_B": ("shrub", "PVE_Preset_Leaf_Tree_02", 62),
}
# grower parameters per model, on top of the preset ("a.b": value, struct paths in GrowerParams).
# The grower's randomness comes from GrowerParams.RandomSeed (the node's own PCG seed isn't
# used), and only shows where there's jitter: the conifer sample has none, so without these
# Pine_A, Pine_B and Spruce_A grew as the same tree
JITTER = {"directional.apical_random_angle": 6.0, "directional.axillary_random_angle": 12.0}
VARY = {
    "Pine_B": {"phyllotaxy.axil_angle": +12.0},     # wider-spreading branches
    "Spruce_A": {"phyllotaxy.axil_angle": -10.0},   # branches held closer to the trunk
    "Spruce_B": {"phyllotaxy.axil_angle": +5.0},
}
TIMEOUT_S = 600.0
T0 = time.time()


def log(msg):
    unreal.log(f"[trees {time.time() - T0:6.1f} s] {msg}")


def make_graph(name, sample, preset, seed):
    """A copy of the sample with the preset and seed on its growers."""
    path = f"{GRAPHS}/PVE_{name}"
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    graph = pve.create_graph(f"PVE_{name}", GRAPHS, unreal.load_asset(SAMPLE[sample]))
    preset_asset = unreal.load_asset(f"{PRESETS}/{preset}") if preset else None
    growers = [n for n in graph.get_editor_property("nodes") if n.get_name().startswith("ProceduralVegetationGrower")]
    for k, n in enumerate(growers):
        s = n.get_settings()
        s.set_editor_property("seed", seed * 1000 + k)
        if preset_asset and k == 0:   # the trunk grower; the others grow side shoots and grafts
            s.set_editor_property("preset", preset_asset)   # copies its parameters in
        params = s.get_editor_property("grower_params")
        params.set_editor_property("random_seed", seed * 1000 + k)
        changes = [f"seed {seed * 1000 + k}"]
        for path, v in list(JITTER.items()) + list(VARY.get(name, {}).items()):
            old = set_path(params, path, v, relative=path not in JITTER)
            changes.append(f"{path} {old:g} -> {get_path(params, path):g}")
        s.set_editor_property("grower_params", params)
        log(f"{name} grower {k}: {', '.join(changes)}")
    return graph


def get_path(struct, path):
    for key in path.split("."):
        struct = struct.get_editor_property(key)
    return struct


def set_path(struct, path, value, relative=False):
    """Sets a nested struct value (structs come back from Python as copies, so each level is
    written back on the way out). Returns the old value."""
    head, _, rest = path.partition(".")
    if not rest:
        old = struct.get_editor_property(head)
        struct.set_editor_property(head, old + value if relative else max(old, value))
        return old
    inner = struct.get_editor_property(head)
    old = set_path(inner, rest, value, relative)
    struct.set_editor_property(head, inner)
    return old


def export_settings(graph, name):
    node = pve.get_export_settings(graph)[0]
    s = node.settings.copy()
    s.set_editor_property("content_browser_folder", unreal.DirectoryPath(path=OUT))
    s.set_editor_property("mesh_name", f"SM_{name}")
    s.set_editor_property("export_mesh_type", unreal.PVExportMeshType.STATIC_MESH)
    s.set_editor_property("replace_policy", unreal.PVAssetReplacePolicy.REPLACE)
    return node.node_name, s


def main():
    only = [x for x in os.environ.get("RIVERLANDS_TREES", "").split(",") if x]
    jobs = [(k, v) for k, v in MODELS.items() if not only or k in only]
    eal.make_directory(GRAPHS)
    state = {"i": -1, "result": None, "phase": "", "started": 0.0, "done": [], "failed": []}

    def next_job():
        state["i"] += 1
        if state["i"] >= len(jobs):
            log(f"done: {len(state['done'])} exported {state['done']}, failed {state['failed']}")
            unreal.SystemLibrary.quit_editor()
            return
        name, (sample, preset, seed) = jobs[state["i"]]
        try:
            graph = make_graph(name, sample, preset, seed)
            state["result"] = pve.execute_graph(graph)
            state["phase"] = "grow"
            state["started"] = time.time()
            state["graph"] = graph
            log(f"{name}: growing ({sample}, {preset or 'sample preset'}, seed {seed})")
        except Exception as e:
            log(f"{name}: FAILED to start: {e!r}")
            state["failed"].append(name)
            state["result"] = None

    def on_tick(_dt):
        r = state["result"]
        if r is None:
            next_job()
            return True
        if not r.is_complete:
            if time.time() - state["started"] > TIMEOUT_S:
                pve.cancel_export(state["graph"])
                log(f"{jobs[state['i']][0]}: timed out")
                state["failed"].append(jobs[state["i"]][0])
                state["result"] = None
            return True
        name = jobs[state["i"]][0]
        if state["phase"] == "grow" and not r.error:
            node, settings = export_settings(state["graph"], name)
            log(f"{name}: grown in {time.time() - state['started']:.0f} s, exporting")
            state["result"] = pve.export_with_settings(state["graph"], node, settings, True, True)
            state["phase"] = "export"
            return True
        if r.error:
            log(f"{name}: FAILED: {r.error}")
            state["failed"].append(name)
        else:
            mesh = unreal.load_asset(f"{OUT}/SM_{name}")
            if mesh:
                size = mesh.get_bounding_box().max - mesh.get_bounding_box().min
                log(f"{name}: exported in {time.time() - state['started']:.0f} s, "
                    f"{size.x / 100:.1f} x {size.y / 100:.1f} x {size.z / 100:.1f} m")
                state["done"].append(name)
            else:
                log(f"{name}: export finished but SM_{name} isn't there")
                state["failed"].append(name)
        eal.save_directory(GRAPHS, only_if_is_dirty=True, recursive=True)
        state["result"] = None
        return True

    unreal.register_ticker_callback(on_tick)


main()
