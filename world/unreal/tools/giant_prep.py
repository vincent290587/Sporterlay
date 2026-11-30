"""Turns a Godot Giant Wetland export into data for tools/giant_build.py (numpy only):

    python3 tools/giant_prep.py [--seed 7] [--export DIR] [--out DIR]

Without --export it runs the Godot export first (godot --headless ... --world=giant
--export=DIR). Writes, under world/unreal/SporterlayWorld/Generated/giant-<seed>/:

- core landscape: 4033 x 4033 at 1.5 m (+-3024 m, the whole boardwalk loop), Godot's 4 m
  `natural` heights cubic-upsampled with a little fine relief; the ground under the boardwalk
  lowered to 0.4 m under its deck (GiantLand.carve: only ever lowered); the far land (the
  mountain skirt) at ~6 m out to +-12 km, sunk under the core;
- paint layers with Riverlands' layer names, so giant_build.py reuses its Megascans ground
  and grass: Bed (under water), Wet (the shore band: tall wet grass), Grass (the islands),
  Forest (round the land trees), Heath (higher, drier ground), Rock (steep), Scree and Snow (the
  mountains), Dirt (under and beside the deck, where no grass may grow through it);
- the boardwalk (deck, fascia, railings and posts, piles down to the bed over water) as one
  mesh, material groups 0 planks, 1 beams; the water plane at GiantLand.WATER; the lily pads
  and their blooms baked into one mesh by material group; the swamp trees' root meshes;
- trees.csv, roots.csv, ferns.csv, reeds.csv in Unreal axes (X = x, Y = z, Z = y, cm), the
  Scale column in metres (the build sizes each model to it);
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
import riverlands_prep as rp   # noqa: E402  (shared: grids, noise, png, mesh output, grass clumps)

REPO = Path(__file__).resolve().parents[3]
GODOT_PROJECT = REPO / "world" / "godot"
GENERATED = REPO / "world" / "unreal" / "SporterlayWorld" / "Generated"
CORE_N, CORE_STEP = 4033, 1.5      # +-3024 m: the loop reaches ~2450 m from the centre
FAR_N, FAR_STEP = 4033, 5.95       # +-11998 m, inside Godot's far grid
FAR_SINK = 25.0
LAYERS = rp.LAYERS
CARVE_UNDER = 0.4                  # m the ground sits under the deck (GiantLand.carve)

# Godot's models at scale 1 (TreeGen, measured): height in m. Trees' Scale column is
# scale_y x this, the tree's height in m
TREE_HEIGHT_M = {"broadleaf": 9.5, "pine": 13.9, "swamp": 11.8, "snag": 6.7}
FERN_WIDTH_M = 1.55                # Meshes.fern: 1.55 m across, 0.45 m tall at scale 1
REED_HEIGHT_M = 1.86               # Meshes.reeds_leaning

# the boardwalk (GiantScenery._deck / _railings / _piers), Godot sizes in m
DECK_THICK = 0.16                  # the fascia board's depth under the deck's top
RAIL_Z, RAIL_W = 1.0, 0.12
POST_EVERY, POST_H, POST_W = 4, 1.08, 0.14
PILE_EVERY, PILE_W, PILE_D = 8, 0.38, 0.58
STRINGER_W, STRINGER_H = 0.22, 0.3


def run_export(seed, out):
    cmd = ["godot", "--headless", "--path", str(GODOT_PROJECT), "--",
           "--world=giant", f"--seed={seed}", f"--export={out}"]
    print("running", " ".join(cmd))
    subprocess.run(cmd, check=True)


def set_core_step():
    # riverlands_prep's helpers read these at call time: the core's grid step (sample_core),
    # and the crags' noise lattice, which has to reach past the far land's +-12 km
    rp.CORE_STEP = CORE_STEP
    rp.WORLD0 = -12500.0


def carve_deck(h, xs, road, meta):
    """GiantLand.carve at the core's resolution: where the ground near the deck is above it,
    it's lowered to CARVE_UNDER under the deck out to carve_full and blended back by
    carve_reach; never raised. Returns the heights and the distance to the road line."""
    full, reach = meta["carve_full"], meta["carve_reach"]
    r = int(math.ceil(reach / CORE_STEP)) + 1
    x0 = xs[0]
    best_d = np.full(h.shape, 1e9)
    best_h = np.zeros(h.shape)
    seg = np.roll(road, -1, axis=0) - road
    for p, s in zip(road, seg):
        for k in range(2):   # 1 m apart, so the stamps overlap without gaps
            x, y, z = p[:3] + s[:3] * (k / 2.0)
            ci, cj = int(round((x - x0) / CORE_STEP)), int(round((z - x0) / CORE_STEP))
            i0, i1 = max(ci - r, 0), min(ci + r + 1, h.shape[1])
            j0, j1 = max(cj - r, 0), min(cj + r + 1, h.shape[0])
            dx = xs[i0:i1][None, :] - x
            dz = xs[j0:j1][:, None] - z
            d = np.sqrt(dx * dx + dz * dz)
            win = best_d[j0:j1, i0:i1]
            closer = d < win
            win[closer] = d[closer]
            best_h[j0:j1, i0:i1][closer] = y
    t = rp.smoothstep(full, reach, best_d)
    target = (best_h - CARVE_UNDER) * (1 - t) + h * t
    return np.where(best_d < reach, np.minimum(h, target), h), best_d


def tree_density(x, z, xs, cell=6.0, sigma=2.5):
    """Land trees per cell, blurred: where the forest floor goes."""
    n = int(round((xs[-1] - xs[0]) / cell)) + 1
    i = np.clip(((x - xs[0]) / cell).astype(int), 0, n - 1)
    j = np.clip(((z - xs[0]) / cell).astype(int), 0, n - 1)
    g = np.zeros((n, n))
    np.add.at(g, (j, i), 1.0)
    g = rp.gaussian(g, sigma)
    return rp.bilinear(g, xs[0], cell, xs, xs)


def layers(xs, meta, h, road_d, density, seed):
    gy, gx = np.gradient(h, CORE_STEP)
    ny = 1.0 / np.sqrt(1.0 + gx * gx + gy * gy)
    del gx, gy
    patch = rp.fbm(xs, xs, 40.0, 3, seed + 1000)
    water, hw = meta["water"], meta["road_half_width"]
    bed = 1 - rp.smoothstep(water - 0.9, water - 0.3, h + 0.3 * patch)
    wet = 1 - rp.smoothstep(water + 0.8, water + 1.8, h + 0.4 * patch)
    forest = rp.smoothstep(0.02, 0.12, density) * rp.smoothstep(water + 1.2, water + 2.5, h)
    heath = rp.smoothstep(22.0, 45.0, h + 12.0 * patch)
    rock = np.clip(1 - rp.smoothstep(0.66, 0.8, ny), 0, 1)
    scree = rp.smoothstep(120.0, 260.0, h) * (1 - rp.smoothstep(0.85, 0.97, ny))
    snow = rp.smoothstep(300.0, 380.0, h + 40.0 * patch) * rp.smoothstep(0.55, 0.72, ny)
    # under the deck and a little beside it: no grass through the boards
    dirt = 1 - rp.smoothstep(hw + 0.8, hw + 2.0, road_d)
    order = [("Forest", forest), ("Heath", heath), ("Wet", wet), ("Bed", bed), ("Scree", scree),
             ("Rock", rock), ("Snow", snow), ("Dirt", dirt)]
    w = {"Grass": np.ones(h.shape)}
    for name, a in order:
        a = np.clip(a, 0, 1)
        for k in w:
            w[k] = w[k] * (1 - a)
        w[name] = a
    for name in LAYERS:
        w.setdefault(name, np.zeros(h.shape))
    return w


def far_layers(fxs, hf, water, seed):
    """The far land: green below the rock, rock and scree on the mountains, snow on top."""
    gy, gx = np.gradient(hf, FAR_STEP)
    ny = 1.0 / np.sqrt(1.0 + gx * gx + gy * gy)
    patch = rp.fbm(fxs, fxs, 300.0, 3, seed + 1100)
    w = {"Grass": np.ones(hf.shape)}
    order = [("Forest", rp.smoothstep(40.0, 90.0, hf + 30.0 * patch) * (1 - rp.smoothstep(160.0, 240.0, hf))),
             ("Bed", 1 - rp.smoothstep(water - 0.9, water - 0.3, hf)),
             ("Scree", rp.smoothstep(150.0, 280.0, hf + 60.0 * patch)),
             ("Rock", np.clip(1 - rp.smoothstep(0.62, 0.8, ny), 0, 1)),
             ("Snow", rp.smoothstep(300.0, 380.0, hf + 60.0 * patch) * rp.smoothstep(0.5, 0.7, ny))]
    for name, a in order:
        a = np.clip(a, 0, 1)
        for k in w:
            w[k] = w[k] * (1 - a)
        w[name] = a
    for name in LAYERS:
        w.setdefault(name, np.zeros(hf.shape))
    return w


def _frames(road):
    """Per road point (Unreal axes, m): position, the unit step to the next point, right, up."""
    P = np.stack([road[:, 0], road[:, 2], road[:, 1]], 1)
    d = np.roll(P, -1, axis=0) - P
    along = d / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-6)
    up = np.array([0.0, 0.0, 1.0])
    right = np.cross(up, along)
    right /= np.maximum(np.linalg.norm(right, axis=1, keepdims=True), 1e-6)
    vup = np.cross(along, right)
    return P, d, along, right, vup


def boardwalk(out, road, h, xs, meta):
    """The deck (its top on the road line), a fascia board down each side, stringers under it,
    railings at 1 m with a post every POST_EVERY points, and a pile pair every PILE_EVERY points
    down to the bed (over water) or into the ground. Group 0 the planks, 1 the beams."""
    hw = meta["road_half_width"]
    n = len(road)
    P, d, along, right, vup = _frames(road)
    up = np.array([0.0, 0.0, 1.0])
    mesh = rp.MeshOut()
    ground = lambda q: float(rp.sample_core(h, xs, np.array([q[0]]), np.array([q[1]]))[0])
    water = meta["water"]
    piles = 0
    for m in range(n):
        a, b = P[m], P[(m + 1) % n]
        mid = (a + b) / 2
        half_len = np.linalg.norm(d[m]) / 2 + 0.02   # a hair of overlap: no cracks at the joints
        al, rt, vu = along[m], right[m], vup[m]
        flat = np.cross(rt, up)
        mesh.box(mid + vu * (-0.06), al, rt, vu, half_len, hw, 0.06, 0)
        for sgn in (-1.0, 1.0):
            side = rt * sgn
            mesh.box(mid + side * (hw + 0.02) + vu * (-DECK_THICK / 2), al, rt, vu, half_len, 0.025, DECK_THICK / 2, 1)
            mesh.box(mid + side * (hw - 0.5) + vu * (-0.12 - STRINGER_H / 2), al, rt, vu, half_len,
                     STRINGER_W / 2, STRINGER_H / 2, 1)
            mesh.box(mid + side * (hw + 0.05) + vu * RAIL_Z, al, rt, vu, half_len, RAIL_W / 2, RAIL_W / 2, 1)
            mesh.box(mid + side * (hw + 0.05) + vu * (RAIL_Z * 0.5), al, rt, vu, half_len, 0.04, 0.05, 1)
            if m % POST_EVERY == 0:
                mesh.box(a + side * (hw + 0.05) + up * (POST_H / 2), flat, rt, up, POST_W / 2, POST_W / 2, POST_H / 2, 1)
            if m % PILE_EVERY == 0:
                q = a + side * (hw + 0.15)
                foot = max(ground(q), water if ground(q) >= water else ground(q)) - 0.4
                top = a[2] - 0.35
                if foot < top - 0.05:
                    mesh.box(np.array([q[0], q[1], (top + foot) / 2]), flat, rt, up, PILE_W / 2, PILE_D / 2,
                             (top - foot) / 2, 1)
                    piles += 1
        # a cross beam under the deck between the piles
        if m % PILE_EVERY == 0:
            mesh.box(a + vu * (-0.12 - STRINGER_H - 0.1), flat, rt, up, 0.12, hw + 0.15, 0.1, 1)
    nv, nt = mesh.write(out, "boardwalk")
    print(f"boardwalk: {n} steps, {piles} piles, {nt} triangles")
    return nv, nt


def water_plane(out, z_m, half_m, cells=96):
    """A flat grid at z (Unreal cm): many quads, so per-vertex fog and lighting stay right."""
    g = np.linspace(-half_m, half_m, cells + 1) * 100.0
    X, Y = np.meshgrid(g, g)
    v = np.stack([X.ravel(), Y.ravel(), np.full(X.size, z_m * 100.0)], 1).astype("<f4")
    k = np.arange(cells * cells)
    i, j = k % cells, k // cells
    a = j * (cells + 1) + i
    b, c, e = a + 1, a + cells + 2, a + cells + 1
    # Unreal's front face: for an upward normal the edges' cross product points down
    t = np.concatenate([np.stack([a, e, c], 1), np.stack([a, c, b], 1)]).astype("<i4")
    v.tofile(out / "water_verts.f32")
    t.tofile(out / "water_tris.i32")
    return len(t)


def lily_pads(out, pads, blooms, seed):
    """Every pad as a notched disc (18 rim points round a centre, radius width/2) and each
    bloom as five petals round a heart, baked into one mesh in Unreal axes with material
    groups: 0 darker pads, 1 lighter pads, 2 blooms (vertex colours came out black in Unreal)."""
    rng = np.random.default_rng(seed + 3100)
    verts, tris, groups = [], [], []
    base = 0
    segs = 18
    for p in pads:
        x, y, z, width, yaw = p["x"], p["y"], p["z"], p["width"], p["yaw"]
        r = width / 2
        notch = rng.uniform(0.28, 0.44)
        ang = yaw + notch + np.linspace(0, 1, segs) * (2 * math.pi - 2 * notch)
        rr = r * rng.uniform(0.94, 1.05, segs)
        lift = rng.uniform(0.0, 0.025, segs) * width
        ring = np.stack([x + np.cos(ang) * rr, z + np.sin(ang) * rr, y + lift], 1)
        verts.append(np.vstack([[[x, z, y + 0.012 * width]], ring]))
        k = np.arange(segs - 1)
        tris.append(np.stack([np.full(segs - 1, base), base + 2 + k, base + 1 + k], 1))
        groups.append(np.full(segs - 1, 1 if p["g"] > 0.51 else 0))
        base += segs + 1
    for b in blooms:
        x, y, z, s = b["x"], b["y"], b["z"], b["width"]
        fa = b["yaw"] + np.arange(10) * (2 * math.pi / 10)
        fr = np.where(np.arange(10) % 2 == 0, 0.55, 0.24) * s
        fl = np.stack([x + np.cos(fa) * fr, z + np.sin(fa) * fr, y + (0.11 + rng.uniform(0, 0.03, 10)) * 0.7], 1)
        verts.append(np.vstack([[[x, z, y + 0.10 * 0.7]], fl]))
        k = np.arange(10)
        tris.append(np.stack([np.full(10, base), base + 1 + (k + 1) % 10, base + 1 + k], 1))
        groups.append(np.full(10, 2))
        base += 11
    v = (np.vstack(verts) * 100.0).astype("<f4")
    np.tile(np.array([0.0, 0.0, 1.0], "<f4"), (len(v), 1)).tofile(out / "pads_normals.f32")
    v.tofile(out / "pads_verts.f32")
    np.vstack(tris).astype("<i4").tofile(out / "pads_tris.i32")
    np.concatenate(groups).astype("<i4").tofile(out / "pads_groups.i32")
    np.zeros((len(v), 2), "<f4").tofile(out / "pads_uvs.f32")
    return len(v), sum(len(t) for t in tris)


def roots(ex, out, count):
    """The root meshes in Unreal axes, and how far each reaches below its pivot (m, unit trunk)."""
    low = {}
    for k in range(count):
        name = f"roots_{k}"
        if not (ex / f"{name}_verts.f32").exists():
            break
        v = np.fromfile(ex / f"{name}_verts.f32", dtype="<f4").reshape(-1, 3)
        low[k] = float(v[:, 1].min())
        mesh_size = (v.max(0) - v.min(0))
        print(f"{name}: {len(v)} verts, {mesh_size[0]:.1f} x {mesh_size[2]:.1f} x {mesh_size[1]:.1f}, lowest {low[k]:.2f}")
        # the CSV's ground is the mesh's lowest point (TreeField); the build scales it uniformly by the trunk
        import trans_prep   # noqa: E402  (to_unreal_mesh)
        trans_prep.to_unreal_mesh(ex, out, name)
    return low


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--export", type=Path, help="an existing Godot export (default: run it)")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()

    out = args.out or GENERATED / f"giant-{args.seed}"
    ex = args.export or out / "godot"
    if not args.export:
        run_export(args.seed, ex)
    meta = json.loads((ex / "meta.json").read_text())
    out.mkdir(parents=True, exist_ok=True)
    (out / "layers").mkdir(exist_ok=True)
    (out / "far_layers").mkdir(exist_ok=True)
    seed = meta["seed"]
    water = meta["water"]
    set_core_step()

    core_half = (CORE_N - 1) * CORE_STEP / 2.0
    xs = np.linspace(-core_half, core_half, CORE_N)
    print("core heights")
    h = rp.cubic2d(rp.grid(ex / "heights.f32", meta["n"]), -meta["half"], meta["step"], xs)
    road = np.loadtxt(ex / "road.csv", delimiter=",", skiprows=1)
    h, road_d = carve_deck(h, xs, road, meta)
    keep = rp.smoothstep(meta["carve_reach"], meta["carve_reach"] + 10.0, road_d)
    relief = rp.fbm(xs, xs, 24.0, 4, seed + 900) * 0.35 + rp.fbm(xs, xs, 6.0, 2, seed + 950) * 0.06
    h = h + relief * keep

    print("far land")
    far_half = (FAR_N - 1) * FAR_STEP / 2.0
    fxs = np.linspace(-far_half, far_half, FAR_N)
    hf = rp.cubic2d(rp.grid(ex / "far.f32", meta["far_n"]), -meta["far"], meta["far_step"], fxs)
    hf += rp.crags(fxs, hf, FAR_STEP, seed)
    fedge = np.maximum(np.abs(fxs)[None, :], np.abs(fxs)[:, None])
    hf -= FAR_SINK * (1 - rp.smoothstep(core_half - 8.0, core_half - 1.0, fedge))
    fw8 = rp.to_u8_weights(far_layers(fxs, hf, water, seed))
    for name in LAYERS:
        rp.png(out / "far_layers" / f"{name}.png", fw8[name], 8)
    del fw8

    zmin = math.floor(min(h.min(), hf.min(), water) - 5.0)
    zmax = math.ceil(max(h.max(), hf.max()) + 5.0)
    rp.png(out / "core_height.png", rp.to_u16(h, zmin, zmax), 16)
    rp.png(out / "far_height.png", rp.to_u16(hf, zmin, zmax), 16)

    print("trees")
    trees = np.genfromtxt(ex / "trees.csv", delimiter=",", names=True, dtype=None, encoding="utf-8")
    tz = rp.sample_core(h, xs, trees["x"], trees["z"])
    with open(out / "trees.csv", "w") as f:
        f.write("X,Y,Z,Species,Scale,Hue,Yaw\n")
        for t, z in zip(trees, tz):
            height = t["scale_y"] * TREE_HEIGHT_M[t["species"]]
            f.write(f"{t['x'] * 100:.0f},{t['z'] * 100:.0f},{z * 100:.0f},{t['species']},{height:.2f},0,"
                    f"{-math.degrees(t['yaw']):.0f}\n")
    land = trees["species"] != "swamp"
    land &= trees["species"] != "snag"

    print("paint layers")
    w = layers(xs, meta, h, road_d, tree_density(trees["x"][land], trees["z"][land], xs), seed)
    w8 = rp.to_u8_weights(w)
    for name in LAYERS:
        rp.png(out / "layers" / f"{name}.png", w8[name], 8)
    del w, w8

    with open(out / "road.csv", "w") as f:
        f.write("X,Y,Z,Bridge\n")
        for x, y, z, wet in road:
            f.write(f"{x * 100:.1f},{z * 100:.1f},{y * 100:.1f},{int(wet)}\n")
    deck = boardwalk(out, road, h, xs, meta)
    rp.grass_clumps(out, seed)
    water_tris = water_plane(out, water, far_half)

    print("roots, ferns, reeds, lily pads")
    low = roots(ex, out, 3)
    rts = np.genfromtxt(ex / "roots.csv", delimiter=",", names=True)
    with open(out / "roots.csv", "w") as f:
        f.write("X,Y,Z,Species,Scale,Hue,Yaw\n")
        for r in rts:
            v = int(r["variant"])
            if v not in low:
                continue
            # the build scales the mesh uniformly by the trunk radius (Scale): its lowest point there
            f.write(f"{r['x'] * 100:.0f},{r['z'] * 100:.0f},{(r['y'] + low[v] * r['scale']) * 100:.0f},root{v},"
                    f"{r['scale']:.3f},0,{-math.degrees(r['yaw']):.0f}\n")
    ferns = np.genfromtxt(ex / "ferns.csv", delimiter=",", names=True)
    fz = rp.sample_core(h, xs, ferns["x"], ferns["z"])
    rng = np.random.default_rng(seed + 3200)
    with open(out / "ferns.csv", "w") as f:
        f.write("X,Y,Z,Species,Scale,Hue,Yaw\n")
        for fe, z in zip(ferns, fz):
            # Scale: the fern's width in m (the build stretches the model to it)
            f.write(f"{fe['x'] * 100:.0f},{fe['z'] * 100:.0f},{min(z, fe['y']) * 100:.0f},fern{rng.integers(0, 2)},"
                    f"{fe['scale'] * FERN_WIDTH_M:.2f},0,{-math.degrees(fe['yaw']):.0f}\n")
    reeds = np.genfromtxt(ex / "reeds.csv", delimiter=",", names=True)
    rz = rp.sample_core(h, xs, reeds["x"], reeds["z"])
    with open(out / "reeds.csv", "w") as f:
        f.write("X,Y,Z,Species,Scale,Hue,Yaw\n")
        for re_, z in zip(reeds, rz):
            # Scale: height in m, standing on the bed or bank
            f.write(f"{re_['x'] * 100:.0f},{re_['z'] * 100:.0f},{z * 100:.0f},reed{rng.integers(0, 2)},"
                    f"{re_['scale_y'] * REED_HEIGHT_M:.2f},0,{-math.degrees(re_['yaw']):.0f}\n")
    pads = np.genfromtxt(ex / "pads.csv", delimiter=",", names=True)
    blooms = np.genfromtxt(ex / "blooms.csv", delimiter=",", names=True, ndmin=1)
    pad_counts = lily_pads(out, pads, blooms, seed)

    zscale = (zmax - zmin) / 512.0 * 100.0
    zloc = (zmin + zmax) / 2.0 * 100.0
    sd = meta["sun_dir"]
    info = {
        "world": "giant", "seed": seed,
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
        "road": "road.csv", "road_half_width_m": meta["road_half_width"], "road_length_m": meta["road_length"],
        "grass_clumps": {k: [f"grass_{k}_verts.f32", f"grass_{k}_tris.i32", f"grass_{k}_uvs.f32"] for k in rp.GRASS_KINDS},
        "boardwalk": "boardwalk", "water_verts": "water_verts.f32", "water_tris": "water_tris.i32",
        "water_z_cm": water * 100, "pads": "pads",
        "trees": "trees.csv", "roots": "roots.csv", "root_meshes": [f"roots_{k}" for k in sorted(low)],
        "ferns": "ferns.csv", "reeds": "reeds.csv",
        "sun_dir_unreal": [sd[0], sd[2], sd[1]],
        "sky_top": meta["sky_top"], "sky_horizon": meta["sky_horizon"],
    }
    (out / "landscape.json").write_text(json.dumps(info, indent=2))
    print(f"wrote {out}  (heights {zmin}..{zmax} m, {len(trees)} trees, {len(rts)} roots, {len(ferns)} ferns, "
          f"{len(reeds)} reeds, boardwalk {deck[1]} tris, water {water_tris} tris, pads {pad_counts})")


if __name__ == "__main__":
    sys.exit(main())
