#!/bin/sh
# Grows and exports the Riverlands tree models (riverlands_trees.py), one editor run per model
# so a model that runs out of memory only loses itself; each run is capped at 40 GB (without
# r.Nanite.Foliage the export bakes every needle cluster into the mesh and conifers need 40-55 GB).
# Usage: tools/riverlands_trees.sh [model ...]   (default: all)
HERE=$(cd "$(dirname "$0")" && pwd)
PROJECT="$HERE/../SporterlayWorld/SporterlayWorld.uproject"
UE_ROOT=${UE_ROOT:-$HOME/UnrealEngine}
MODELS=${*:-$(python3 -c "import ast,sys; t=open(sys.argv[1]).read(); s=t.index('MODELS = {'); print(' '.join(ast.literal_eval(t[s+9:t.index('}', s)+1])))" "$HERE/riverlands_trees.py")}
for m in $MODELS; do
    RIVERLANDS_TREES=$m systemd-run --user --scope -q -p MemoryMax=40G \
        "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PROJECT" -ExecCmds="py $HERE/riverlands_trees.py" \
        -RenderOffscreen -unattended -nosplash -nosound -stdout -FullStdOutLogOutput 2>&1 | grep -E "\[trees" \
        || echo "$m: editor run failed (out of memory?)"
done
