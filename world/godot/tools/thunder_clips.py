"""Writes Transylvania's six thunder clips (near to far) as Ogg Vorbis for Godot's storm
(TransStorm), from the same physical model and seeds as the Unreal version
(world/unreal/tools/trans_prep.thunder_samples):

    python world/godot/tools/thunder_clips.py

Needs numpy and soundfile (pip install soundfile: it bundles libsndfile with Vorbis). The clips
are committed (assets/sounds/thunder_<k>.ogg), so only rerun it after changing the model.
"""

import sys
from pathlib import Path

import soundfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "unreal" / "tools"))
import trans_prep as tp   # noqa: E402

OUT = HERE.parent / "assets" / "sounds"
QUALITY = 0.45   # Vorbis quality 0..1: the rumble is mostly low, this keeps the cracks


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for k, km in enumerate(tp.THUNDER_KM):
        x = tp.thunder_samples(tp.THUNDER_SEED + k, km) * 0.92
        path = OUT / f"thunder_{k}.ogg"
        soundfile.write(path, x.T, tp.THUNDER_RATE, format="OGG", subtype="VORBIS",
                        compression_level=1.0 - QUALITY)
        print(f"{path.name}: {km} km, {path.stat().st_size / 1e3:.0f} kB")


if __name__ == "__main__":
    main()
