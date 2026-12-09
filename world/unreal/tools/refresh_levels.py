"""Refreshes the built levels without rebuilding them, after a tree or prop model was regrown
(riverlands_trees.sh) or a generated CSV changed: every ATreeField is rebuilt (instance scales
come from the mesh bounds at build time, so a regrown model is otherwise placed at the old
model's size), and the csv_file of every TreeField, FireField and BatSwarm is stored relative to
the project (riverlands_build.data_file), so the level finds it on any PC.

    UnrealEditor SporterlayWorld.uproject -ExecutePythonScript="tools/refresh_levels.py" \
        -RenderOffscreen -unattended -nosplash

REFRESH_MAPS=/Game/A/A,/Game/B/B limits it to those levels (default: Riverlands, Transylvania).
"""

import os

import unreal

PROJECT = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir())
MAPS = [m for m in os.environ.get("REFRESH_MAPS", "").split(",") if m] or [
    "/Game/Riverlands/Riverlands", "/Game/Transylvania/Transylvania"]
levels = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)


def log(msg):
    unreal.log(f"[refresh] {msg}")


def relative(path):
    """An absolute Generated/<folder>/<file> path (from this or another PC) as Generated/<folder>/<file>."""
    parts = path.replace("\\", "/").split("/")
    if len(parts) >= 3 and parts[-3] == "Generated":
        return "/".join(parts[-3:])
    return path


def main():
    for m in MAPS:
        if not levels.load_level(m):
            log(f"{m}: can't load")
            continue
        n = 0
        for a in actors.get_all_level_actors():
            if not isinstance(a, (unreal.TreeField, unreal.FireField, unreal.BatSwarm)):
                continue
            old = a.get_editor_property("csv_file")
            new = relative(old)
            if new != old:
                a.set_editor_property("csv_file", new)
                log(f"{m} {a.get_actor_label()}: csv_file {old} -> {new}")
            if isinstance(a, unreal.TreeField):
                a.rebuild()
                log(f"{m} {a.get_actor_label()}: rebuilt, {a.get_tree_count()} instances")
            n += 1
        levels.save_current_level()
        log(f"{m}: {n} actors refreshed, saved")
    unreal.SystemLibrary.quit_editor()


main()
