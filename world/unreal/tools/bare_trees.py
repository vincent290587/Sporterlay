"""Stops the leafless trees of the built levels from growing leaves at a distance: swaps their
models for SM_*_Bare copies without Nanite voxels (riverlands_build.bare_mesh explains why).

    UnrealEditor SporterlayWorld.uproject -ExecutePythonScript="<full path>/tools/bare_trees.py" \
        -RenderOffscreen -unattended -nosplash

Only the models change, not where the trees stand, so it needs none of the generated CSVs and
runs on any PC with the content. Close the editor and the world first. Running it again does no
harm. BARE_MAPS=/Game/A/A,/Game/B/B limits it to those levels; BARE_UNDO=1 puts the
original models back.
"""

import os
import sys

import unreal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import riverlands_build as rb   # noqa: E402

MAPS = [m for m in os.environ.get("BARE_MAPS", "").split(",") if m] or [
    "/Game/Transylvania/Transylvania", "/Game/Giant/Giant", "/Game/Endless/Endless"]
UNDO = os.environ.get("BARE_UNDO") == "1"


def log(msg):
    unreal.log(f"[bare] {msg}")


def swapped(mesh):
    if not UNDO:
        return rb.bare_mesh(mesh)
    path = mesh.get_path_name().split(".")[0]
    if not path.endswith("_Bare"):
        return mesh
    old = rb.load(path[:-len("_Bare")])
    if not old:
        raise RuntimeError(f"{path}: the original model is missing")
    return old


def hides_leaves(materials):
    return any(m and m.get_name() == "M_Hidden" for m in materials)


def swap_species(sp):
    """A TreeSpecies whose leaves are hidden gets the other models; True if it had any."""
    if not hides_leaves(sp.get_editor_property("materials")):
        return False
    sp.set_editor_property("meshes", [swapped(m) for m in sp.get_editor_property("meshes") if m])
    return True


def tree_field(field):
    # the placed instances (not ATreeField::Rebuild: it needs trees.csv, which isn't bundled,
    # and removes every tree when the file is missing)
    n = 0
    for c in field.get_components_by_class(unreal.HierarchicalInstancedStaticMeshComponent):
        mesh = c.get_editor_property("static_mesh")
        if mesh and hides_leaves(c.get_editor_property("override_materials")):
            before = c.get_instance_count()
            c.set_static_mesh(swapped(mesh))
            if c.get_instance_count() != before or not hides_leaves(c.get_editor_property("override_materials")):
                raise RuntimeError(f"{c.get_name()}: trees or materials lost in the swap")
            n += before
    # and the species, for a later rebuild
    species = {}
    for name, sp in field.get_editor_property("species").items():
        swap_species(sp)
        species[name] = sp
    field.set_editor_property("species", species)
    return n


def endless(world):
    kinds, n = {}, 0
    for name, k in world.get_editor_property("kinds").items():
        look = k.get_editor_property("look")
        n += swap_species(look)
        k.set_editor_property("look", look)
        kinds[name] = k
    world.set_editor_property("kinds", kinds)
    return n


def main():
    failed = False
    for m in MAPS:
        if not rb.eal.does_asset_exist(m):
            log(f"{m}: not on this PC, skipped")
            continue
        try:
            if not rb.levels.load_level(m):
                raise RuntimeError("can't load it")
            n = 0
            for a in rb.actors.get_all_level_actors():
                if isinstance(a, unreal.TreeField):
                    k = tree_field(a)
                    if k:
                        log(f"{m} {a.get_actor_label()}: {k} leafless trees swapped")
                    n += k
                elif isinstance(a, unreal.EndlessWorld):
                    k = endless(a)
                    log(f"{m} {a.get_actor_label()}: {k} leafless kinds swapped")
                    n += k
            if not n:
                log(f"{m}: no leafless trees found, not saved")
            elif rb.levels.save_current_level():
                log(f"{m}: saved")
            else:
                raise RuntimeError("can't save it (open in another editor?)")
        except Exception as e:   # the level on disk is unchanged; go on with the next one
            failed = True
            unreal.log_error(f"[bare] {m}: FAILED, not saved: {e!r}")
    log("done, with failures" if failed else "done")


rb.run(main, "bare")
