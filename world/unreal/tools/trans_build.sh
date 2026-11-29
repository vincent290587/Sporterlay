#!/bin/sh
# Rebuilds the Unreal Transylvania level headless: prep (Godot export, resampling, thunder),
# then the editor build script. Usage: tools/trans_build.sh [seed]
# (UE_ROOT defaults to ~/UnrealEngine). Needs the tree models (riverlands_trees.sh) and the
# Megascans and other Fab models in Content/Fab (fix_fab_assets.py run once), the flame pack.
set -e
SEED=${1:-7}
HERE=$(cd "$(dirname "$0")" && pwd)
PROJECT="$HERE/../SporterlayWorld/SporterlayWorld.uproject"
UE_ROOT=${UE_ROOT:-$HOME/UnrealEngine}
python3 "$HERE/trans_prep.py" --seed "$SEED"
TRANS_DIR="$HERE/../SporterlayWorld/Generated/transylvania-$SEED" \
"$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PROJECT" -ExecutePythonScript="$HERE/trans_build.py" \
    -RenderOffscreen -unattended -nosplash -nosound -stdout -FullStdOutLogOutput
