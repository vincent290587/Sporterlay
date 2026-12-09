#!/bin/sh
# Rebuilds the Unreal Giant Wetland level headless: prep (Godot export, resampling), then the
# editor build script. Usage: tools/giant_build.sh [seed]   (UE_ROOT defaults to ~/UnrealEngine).
# Needs the tree models (riverlands_trees.sh) and the Megascans in Content/Fab.
set -e
SEED=${1:-7}
HERE=$(cd "$(dirname "$0")" && pwd)
PROJECT="$HERE/../SporterlayWorld/SporterlayWorld.uproject"
UE_ROOT=${UE_ROOT:-$HOME/UnrealEngine}
python3 "$HERE/giant_prep.py" --seed "$SEED"
GIANT_DIR="$HERE/../SporterlayWorld/Generated/giant-$SEED" \
"$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PROJECT" -ExecutePythonScript="$HERE/giant_build.py" \
    -RenderOffscreen -unattended -nosplash -nosound -stdout -FullStdOutLogOutput
