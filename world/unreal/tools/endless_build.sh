#!/bin/sh
# Sets up the Unreal Endless level headless (nothing to export: the world is generated while
# riding). Usage: tools/endless_build.sh   (UE_ROOT defaults to ~/UnrealEngine).
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
PROJECT="$HERE/../SporterlayWorld/SporterlayWorld.uproject"
UE_ROOT=${UE_ROOT:-$HOME/UnrealEngine}
"$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PROJECT" -ExecutePythonScript="$HERE/endless_build.py" \
    -RenderOffscreen -unattended -nosplash -nosound -stdout -FullStdOutLogOutput
