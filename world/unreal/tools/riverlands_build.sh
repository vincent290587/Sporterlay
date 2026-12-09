#!/bin/sh
# Rebuilds the Riverlands level headless: prep (Godot export + resampling), then the editor
# build script. Usage: tools/riverlands_build.sh [seed]   (UE_ROOT defaults to ~/UnrealEngine)
set -e
SEED=${1:-7}
HERE=$(cd "$(dirname "$0")" && pwd)
PROJECT="$HERE/../SporterlayWorld/SporterlayWorld.uproject"
UE_ROOT=${UE_ROOT:-$HOME/UnrealEngine}
python3 "$HERE/riverlands_prep.py" --seed "$SEED"
RIVERLANDS_DIR="$HERE/../SporterlayWorld/Generated/riverlands-$SEED" \
"$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PROJECT" -ExecutePythonScript="$HERE/riverlands_build.py" \
    -RenderOffscreen -unattended -nosplash -nosound -stdout -FullStdOutLogOutput
