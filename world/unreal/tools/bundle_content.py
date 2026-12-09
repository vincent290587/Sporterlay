"""Carries the git-ignored Unreal content to another PC (the Windows ride PC):

    python tools/bundle_content.py --bundle riverlands-content.zip
    python tools/bundle_content.py --unbundle riverlands-content.zip

Content/Fab is the Megascans surfaces and plants (licensed to the user, so never in the public
repo) and Content/Riverlands, Content/Transylvania and Content/Giant are everything the build scripts and riverlands_trees.py made,
the built level included, so the other PC needs neither Godot, prep nor a rebuild. The few
generated files the levels read while running (fires and bats, Generated/<world>/) go along too. Unbundling
writes over files of the same name and leaves others alone. Run from any directory; paths are
relative to this script.
"""

import os
import sys
import time
import zipfile

PROJECT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "SporterlayWorld"))
FOLDERS = ("Content/Fab", "Content/F_FreeFlameFx_Pack", "Content/Riverlands", "Content/Transylvania", "Content/Giant", "Content/Endless")
SKIP = (".DS_Store", "Thumbs.db")
# read by the levels while they run (AFireField, ABatSwarm), from Generated/<world>-<seed>/
RUNTIME = ("fires.csv", "bats.csv")


def bundle(path):
    t0, n, size = time.time(), 0, 0
    # uasset/ubulk data is mostly compressed already: a fast level saves minutes for a few %
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        for folder in FOLDERS:
            root = os.path.join(PROJECT, folder)
            if not os.path.isdir(root):
                print(f"missing {root}: nothing of it bundled")
                continue
            for d, _, files in os.walk(root):
                for f in files:
                    if f in SKIP:
                        continue
                    full = os.path.join(d, f)
                    z.write(full, os.path.relpath(full, PROJECT).replace(os.sep, "/"))
                    n += 1
                    size += os.path.getsize(full)
        generated = os.path.join(PROJECT, "Generated")
        for world in sorted(os.listdir(generated)) if os.path.isdir(generated) else []:
            for f in RUNTIME:
                full = os.path.join(generated, world, f)
                if os.path.isfile(full):
                    z.write(full, f"Generated/{world}/{f}")
                    n += 1
                    size += os.path.getsize(full)
    print(f"{n} files, {size / 1e6:.0f} MB -> {path} ({os.path.getsize(path) / 1e6:.0f} MB, {time.time() - t0:.0f} s)")


def unbundle(path):
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        for name in names:
            runtime = name.startswith("Generated/") and name.count("/") == 2 and name.endswith(RUNTIME)
            if ".." in name.split("/") or name.startswith("/") or not (runtime or name.startswith(tuple(f + "/" for f in FOLDERS))):
                raise SystemExit(f"unexpected entry {name}: not unbundling")
        z.extractall(PROJECT)
    print(f"{path} -> {PROJECT} ({len(names)} files)")


def main():
    if len(sys.argv) != 3 or sys.argv[1] not in ("--bundle", "--unbundle"):
        raise SystemExit(__doc__)
    (bundle if sys.argv[1] == "--bundle" else unbundle)(sys.argv[2])


if __name__ == "__main__":
    main()
