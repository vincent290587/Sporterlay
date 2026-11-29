"""Turns a Godot Transylvania export into data for tools/trans_build.py (numpy only):

    python3 tools/trans_prep.py [--seed 7] [--export DIR] [--out DIR]

Without --export it runs the Godot export first (godot --headless ... --world=transylvania
--export=DIR). Writes, under world/unreal/SporterlayWorld/Generated/transylvania-<seed>/:

- core landscape: 4033 x 4033 at 1 m (+-2016 m), Godot's 5 m heights cubic-upsampled with fine
  relief and crags on the ridge's flanks, the road carved in; the far land (the Carpathians) at
  5 m out to +-10 km, sunk under the core;
- paint layers with Riverlands' layer names, so trans_build.py reuses its Megascans ground and
  grass: Heath (dark dried grass, the open ground), Forest (litter under the trees, from the
  trees' own density), Grass (moss patches), Wet (mud by the black pools and in the misty
  hollows), Rock (steep), Scree (the crag's flanks), Dirt (the verge), Snow (the high tops);
- the road ribbon and grass clumps (riverlands_prep), trees.csv, rocks.csv, fires.csv, bats.csv
  in Unreal axes (X = x, Y = z, Z = y, cm), and the castle, fixtures and flames as mesh buffers
  (positions and normals swapped to Unreal axes, triangles reversed: the swap flips winding);
- landscape.json for the build.
"""

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import riverlands_prep as rp   # noqa: E402  (shared: grids, noise, road carving, ribbon, png)

REPO = Path(__file__).resolve().parents[3]
GODOT_PROJECT = REPO / "world" / "godot"
GENERATED = REPO / "world" / "unreal" / "SporterlayWorld" / "Generated"
CORE_N, CORE_STEP = rp.CORE_N, rp.CORE_STEP
FAR_N, FAR_STEP, FAR_SINK = rp.FAR_N, rp.FAR_STEP, rp.FAR_SINK
LAYERS = rp.LAYERS
MESHES = ["castle_stone", "castle_roof", "castle_glow", "fixtures", "flames"]


def run_export(seed, out):
    cmd = ["godot", "--headless", "--path", str(GODOT_PROJECT), "--",
           "--world=transylvania", f"--seed={seed}", f"--export={out}"]
    print("running", " ".join(cmd))
    subprocess.run(cmd, check=True)


def core_heights(ex, meta, far, xs):
    """Godot's 5 m heights inside its grid, the far land beyond, blended over 40 m."""
    half, step, n = meta["half"], meta["step"], meta["n"]
    inner = rp.cubic2d(rp.grid(ex / "heights.f32", n), -half, step, xs)
    outer = rp.cubic2d(far, -meta["far"], meta["far_step"], xs)
    edge = np.maximum(np.abs(xs)[None, :], np.abs(xs)[:, None])
    t = rp.smoothstep(half - 45.0, half - 5.0, edge)
    return inner * (1 - t) + outer * t


def tree_density(trees, xs, cell=5.0):
    """Trees per 5 m cell, blurred: where the canopy is."""
    n = int(round((xs[-1] - xs[0]) / cell)) + 1
    i = np.clip(((trees["x"] - xs[0]) / cell).astype(int), 0, n - 1)
    j = np.clip(((trees["z"] - xs[0]) / cell).astype(int), 0, n - 1)
    g = np.zeros((n, n))
    np.add.at(g, (j, i), 1.0)
    g = rp.gaussian(g, 1.5)
    return rp.bilinear(g, xs[0], cell, xs, xs)


def layers(xs, meta, h, road_dist, density, seed):
    gy, gx = np.gradient(h, CORE_STEP)
    ny = 1.0 / np.sqrt(1.0 + gx * gx + gy * gy)
    del gx, gy
    patch = rp.fbm(xs, xs, 40.0, 3, seed + 1000)
    big = rp.fbm(xs, xs, 160.0, 3, seed + 1010)
    hw = meta["road_half_width"]
    water, mist, snow_line, climb = meta["water"], meta["mist"], meta["snow_line"], meta["climb"]
    forest = rp.smoothstep(0.12, 0.5, density)
    moss = rp.smoothstep(0.1, 0.45, big) * (1 - forest) * 0.8
    mud = 1 - rp.smoothstep(water + 0.4, water + 3.5, h)
    hollow = (1 - rp.smoothstep(mist - 6.0, mist + 2.0, h)) * rp.smoothstep(0.0, 0.5, patch + 0.2) * 0.7
    wet = np.clip(np.maximum(mud, hollow), 0, 1)
    # the crag: the ridge's top third, broken rock on its flanks
    crag = rp.smoothstep(climb * 0.55, climb * 0.85, h) * (1 - rp.smoothstep(0.93, 0.99, ny))
    rock = np.clip(1 - rp.smoothstep(0.62, 0.8, ny) + 0.15 * patch * (1 - ny) * 4, 0, 1)
    scree = np.clip(crag * 0.8, 0, 1)
    dirt = 1 - rp.smoothstep(hw + 0.4, hw + 2.2 + 0.8 * patch, road_dist)
    snow = rp.smoothstep(snow_line - 60.0, snow_line + 20.0, h + 80.0 * patch) * rp.smoothstep(0.55, 0.72, ny)
    order = [("Grass", moss), ("Forest", forest), ("Wet", wet), ("Scree", scree), ("Rock", rock),
             ("Snow", snow), ("Dirt", dirt)]
    w = {"Heath": np.ones(h.shape)}
    for name, a in order:
        a = np.clip(a, 0, 1)
        for k in w:
            w[k] = w[k] * (1 - a)
        w[name] = a
    for name in LAYERS:
        w.setdefault(name, np.zeros(h.shape))
    return w


THUNDER_RATE = 44100
THUNDER_S = 9.0


def thunder(path, seed):
    """A thunderclap as a 16-bit mono WAV: a sharp crack of high noise, then a low rumble
    rolling in a few swells as the sound comes in from different parts of the bolt."""
    import wave
    rng = np.random.default_rng(seed)
    n = int(THUNDER_RATE * THUNDER_S)
    t = np.arange(n) / THUNDER_RATE

    def lowpass(x, cutoff):
        a = math.exp(-2 * math.pi * cutoff / THUNDER_RATE)
        y = np.empty_like(x)
        acc = 0.0
        for i in range(0, len(x), 4096):   # block-wise one-pole filter (numpy scan in chunks)
            blk = x[i:i + 4096]
            out_ = np.empty_like(blk)
            for k, v in enumerate(blk):
                acc = a * acc + (1 - a) * v
                out_[k] = acc
            y[i:i + 4096] = out_
        return y

    white = rng.standard_normal(n)
    brown = np.cumsum(rng.standard_normal(n))
    brown -= np.convolve(brown, np.ones(4001) / 4001, mode="same")   # take the drift out
    rumble = lowpass(lowpass(brown, 380.0), 260.0)
    for _ in range(3):   # little under ~45 Hz: speakers can't play it (one-pole high-pass, thrice)
        rumble -= lowpass(rumble, 50.0)
    rumble /= np.abs(rumble).max() + 1e-9
    rattle = lowpass(white, 700.0) - lowpass(white, 150.0)   # the mid crackle in a roll
    rattle /= np.abs(rattle).max() + 1e-9
    # swells: a few overlapping humps at random times, the first the loudest
    env = np.zeros(n)
    start = rng.uniform(0.05, 0.25)
    for k in range(rng.integers(3, 6)):
        at = start + k * rng.uniform(0.5, 1.6)
        width = rng.uniform(0.5, 1.4)
        env += (0.9 ** k) * np.exp(-0.5 * ((t - at) / width) ** 2) * (t > at - 2 * width)
    env *= np.exp(-t / rng.uniform(2.5, 3.5))
    env /= env.max()
    crack = lowpass(white, 2500.0) * np.exp(-np.maximum(t - start, 0) / 0.12) * (t >= start)
    crack /= np.abs(crack).max() + 1e-9
    x = 0.8 * rumble * env + 0.3 * rattle * env ** 1.5 + 0.35 * crack
    x *= np.minimum(1.0, (THUNDER_S - t) / 1.0)   # fade the tail
    x /= np.abs(x).max() + 1e-9
    pcm = (x * 0.9 * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(THUNDER_RATE)
        w.writeframes(pcm.tobytes())


def split_windows(out):
    """The lit windows by colour (warm, blood, dark) into three meshes, so each gets a plain
    glowing material: on the windows Unreal didn't keep the vertex colours. Run after
    to_unreal_mesh("castle_glow"). Returns {kind: triangle count}."""
    v = np.fromfile(out / "castle_glow_verts.f32", dtype="<f4").reshape(-1, 3)
    n = np.fromfile(out / "castle_glow_normals.f32", dtype="<f4").reshape(-1, 3)
    c = np.fromfile(out / "castle_glow_colors.u8", dtype=np.uint8).reshape(-1, 4).astype(int)
    t = np.fromfile(out / "castle_glow_tris.i32", dtype="<i4").reshape(-1, 3)
    first = c[t[:, 0]]
    kind = np.where(first[:, :3].max(1) < 40, "dark", np.where(first[:, 1] < 60, "blood", "warm"))
    counts = {}
    for k in ("warm", "blood", "dark"):
        tk = t[kind == k]
        used, inv = np.unique(tk.ravel(), return_inverse=True)
        v[used].astype("<f4").tofile(out / f"windows_{k}_verts.f32")
        n[used].astype("<f4").tofile(out / f"windows_{k}_normals.f32")
        inv.reshape(-1, 3).astype("<i4").tofile(out / f"windows_{k}_tris.i32")
        counts[k] = len(tk)
    return counts


def flame_texture(path, w=64, h=128):
    """An RGBA flame: a tongue tapering to a point, white-yellow at the core, orange to red at
    the edge, alpha the shape. Row 0 is the flame's base (Unreal UV v = 0 is the top row, and
    the exported quads have v = 0 at the base)."""
    u = (np.arange(w) + 0.5) / w
    v = (np.arange(h) + 0.5) / h
    uu, vv = np.meshgrid(u, v)
    # a teardrop: widest a quarter of the way up, rounded at the base, drawn to a point
    half = 0.47 * (1 - vv) ** 0.55 * np.clip(vv * 3.0 + 0.3, 0, 1) ** 0.5
    d = np.abs(uu - 0.5) / np.maximum(half, 1e-3)
    body = np.clip(1 - d * d, 0, 1) ** 0.9
    core = np.clip(1 - d * 1.6, 0, 1) ** 1.5 * (1 - vv) ** 0.6
    col = np.stack([np.ones_like(body), 0.3 + 0.62 * core, 0.05 + 0.6 * core ** 1.5], -1)
    rgba = np.concatenate([col * body[..., None], body[..., None]], -1)
    rgba_png(path, (np.clip(rgba, 0, 1) * 255).astype(np.uint8))


def rgba_png(path, a):
    """8-bit RGBA PNG (h x w x 4), without Pillow."""
    import struct
    import zlib
    h, w, _ = a.shape
    raw = b"".join(b"\x00" + a[y].tobytes() for y in range(h))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)))
        f.write(chunk(b"IDAT", zlib.compress(raw, 9)))
        f.write(chunk(b"IEND", b""))


def to_unreal_mesh(ex, out, name):
    """Godot mesh buffers -> Unreal axes (cm), winding reversed. Returns vertex/triangle counts."""
    v = np.fromfile(ex / f"{name}_verts.f32", dtype="<f4").reshape(-1, 3)
    n = np.fromfile(ex / f"{name}_normals.f32", dtype="<f4").reshape(-1, 3)
    t = np.fromfile(ex / f"{name}_tris.i32", dtype="<i4").reshape(-1, 3)
    (np.stack([v[:, 0], v[:, 2], v[:, 1]], 1) * 100.0).astype("<f4").tofile(out / f"{name}_verts.f32")
    np.stack([n[:, 0], n[:, 2], n[:, 1]], 1).astype("<f4").tofile(out / f"{name}_normals.f32")
    t[:, ::-1].astype("<i4").tofile(out / f"{name}_tris.i32")
    for suffix in ("_colors.u8", "_uvs.f32"):
        (out / f"{name}{suffix}").write_bytes((ex / f"{name}{suffix}").read_bytes())
    return len(v), len(t)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--export", type=Path, help="an existing Godot export (default: run it)")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()

    out = args.out or GENERATED / f"transylvania-{args.seed}"
    ex = args.export or out / "godot"
    if not args.export:
        run_export(args.seed, ex)
    meta = json.loads((ex / "meta.json").read_text())
    out.mkdir(parents=True, exist_ok=True)
    (out / "layers").mkdir(exist_ok=True)
    seed = meta["seed"]
    rp.SNOW = meta["snow_line"]   # far_layers' snow line

    far = rp.grid(ex / "far.f32", meta["far_n"])
    core_half = (CORE_N - 1) * CORE_STEP / 2.0
    xs = np.linspace(-core_half, core_half, CORE_N)
    print("core heights")
    h = core_heights(ex, meta, far, xs)
    road = np.loadtxt(ex / "road.csv", delimiter=",", skiprows=1)
    road_d = rp.bilinear(rp.grid(ex / "road_d.f32", meta["n"]), -meta["half"], meta["step"], xs, xs)
    keep = rp.smoothstep(6.0, 20.0, road_d)
    relief = rp.fbm(xs, xs, 24.0, 4, seed + 900) * 0.45 + rp.fbm(xs, xs, 6.0, 2, seed + 950) * 0.08
    h = h + (relief + rp.crags(xs, h, CORE_STEP, seed)) * keep
    print("road")
    h, road_dist = rp.carve_road(h, xs, road, meta["road_half_width"])

    print("far land")
    far_half = (FAR_N - 1) * FAR_STEP / 2.0
    fxs = np.linspace(-far_half, far_half, FAR_N)
    hf = rp.cubic2d(far, -meta["far"], meta["far_step"], fxs)
    hf += rp.crags(fxs, hf, FAR_STEP, seed)
    fedge = np.maximum(np.abs(fxs)[None, :], np.abs(fxs)[:, None])
    hf -= FAR_SINK * (1 - rp.smoothstep(core_half - 8.0, core_half - 1.0, fedge))
    (out / "far_layers").mkdir(exist_ok=True)
    fw8 = rp.to_u8_weights(rp.far_layers(fxs, hf, fedge, core_half, seed))
    # Riverlands' far land is meadow ("Grass"): bright green that reads as glowing under the night
    # ambient at the mountains' feet. Here it's the dark heath instead.
    fw8["Heath"] = (fw8["Heath"].astype(np.int32) + fw8["Grass"]).clip(0, 255).astype(np.uint8)
    fw8["Grass"] = np.zeros_like(fw8["Grass"])
    for name in LAYERS:
        rp.png(out / "far_layers" / f"{name}.png", fw8[name], 8)

    zmin = math.floor(min(h.min(), hf.min(), meta["water"]) - 5.0)
    zmax = math.ceil(max(h.max(), hf.max()) + 5.0)
    rp.png(out / "core_height.png", rp.to_u16(h, zmin, zmax), 16)
    rp.png(out / "far_height.png", rp.to_u16(hf, zmin, zmax), 16)

    print("trees")
    trees = np.genfromtxt(ex / "trees.csv", delimiter=",", names=True, dtype=None, encoding="utf-8")
    tz = rp.sample_core(h, xs, trees["x"], trees["z"])
    with open(out / "trees.csv", "w") as f:
        f.write("X,Y,Z,Species,Scale,Hue,Yaw\n")
        for t, z in zip(trees, tz):
            f.write(f"{t['x'] * 100:.0f},{t['z'] * 100:.0f},{z * 100:.0f},{t['species']},{t['scale_y']:.3f},0,"
                    f"{-math.degrees(t['yaw']):.0f}\n")

    print("paint layers")
    w = layers(xs, meta, h, road_dist, tree_density(trees, xs), seed)
    w8 = rp.to_u8_weights(w)
    for name in LAYERS:
        rp.png(out / "layers" / f"{name}.png", w8[name], 8)
    del w, w8

    with open(out / "road.csv", "w") as f:
        f.write("X,Y,Z,Bridge\n")
        for x, y, z, b in road:
            f.write(f"{x * 100:.1f},{z * 100:.1f},{y * 100:.1f},{int(b)}\n")
    rp.road_ribbon(out, road, meta["road_half_width"], h, xs)
    rp.grass_clumps(out, seed)

    # rocks: the CSV scale is the rock's height in m (the build sizes each mesh to it)
    rocks = np.genfromtxt(ex / "rocks.csv", delimiter=",", names=True)
    rz = rp.sample_core(h, xs, rocks["x"], rocks["z"])
    rng = np.random.default_rng(seed + 1400)
    with open(out / "rocks.csv", "w") as f:
        f.write("X,Y,Z,Species,Scale,Hue,Yaw\n")
        for r, z in zip(rocks, rz):
            v = rng.integers(0, 6)
            f.write(f"{r['x'] * 100:.0f},{r['z'] * 100:.0f},{z * 100:.0f},rock{v},{r['size'] * 0.55:.2f},0,{rng.uniform(0, 360):.0f}\n")
    fires = np.genfromtxt(ex / "fires.csv", delimiter=",", names=True)
    with open(out / "fires.csv", "w") as f:
        f.write("X,Y,Z,Kind\n")
        for r in fires:
            f.write(f"{r['x'] * 100:.1f},{r['z'] * 100:.1f},{r['y'] * 100:.1f},{int(r['kind'])}\n")
    bats = np.genfromtxt(ex / "bats.csv", delimiter=",", names=True)
    with open(out / "bats.csv", "w") as f:
        f.write("X,Y,Z,Scale,Radius,Speed,Height,Phase\n")
        for b in bats:
            f.write(f"{b['x'] * 100:.0f},{b['z'] * 100:.0f},{b['y'] * 100:.0f},{b['scale']:.3f},{b['radius'] * 100:.0f},"
                    f"{b['speed']:.4f},{b['height'] * 100:.0f},{b['phase']:.3f}\n")
    counts = {name: to_unreal_mesh(ex, out, name) for name in MESHES}
    windows = split_windows(out)
    flame_texture(out / "T_Flame.png")
    (out / "sounds").mkdir(exist_ok=True)
    for k in range(3):
        thunder(out / "sounds" / f"Thunder_{k}.wav", seed + 1500 + k)

    zscale = (zmax - zmin) / 512.0 * 100.0
    zloc = (zmin + zmax) / 2.0 * 100.0
    c, fw, rt, md = meta["castle_centre"], meta["castle_fwd"], meta["castle_right"], meta["moon_dir"]
    info = {
        "world": "transylvania", "seed": seed,
        "height_min_m": zmin, "height_max_m": zmax,
        "core": {"file": "core_height.png", "size": CORE_N, "step_m": CORE_STEP,
                 "location_cm": [-core_half * 100, -core_half * 100, zloc],
                 "scale": [CORE_STEP * 100, CORE_STEP * 100, zscale],
                 "sections_per_component": 2, "quads_per_section": 63},
        "far": {"file": "far_height.png", "size": FAR_N, "step_m": FAR_STEP,
                "location_cm": [-far_half * 100, -far_half * 100, zloc],
                "scale": [FAR_STEP * 100, FAR_STEP * 100, zscale],
                "sections_per_component": 2, "quads_per_section": 63},
        "layers": LAYERS, "far_layers_dir": "far_layers",
        "road": "road.csv", "road_mesh": ["road_verts.f32", "road_tris.i32", "road_uvs.f32"],
        "road_shoulder_m": rp.ROAD_SHOULDER,
        "grass_clumps": {k: [f"grass_{k}_verts.f32", f"grass_{k}_tris.i32", f"grass_{k}_uvs.f32"] for k in rp.GRASS_KINDS},
        "road_half_width_m": meta["road_half_width"], "road_length_m": meta["road_length"],
        "trees": "trees.csv", "tree_count": int(len(trees)), "rocks": "rocks.csv", "fires": "fires.csv", "bats": "bats.csv",
        "meshes": {k: {"verts": v, "tris": t} for k, (v, t) in counts.items()}, "windows": windows,
        "mist_z_cm": meta["mist"] * 100, "water_z_cm": meta["water"] * 100,
        "castle_centre_cm": [c[0] * 100, c[2] * 100, c[1] * 100],
        "castle_fwd": [fw[0], fw[2], fw[1]], "castle_right": [rt[0], rt[2], rt[1]],
        "castle_s_m": meta["castle_s"],
        "moon_dir_unreal": [md[0], md[2], md[1]],
        "thunder": [f"sounds/Thunder_{k}.wav" for k in range(3)], "flame_texture": "T_Flame.png",
    }
    (out / "landscape.json").write_text(json.dumps(info, indent=2))
    print(f"wrote {out}  (heights {zmin}..{zmax} m, {len(trees)} trees, {len(rocks)} rocks, {len(fires)} fires, "
          f"{len(bats)} bats, meshes {counts})")


if __name__ == "__main__":
    sys.exit(main())
