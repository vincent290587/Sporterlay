#!/usr/bin/env python3
"""Turns a Godot Riverlands export into what Unreal imports.

    python3 world/unreal/tools/riverlands_prep.py --seed 7          # runs the Godot export too
    python3 world/unreal/tools/riverlands_prep.py --export DIR      # from an existing export

The land is generated once, by the Godot world (`--export=DIR`, see
world/godot/docs/riverlands-generation.md); this only resamples it for Unreal:

- core landscape: 4033 x 4033 vertices at 1 m (+-2016 m), the 5 m Godot heights upsampled
  (Catmull-Rom) plus a little fine relief, the road carved again at 1 m; outside the
  basin (past +-1800 m) it's Godot's base land (the mountains);
- far landscape: 4033 x 4033 at 5 m (+-10080 m) for the horizon, sunk under the core;
- paint layers (8-bit weights that sum to 255): Grass, Forest, Heath, Wet, Rock, Scree,
  Dirt, Snow for the core; Grass, Forest, Rock, Snow for the far land;
- road (centre line and a ribbon mesh with shoulders), trees, water and stylized grass
  clump meshes in Unreal coordinates.

Coordinates: Godot (x, y up, z) -> Unreal (X = x, Y = z, Z = y), metres -> cm. Godot's
x, z, y is a left-handed triple like Unreal's X, Y, Z, so nothing is mirrored. A heightmap
row is Y, a column X, both from the negative end.

Output: world/unreal/SporterlayWorld/Generated/riverlands-<seed>/ (git-ignored), with
landscape.json describing sizes, scales and locations for the Unreal build script.
Needs only numpy.
"""

import argparse
import json
import math
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
GODOT_PROJECT = REPO / "world" / "godot"
GENERATED = REPO / "world" / "unreal" / "SporterlayWorld" / "Generated"

CORE_N = 4033          # vertices: 32 x 32 components of 2 x 2 sections of 63 quads (Unreal's table)
CORE_STEP = 1.0        # m
FAR_N = 4033
FAR_STEP = 5.0
FAR_SINK = 25.0        # m the far landscape drops under the core, so the core is what you see
LAYERS = ["Grass", "Forest", "Heath", "Wet", "Rock", "Scree", "Dirt", "Snow", "Bed"]   # Bed: river and lake beds
ROAD_SURFACE = 0.08    # m the ground sits under the road surface
SNOW = 600.0
AUTUMN_PALETTES = ("green", "yellow", "orange", "red")   # Godot's broadleaf palettes, in hue order
AUTUMN_SHARES = (0.10, 0.40, 0.25, 0.25)                  # of the broadleaves, in that order


# --- small helpers ------------------------------------------------------------

def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def png(path, a, bits):
    """Grayscale PNG, 8 or 16 bits, without Pillow."""
    h, w = a.shape
    if bits == 16:
        rows = a.astype(">u2").tobytes()
        stride = w * 2
    else:
        rows = a.astype(np.uint8).tobytes()
        stride = w
    raw = b"".join(b"\x00" + rows[y * stride:(y + 1) * stride] for y in range(h))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, bits, 0, 0, 0, 0)))
        f.write(chunk(b"IDAT", zlib.compress(raw, 6)))
        f.write(chunk(b"IEND", b""))


def grid(path, n):
    return np.fromfile(path, dtype="<f4").reshape(n, n).astype(np.float64)


def bilinear(a, x0, step, xs, ys, points=False):
    """Sample grid `a` (origin x0, spacing step, square). By default xs (cols) and ys (rows)
    are the axes of a full grid; with points=True they're paired coordinates."""
    n = a.shape[0]
    fx = np.clip((xs - x0) / step, 0.0, n - 1.001)
    fy = np.clip((ys - x0) / step, 0.0, n - 1.001)
    i, j = fx.astype(int), fy.astype(int)
    tx, ty = fx - i, fy - j
    if not points:   # separable: a full grid
        i, j, tx, ty = i[None, :], j[:, None], tx[None, :], ty[:, None]
    return ((a[j, i] * (1 - tx) + a[j, i + 1] * tx) * (1 - ty)
            + (a[j + 1, i] * (1 - tx) + a[j + 1, i + 1] * tx) * ty)


def cubic_weights(t):
    """Catmull-Rom weights for the 4 samples around t (0..1)."""
    t2, t3 = t * t, t * t * t
    return np.stack([-0.5 * t3 + t2 - 0.5 * t,
                     1.5 * t3 - 2.5 * t2 + 1.0,
                     -1.5 * t3 + 2.0 * t2 + 0.5 * t,
                     0.5 * t3 - 0.5 * t2])


def cubic_axis(a, x0, step, xs, axis):
    """Resample `a` along one axis at coordinates xs (Catmull-Rom, clamped at the ends)."""
    n = a.shape[axis]
    f = np.clip((xs - x0) / step, 0.0, n - 1.0)
    i = np.minimum(f.astype(int), n - 2)
    w = cubic_weights(f - i)
    out = 0.0
    for k in range(4):
        idx = np.clip(i + k - 1, 0, n - 1)
        part = np.take(a, idx, axis=axis)
        wk = w[k][:, None] if axis == 0 else w[k][None, :]
        out = out + part * wk
    return out


def cubic2d(a, x0, step, xs):
    """Catmull-Rom resample of a square grid onto the full grid xs x xs."""
    return cubic_axis(cubic_axis(a, x0, step, xs, 1), x0, step, xs, 0)


def value_noise(xs, ys, cell, seed):
    """Smooth value noise on a full grid (xs cols, ys rows), -1..1."""
    rng = np.random.default_rng(seed)
    gx = int(math.ceil((xs[-1] - xs[0]) / cell)) + 3
    gy = int(math.ceil((ys[-1] - ys[0]) / cell)) + 3
    lattice = rng.uniform(-1.0, 1.0, (gy, gx))
    return bilinear_smooth(lattice, xs, ys, xs[0] - cell, ys[0] - cell, cell)


def bilinear_smooth(lat, xs, ys, ox, oy, cell):
    fx = (xs - ox) / cell
    fy = (ys - oy) / cell
    i, j = fx.astype(int), fy.astype(int)
    tx, ty = fx - i, fy - j
    tx = tx * tx * (3 - 2 * tx)
    ty = ty * ty * (3 - 2 * ty)
    i, j, tx, ty = i[None, :], j[:, None], tx[None, :], ty[:, None]
    return ((lat[j, i] * (1 - tx) + lat[j, i + 1] * tx) * (1 - ty)
            + (lat[j + 1, i] * (1 - tx) + lat[j + 1, i + 1] * tx) * ty)


def fbm(xs, ys, cell, octaves, seed):
    out, amp, total = 0.0, 1.0, 0.0
    for o in range(octaves):
        out = out + amp * value_noise(xs, ys, cell / (2 ** o), seed + o)
        total += amp
        amp *= 0.5
    return out / total


WORLD0 = -10500.0       # lattice origin for noise that must match between the core and far grids
CRAG_M = 38.0           # height of the ridged detail on full mountain ground
CRAG_CELLS = (360.0, 170.0, 80.0, 38.0, 18.0)


def world_noise(xs, cell, seed):
    """value_noise on a lattice anchored at WORLD0, so two grids get the same field."""
    rng = np.random.default_rng(seed)
    g = int(math.ceil(2 * -WORLD0 / cell)) + 3
    return bilinear_smooth(rng.uniform(-1.0, 1.0, (g, g)), xs, xs, WORLD0, WORLD0, cell)


def crags(xs, h, step, seed):
    """Ridged detail for mountain ground: Godot's base land is a 20 m grid, so from the road
    the ranges were smooth clay with no crests or gullies under 20 m. Sharp crests and
    V-shaped gullies (1 - |noise|, squared), weighted by slope and height so valley floors,
    meadows and the road stay as they are."""
    gy, gx = np.gradient(h, step)
    slope = np.sqrt(gx * gx + gy * gy)
    mask = np.maximum(smoothstep(0.2, 0.65, slope), smoothstep(250.0, 550.0, h)) * smoothstep(60.0, 180.0, h)
    del gx, gy, slope
    out, amp, total = np.zeros(h.shape), 1.0, 0.0
    for k, cell in enumerate(CRAG_CELLS):
        r = 1.0 - np.abs(world_noise(xs, cell, seed + 1500 + k))
        out += amp * (r * r - 0.45)   # ~zero mean, so the land keeps its height overall
        total += amp
        amp *= 0.55
    return out / total * CRAG_M * mask


def to_u16(h, zmin, zmax):
    return np.clip(np.round((h - zmin) / (zmax - zmin) * 65535.0), 0, 65535).astype(np.uint16)


# --- steps --------------------------------------------------------------------

def run_export(seed, out):
    cmd = ["godot", "--headless", "--path", str(GODOT_PROJECT), "--",
           "--world=riverlands", f"--seed={seed}", f"--export={out}"]
    print("running", " ".join(cmd))
    subprocess.run(cmd, check=True)


def gaussian(a, sigma):
    """Separable Gaussian blur in cells, edges clamped."""
    r = int(math.ceil(3 * sigma))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    p = np.pad(a, r, mode="edge")
    p = sum(k[i] * p[:, i:i + a.shape[1]] for i in range(2 * r + 1))
    return sum(k[i] * p[i:i + a.shape[0], :] for i in range(2 * r + 1))


def soften(h5, water):
    """Godot cuts river beds and banks per 5 m cell, which at 1 m shows as square steps.
    A light blur rounds them; beds are then pushed back under their water."""
    out = gaussian(h5, 0.8)
    wet = ~np.isnan(water)
    out[wet] = np.minimum(out[wet], water[wet] - 0.5)
    return out


def core_heights(ex, meta, far, xs):
    """1 m heights over the core: Godot's 5 m heights inside the basin, base land outside."""
    half, step, n = meta["half"], meta["step"], meta["n"]
    h5 = soften(grid(ex / "heights.f32", n), grid(ex / "water.f32", n))
    inner = cubic2d(h5, -half, step, xs)
    outer = cubic2d(far, -meta["far"], meta["far_step"], xs)
    edge = np.maximum(np.abs(xs)[None, :], np.abs(xs)[:, None])
    t = smoothstep(half - 30.0, half, edge)   # Godot's heights already fade to the base land here
    return inner * (1 - t) + outer * t


def add_relief(h, xs, dw, road_d, seed):
    """Fine relief under 5 m that the Godot grid can't hold, kept off the road and the water."""
    keep = smoothstep(6.0, 20.0, road_d) * smoothstep(4.0, 16.0, dw)
    relief = fbm(xs, xs, 24.0, 4, seed + 900) * 0.45 + fbm(xs, xs, 6.0, 2, seed + 950) * 0.08
    return h + (relief + crags(xs, h, CORE_STEP, seed)) * keep


def carve_road(h, xs, road, half_width):
    """Lays the ground just under the road surface at 1 m, blending back by 7 m out.
    Bridges are skipped, so rivers stay open under them. The distance returned counts bridges
    too: it's what keeps grass (and the verge) off the road, and the banks under a bridge deck
    grew tall wet grass straight through it."""
    reach = half_width + 7.0
    r = int(math.ceil(reach / CORE_STEP)) + 1
    x0 = xs[0]
    best_d = np.full(h.shape, 1e9)
    any_d = np.full(h.shape, 1e9)
    best_h = np.zeros(h.shape)
    pts = road
    # resample to 1 m so the stamps overlap without gaps
    seg = np.roll(pts, -1, axis=0) - pts
    dense = []
    for p, s in zip(pts, seg):
        for k in range(2):
            dense.append((*(p[:3] + s[:3] * (k / 2.0)), p[3] > 0))
    for x, y, z, bridge in dense:
        ci, cj = int(round((x - x0) / CORE_STEP)), int(round((z - x0) / CORE_STEP))
        i0, i1 = max(ci - r, 0), min(ci + r + 1, h.shape[1])
        j0, j1 = max(cj - r, 0), min(cj + r + 1, h.shape[0])
        dx = xs[i0:i1][None, :] - x
        dz = xs[j0:j1][:, None] - z
        d = np.sqrt(dx * dx + dz * dz)
        np.minimum(any_d[j0:j1, i0:i1], d, out=any_d[j0:j1, i0:i1])
        if bridge:
            continue
        win = best_d[j0:j1, i0:i1]
        closer = d < win
        win[closer] = d[closer]
        best_h[j0:j1, i0:i1][closer] = y
    t = smoothstep(half_width + 0.6, reach, best_d)
    return h * t + (best_h - ROAD_SURFACE) * (1 - t), any_d


BED_DEPTH = (0.8, 3.0)   # m: a river's bed under its surface, from Godot's catchment rule (lakes: deepest)
BED_SHELF_M = 2.5        # sigma (m) of the slope from the waterline down to the full depth


def fill_levels(water, passes):
    """The water level carried out from wet cells over `passes` dry cells (2: the 10 m the sheet reaches under the banks) (the mean of the wet
    neighbours), so it can be sampled up to and past the shore without the NaN edge."""
    lvl = water.copy()
    for _ in range(passes):
        dry = np.isnan(lvl)
        if not dry.any():
            break
        p = np.pad(lvl, 1, constant_values=np.nan)
        stack = np.stack([p[1 + dj:1 + dj + lvl.shape[0], 1 + di:1 + di + lvl.shape[1]]
                          for dj in (-1, 0, 1) for di in (-1, 0, 1) if dj or di])
        cnt = (~np.isnan(stack)).sum(0)
        mean = np.nan_to_num(stack).sum(0) / np.maximum(cnt, 1)
        take = dry & (cnt > 0)
        lvl[take] = mean[take]
    return lvl


def carve_beds(h, xs, ex, meta):
    """Godot's beds are 0.8-3.5 m deep per 5 m cell, but softened and resampled to 1 m they end
    up a few dm under the water, so the ground (and its grass) showed through. Cut a bed again
    at 1 m under the water sheet: from the waterline it slopes down over a few metres to the
    depth Godot gives the river (by its catchment). The shoreline doesn't move. Returns the new
    heights, the water level at 1 m (NaN where dry) and how far under water the ground is."""
    na, half, a_step = meta["na"], meta["half"], meta["a_step"]
    water = grid(ex / "water.f32", na)
    lvl = bilinear(np.nan_to_num(fill_levels(water, 2), nan=-1e9), -half, a_step, xs, xs)
    acc = grid(ex / "maps" / "acc.f32", na)
    depth5 = np.where(np.isnan(water), 0.0,
                      np.clip(BED_DEPTH[0] + 0.5 * np.log(np.maximum(acc, meta["river_acc"]) / meta["river_acc"]),
                              *BED_DEPTH))
    depth = bilinear(depth5, -half, a_step, xs, xs)
    wet = (h < lvl - 0.02) & (lvl > -1e8)
    inner = gaussian(wet.astype(np.float64), BED_SHELF_M) * wet
    cut = np.maximum(depth, BED_DEPTH[0]) * smoothstep(0.45, 0.95, inner)
    out = np.where(wet, np.minimum(h, lvl - cut), h)
    under = np.where(lvl > -1e8, lvl - out, -1e9)
    lvl[lvl < -1e8] = np.nan
    print(f"river beds: {wet.sum() / 1e6:.2f} km² under water, cut up to {(h - out).max():.1f} m")
    return out, lvl, under


def layers(xs, meta, ex, h, road_dist, seed, under=None):
    """Paint-layer weights (0..1, summing to 1) on the core grid."""
    half, a_step = meta["half"], meta["a_step"]
    m = lambda name: bilinear(grid(ex / "maps" / f"{name}.f32", meta["na"]), -half, a_step, xs, xs)
    gy, gx = np.gradient(h, CORE_STEP)
    ny = 1.0 / np.sqrt(1.0 + gx * gx + gy * gy)
    inside = 1.0 - smoothstep(half - 120.0, half - 20.0,
                              np.maximum(np.abs(xs)[None, :], np.abs(xs)[:, None]))
    patch = fbm(xs, xs, 40.0, 3, seed + 1000)

    canopy = np.clip(m("canopy_broad") + m("canopy_conifer"), 0, 1)
    forest = np.clip(canopy * 1.2, 0, 1) * inside
    # a verge of short heath grass between the road's dirt and the meadow, so the tall grass
    # doesn't stand up as a wall at the shoulder; its outer edge wanders by a couple of metres
    hw = meta["road_half_width"]
    ragged = fbm(xs, xs, 7.0, 2, seed + 1200)
    verge = 0.85 * (1 - smoothstep(hw + 2.0, hw + 4.5 + 1.5 * ragged, road_dist))
    heath = np.maximum(m("heath"), verge) * inside
    water_lvl = bilinear(np.nan_to_num(grid(ex / "water.f32", meta["na"]), nan=-1e9), -half, a_step, xs, xs)
    dw = m("dw")
    mud = (1 - smoothstep(0.3, 1.8, h - np.maximum(water_lvl, -1e8))) * (1 - smoothstep(6.0, 22.0, dw))
    wet = np.clip(np.maximum(m("wet") * 0.8, mud), 0, 1) * inside
    rock = np.clip(np.maximum(1 - smoothstep(0.66, 0.82, ny), m("alpine") * 0.7) + 0.15 * patch * (1 - ny) * 4, 0, 1)
    scree = np.clip(m("scree") * 1.2, 0, 1) * inside
    dirt = 1 - smoothstep(meta["road_half_width"] + 0.4, meta["road_half_width"] + 2.2 + 0.8 * patch, road_dist)
    snow = smoothstep(SNOW - 40.0, SNOW + 20.0, h + 60.0 * patch) * smoothstep(0.55, 0.72, ny)

    # each layer covers what's below it in this order: later wins
    # river and lake beds: river stones (no grass type) from just under the waterline, so no
    # grass stands up through the water
    bed = smoothstep(0.0, 0.25, under) if under is not None else np.zeros(h.shape)
    order = [("Forest", forest), ("Heath", heath), ("Wet", wet), ("Scree", scree),
             ("Rock", rock), ("Snow", snow), ("Bed", bed), ("Dirt", dirt)]
    w = {"Grass": np.ones(h.shape)}
    for name, a in order:
        a = np.clip(a, 0, 1)
        for k in w:
            w[k] = w[k] * (1 - a)
        w[name] = a
    return w


def far_layers(fxs, hf, fedge, core_half, seed):
    """Paint for the far land: forest patches low down, grass, rock on steep ground, snow up
    high. Under the core it's all rock, which has no grass type, so no grass is generated
    beneath the visible ground."""
    gy, gx = np.gradient(hf, FAR_STEP)
    ny = 1.0 / np.sqrt(1.0 + gx * gx + gy * gy)
    patch = fbm(fxs, fxs, 300.0, 3, seed + 1200)
    woods = smoothstep(-0.05, 0.25, patch) * (1 - smoothstep(380.0, 520.0, hf)) * smoothstep(0.75, 0.88, ny)
    rock = np.maximum(1 - smoothstep(0.62, 0.8, ny), smoothstep(450.0, 650.0, hf + 80.0 * patch) * 0.6)
    snow = smoothstep(SNOW - 40.0, SNOW + 40.0, hf + 60.0 * patch) * smoothstep(0.55, 0.72, ny)
    under = 1 - smoothstep(core_half - 8.0, core_half - 1.0, fedge)
    w = {"Grass": np.ones(hf.shape)}
    for name, a in (("Forest", woods), ("Rock", np.maximum(rock, under)), ("Snow", snow * (1 - under))):
        a = np.clip(a, 0, 1)
        for k in w:
            w[k] = w[k] * (1 - a)
        w[name] = a
    for name in LAYERS:
        w.setdefault(name, np.zeros(hf.shape))
    return w


def to_u8_weights(w):
    """Quantise to bytes that sum to exactly 255 per pixel (the rounding error goes to Grass)."""
    out = {k: np.round(v * 255.0).astype(np.int32) for k, v in w.items()}
    rest = 255 - sum(v for k, v in out.items() if k != "Grass")
    out["Grass"] = np.clip(rest, 0, 255)
    over = sum(out.values()) - 255
    if np.any(over > 0):   # rounding pushed past 255 with Grass at 0: take it off the largest
        big = max((k for k in out if k != "Grass"), key=lambda k: out[k].sum())
        out[big] = np.clip(out[big] - np.maximum(over, 0), 0, 255)
    return {k: v.astype(np.uint8) for k, v in out.items()}


# bridges (m): the deck reaches past the road's shoulders, timber stringers under its edges,
# a kerb and a two-rail railing on posts each side, stone piers down into the river bed
BRIDGE_HALF = 4.2          # deck half width (the ribbon with its shoulders is ~3.8)
BRIDGE_DECK = (-0.45, -0.04)   # under the road surface
BRIDGE_POST_EVERY = 2      # road points (2 m apart) between railing posts
BRIDGE_PIER_EVERY = 6      # road points between piers
BRIDGE_PIER_CLEAR = 1.5    # a pier only where the ground is this far under the stringers


def _box_faces(c, ax, ay, az, hx, hy, hz):
    """A box centred at c with half extents along the orthonormal axes ax, ay, az: 6 quads as
    (4 corners, outward normal, (u axis, v axis) half extents for UVs)."""
    out = []
    for n, a, b, ha, hb, hn in ((ax, ay, az, hy, hz, hx), (-ax, az, ay, hz, hy, hx),
                                (ay, az, ax, hz, hx, hy), (-ay, ax, az, hx, hz, hy),
                                (az, ax, ay, hx, hy, hz), (-az, ay, ax, hy, hx, hz)):
        if np.dot(np.cross(a, b), n) < 0:
            # the same UV handedness on every face (a mirrored one flips the normal map's relief)
            a, b, ha, hb = b, a, hb, ha
        f = c + n * hn
        out.append(([f - a * ha - b * hb, f + a * ha - b * hb, f + a * ha + b * hb, f - a * ha + b * hb], n, ha, hb))
    return out


class MeshOut:
    """Quads into vertex/normal/UV/triangle buffers, in Unreal axes (cm), one material group
    per quad. UVs are in metres (the material tiles them)."""

    def __init__(self):
        self.v, self.n, self.uv, self.t, self.g = [], [], [], [], []

    def quad(self, pts, normal, uvs, group):
        b = len(self.v)
        for p, uv in zip(pts, uvs):
            self.v.append(p)
            self.n.append(normal)
            self.uv.append(uv)
        for tri in ((b, b + 1, b + 2), (b, b + 2, b + 3)):
            a, c, d = (np.asarray(self.v[k]) for k in tri)
            # Unreal's front face (left-handed axes): the edges' cross product points inwards.
            # The other way round, the near faces were culled and each beam showed its far,
            # shaded side: one railing of every bridge went black
            self.t.append(tri if np.dot(np.cross(c - a, d - a), normal) < 0 else (tri[0], tri[2], tri[1]))
            self.g.append(group)

    def box(self, c, ax, ay, az, hx, hy, hz, group):
        for corners, n, ha, hb in _box_faces(c, ax, ay, az, hx, hy, hz):
            self.quad([q * 100.0 for q in corners], n,
                      [(-ha, -hb), (ha, -hb), (ha, hb), (-ha, hb)], group)

    def write(self, out, name):
        np.asarray(self.v, "<f4").tofile(out / f"{name}_verts.f32")
        np.asarray(self.n, "<f4").tofile(out / f"{name}_normals.f32")
        np.asarray(self.uv, "<f4").tofile(out / f"{name}_uvs.f32")
        np.asarray(self.t, "<i4").tofile(out / f"{name}_tris.i32")
        np.asarray(self.g, "<i4").tofile(out / f"{name}_groups.i32")
        return len(self.v), len(self.t)


def bridges(out, road, h, xs):
    """The road's bridges (the Bridge flag from Godot) as one mesh, material group 0 the deck's
    planks, 1 stone, 2 beams (stringers, kerbs, railings). Built per 2 m road step: each piece is a box from one point to the next, in the
    frame of that step (along, right, up), so the deck follows the road's curve and grade."""
    flag = road[:, 3] > 0
    n = len(road)
    P = np.stack([road[:, 0], road[:, 2], road[:, 1]], 1)   # Unreal axes, m
    up = np.array([0.0, 0.0, 1.0])
    mesh = MeshOut()
    runs = 0
    ground = lambda x, y: float(sample_core(h, xs, np.array([x]), np.array([y]))[0])
    for m in range(n):
        if not flag[m]:
            continue
        m2 = (m + 1) % n
        start = not flag[(m - 1) % n]
        runs += start
        a, b = P[m], P[m2]
        d = b - a
        along = d / max(np.linalg.norm(d), 1e-6)
        right = np.cross(up, along)
        right /= max(np.linalg.norm(right), 1e-6)
        vup = np.cross(along, right)
        flat = np.cross(right, up)   # along, level: posts and piers stand plumb
        mid = (a + b) / 2
        half_len = np.linalg.norm(d) / 2 + 0.02   # a hair of overlap: no cracks at the joints
        if flag[m2]:
            # deck, stringers, kerbs, rails
            dz = (BRIDGE_DECK[0] + BRIDGE_DECK[1]) / 2
            mesh.box(mid + vup * dz, along, right, vup, half_len, BRIDGE_HALF, (BRIDGE_DECK[1] - BRIDGE_DECK[0]) / 2, 0)
            for sgn in (-1.0, 1.0):
                side = right * sgn
                mesh.box(mid + side * (BRIDGE_HALF - 0.25) + vup * -0.75, along, right, vup, half_len, 0.18, 0.3, 2)
                mesh.box(mid + side * (BRIDGE_HALF - 0.15) + vup * 0.08, along, right, vup, half_len, 0.15, 0.12, 2)
                for z, hz in ((1.05, 0.06), (0.58, 0.05)):
                    mesh.box(mid + side * (BRIDGE_HALF - 0.12) + vup * z, along, right, vup, half_len, 0.06, hz, 2)
        if flag[m2] and (start or m % BRIDGE_POST_EVERY == 0 or not flag[(m + 2) % n]):
            q = a if start or m % BRIDGE_POST_EVERY == 0 else b
            for sgn in (-1.0, 1.0):
                mesh.box(q + right * sgn * (BRIDGE_HALF - 0.12) + up * 0.62, flat, right, up, 0.08, 0.08, 0.55, 2)
        # stone piers, and an abutment at each end, where the ground is well under the stringers
        if m % BRIDGE_PIER_EVERY == 0 or start or not flag[m2]:
            top = a[2] - 1.0
            low = min(ground(*(a + right * k * (BRIDGE_HALF - 0.6))[:2]) for k in (-1, 0, 1))
            if low < top - BRIDGE_PIER_CLEAR or start or not flag[m2]:
                bottom = low - 1.0
                if bottom < top:
                    mesh.box(np.array([a[0], a[1], (top + bottom) / 2]), flat, right, up,
                             0.6 if not (start or not flag[m2]) else 1.2, BRIDGE_HALF - 0.3, (top - bottom) / 2, 1)
    nv, nt = mesh.write(out, "bridges")
    print(f"bridges: {runs} spans, {nt} triangles")


TIMBER_FENCES = []   # (start, end) bays (x, z, ground), Godot axes, from roadside_props


def timber_fences(out):
    """The roadside fences as one mesh in the bridges' beam timber: a post at each end of a
    bay, two rails between them following the ground."""
    up = np.array([0.0, 0.0, 1.0])
    mesh = MeshOut()
    for (x0, z0, g0), (x1, z1, g1) in TIMBER_FENCES:
        a, b = np.array([x0, z0, g0]), np.array([x1, z1, g1])   # Unreal axes, m
        d = b - a
        flat = np.array([d[0], d[1], 0.0]) / max(np.hypot(d[0], d[1]), 1e-6)
        right = np.cross(up, flat)
        along = d / max(np.linalg.norm(d), 1e-6)
        vup = np.cross(along, right)
        for p in (a, b):
            mesh.box(p + up * 0.5, flat, right, up, 0.07, 0.07, 0.65, 0)
        for z in (0.5, 0.95):
            mesh.box((a + b) / 2 + up * z + right * 0.09, along, right, vup, np.linalg.norm(d) / 2 + 0.05, 0.03, 0.06, 0)
    mesh.write(out, "fences")
    print(f"timber fences: {len(TIMBER_FENCES)} bays")


ROAD_SHOULDER = 1.2   # m of shoulder each side, where asphalt gives way to dirt and fades out
SHOULDER_DROP = 0.03  # m the inner shoulder sits under the road surface
DRAPE = 0.04          # m the shoulder's outer half sits over the ground


def road_ribbon(out, road, half_width, h, xs):
    """The road as one ribbon (cm, Unreal axes): 6 vertices across each point. The asphalt is
    flat at the road height; the shoulders step down a little and their outer half is draped
    onto the final 1 m ground, so the ribbon's edge meets the landscape without a lip or a gap
    (bridges keep a flat shoulder). U runs 0..1 across (the material blends asphalt to dirt and
    fades out by it), V is metres along."""
    pts = road[:, :3]
    bridge = road[:, 3] > 0
    n = len(pts)
    ahead = np.roll(pts, -1, axis=0) - np.roll(pts, 1, axis=0)
    dx, dz = ahead[:, 0], ahead[:, 2]
    length = np.hypot(dx, dz)
    rx, rz = dz / length, -dx / length          # to the right of the direction of travel
    full = half_width + ROAD_SHOULDER
    mid = half_width + ROAD_SHOULDER * 0.5
    # offset across, and how much of the ground it follows (0 = road height - drop, 1 = ground)
    across = [(-full, 1.0), (-mid, 0.5), (-half_width, 0.0), (half_width, 0.0), (mid, 0.5), (full, 1.0)]
    seg = np.hypot(np.diff(pts[:, 0], append=pts[:1, 0]), np.diff(pts[:, 2], append=pts[:1, 2]))
    along = np.concatenate([[0.0], np.cumsum(seg)[:-1]])
    offs = np.array([o for o, _ in across])
    gx = pts[:, 0:1] + rx[:, None] * offs[None, :]
    gz = pts[:, 2:3] + rz[:, None] * offs[None, :]
    ground = sample_core(h, xs, gx.ravel(), gz.ravel()).reshape(gx.shape) + DRAPE
    verts, uvs = [], []
    for k in range(n):
        y = pts[k, 1]
        for c, (off, follow) in enumerate(across):
            if off in (-half_width, half_width):
                vy = y
            elif bridge[k]:
                vy = y - SHOULDER_DROP
            else:
                vy = (y - SHOULDER_DROP) * (1 - follow) + ground[k, c] * follow
            verts.append((gx[k, c] * 100, gz[k, c] * 100, vy * 100))
            uvs.append(((off + full) / (2 * full), along[k]))
    m = len(across)
    tris = []
    for k in range(n):   # a closed loop: the last row joins the first
        a, b = m * k, m * ((k + 1) % n)
        for c in range(m - 1):
            # Unreal's front faces are clockwise seen from above (x right, y down the screen)
            tris += [(a + c, b + c, a + c + 1), (a + c + 1, b + c, b + c + 1)]
    np.asarray(verts, dtype="<f4").tofile(out / "road_verts.f32")
    np.asarray(uvs, dtype="<f4").tofile(out / "road_uvs.f32")
    np.asarray(tris, dtype="<i4").tofile(out / "road_tris.i32")


# stylized grass clumps (cm): blades, height range m, blade width m, segments, lean
GRASS_KINDS = {
    "short": (14, (0.15, 0.35), 0.030, 2, 0.15),
    "average": (10, (0.35, 0.75), 0.022, 3, 0.25),
    "tall": (9, (0.9, 1.4), 0.016, 4, 0.35),
}


def grass_clumps(out, seed):
    """One clump mesh per kind: tapered, curving blades from a small patch. UV.y runs 0 at the
    root to 1 at the tip (the material's colour ramp and wind weight), UV.x across the blade."""
    rng = np.random.default_rng(seed + 1300)
    for kind, (blades, hr, width, segs, lean) in GRASS_KINDS.items():
        verts, uvs, tris = [], [], []
        for _ in range(blades):
            r, a = 0.12 * math.sqrt(rng.random()), rng.uniform(0, 2 * math.pi)
            bx, by = r * math.cos(a), r * math.sin(a)
            yaw = rng.uniform(0, 2 * math.pi)
            dx, dy = math.cos(yaw), math.sin(yaw)          # the way the blade faces
            px, py = -dy, dx                               # across it
            h = rng.uniform(*hr)
            bend = lean * rng.uniform(0.5, 1.2) * h
            first = len(verts)
            for k in range(segs + 1):
                t = k / segs
                w = width * (1 - t) ** 0.8 if k < segs else 0.0
                cx = bx + dx * bend * t * t
                cy = by + dy * bend * t * t
                z = h * t * (1 - 0.15 * t * t)
                if k < segs:
                    verts += [((cx - px * w / 2) * 100, (cy - py * w / 2) * 100, z * 100),
                              ((cx + px * w / 2) * 100, (cy + py * w / 2) * 100, z * 100)]
                    uvs += [(0.0, t), (1.0, t)]
                else:
                    verts.append((cx * 100, cy * 100, z * 100))
                    uvs.append((0.5, 1.0))
            for k in range(segs - 1):
                a0 = first + 2 * k
                tris += [(a0, a0 + 2, a0 + 1), (a0 + 1, a0 + 2, a0 + 3)]
            tip = first + 2 * segs
            a0 = first + 2 * (segs - 1)
            tris.append((a0, tip, a0 + 1))
        np.asarray(verts, dtype="<f4").tofile(out / f"grass_{kind}_verts.f32")
        np.asarray(uvs, dtype="<f4").tofile(out / f"grass_{kind}_uvs.f32")
        np.asarray(tris, dtype="<i4").tofile(out / f"grass_{kind}_tris.i32")


PROP_BAND = (2.0, 26.0)   # m beyond the road's edge where scattered props go
PROP_STEP = 0.8           # m between candidate stations along the road
# kind: variant weights (riverlands_build.py PROPS has one mesh per variant, same order),
# scale range, spacing radius m
PROP_KINDS = {
    "boulder": ([3, 3, 3, 1, 0.3, 2, 2, 0.5], (0.7, 1.3), 1.6),   # cluster, ledge, granite, icelandic, nordic, mossy, japanese, orange moss
    "rubble": ([1, 1, 1], (0.8, 1.3), 1.8),                  # limestone rubble, sandstone and tundra rocky ground
    "bones": ([1, 1], (0.9, 1.1), 2.0),                      # a deer's and a wild cat's remains
    "memorial": ([1], (0.9, 1.1), 1.5),                      # a weathered stone by the road
    "deadwood": ([3, 2, 2, 1, 2], (0.8, 1.2), 1.8),          # log, fallen pine x2, nordic fallen tree, branch
    # (the "tree stump" download is a flat 25 cm card with the photo on it, not a model: left out)
    "shrub": ([3, 3], (0.45, 0.75), 1.8),                    # Shrub_A, Twisted_B
    "flowerbush": ([1], (0.8, 1.3), 1.2),                    # butterfly bush, in the meadow verge
}
# big variants: (kind, variant) -> (m clear of the road's edge, spacing radius m)
BIG_PROPS = {("boulder", 3): (3.5, 3.0), ("boulder", 4): (5.5, 4.5), ("boulder", 7): (5.5, 4.0)}
GUIDEPOST_EVERY_M = (1700.0, 2400.0)
MARKER_EVERY_M = 1000.0   # a stone marker on the verge every km, like a milestone
CLIFF_BAND = (35.0, 220.0)  # m from the road where cliff outcrops stand on steep rocky ground
CLIFF_COUNT = 40
TRAIL_COUNT = 6           # forest trails leaving the road
GUIDEPOST_OFFSET = 1.9    # m beyond the road's edge, on the verge past the dirt shoulder
FENCE_OFFSET = 3.6        # m beyond the road's edge
FENCE_RAIL_M = 3.0        # the fence rail's length (pivot at one end)
SHANTY_M = [1.2, 2.64, 1.49]   # the rough plank fence's panels (pivots at one end), picked at random
SHANTY_SHARE = 0.4        # of the fence runs
WALL_M = 4.25             # the stone wall section's length (pivot in the middle); walls are short
FENCE_RUN_M = (50.0, 220.0)
FENCE_SHARE = 0.22        # of the eligible meadow road that gets a fence or a wall


def roadside_props(road, h, xs, road_dist, w, water_lvl, tree_xz, half_width, seed):
    """What a rider passes: mossy boulders in loose clusters (more on rocky ground), rubble on
    scree, deadwood and shrubs on forest edges, and runs of wooden fence or dry-stone wall
    along some meadow stretches. Kept off the road and its shoulders, out of water, and away
    from tree trunks and each other. Returns rows (x, z, ground y, species, scale, yaw), m."""
    rng = np.random.default_rng(seed + 1300)
    pts = road[road[:, 3] == 0][:, :3]   # not on bridges: the banks there are steep and wet
    seg = np.diff(pts, axis=0)
    seg_len = np.linalg.norm(seg[:, [0, 2]], axis=1)
    keep_seg = seg_len < 20.0            # the gaps where bridges were cut out
    st, tg = [], []
    for p, s, n, k in zip(pts[:-1], seg, seg_len, keep_seg):
        if not k:
            continue
        m = max(1, int(n / PROP_STEP))
        for j in range(m):
            st.append(p + s * (j / m))
            tg.append(s)
    base = np.array(st)
    tang = np.array(tg)[:, [0, 2]]
    tang /= np.maximum(np.linalg.norm(tang, axis=1, keepdims=True), 1e-6)
    normal = np.stack([-tang[:, 1], tang[:, 0]], axis=1)

    gy, gx = np.gradient(h, CORE_STEP)
    slope_g = np.sqrt(gx * gx + gy * gy)
    del gx, gy
    rocky_g = np.clip(w["Rock"] + w["Scree"], 0, 1)
    cluster_g = smoothstep(0.05, 0.45, fbm(xs, xs, 30.0, 2, seed + 1310))

    def sample(cx, cz):
        at = lambda g: bilinear(g, xs[0], CORE_STEP, cx, cz, points=True)
        return {"slope": at(slope_g), "rd": at(road_dist), "ground": at(h), "wet": at(w["Wet"]),
                "rocky": at(rocky_g), "scree": at(w["Scree"]), "forest": at(w["Forest"]),
                "snow": at(w["Snow"]), "water": at(water_lvl), "clump": at(cluster_g)}

    occ = {}
    for tx, tz in tree_xz:
        occ[(int(math.floor(tx)), int(math.floor(tz)))] = 1.4

    def free(x, z, r):
        ci, cj = int(math.floor(x)), int(math.floor(z))
        n = int(math.ceil(r + 1.8))
        return not any((ci + a, cj + b) in occ and math.hypot(a, b) < r + occ[(ci + a, cj + b)]
                       for a in range(-n, n + 1) for b in range(-n, n + 1))

    rows = []

    # fences and walls first: they claim their line, scattered props keep clear of it
    f = sample(base[:, 0] + normal[:, 0] * (half_width + FENCE_OFFSET), base[:, 2] + normal[:, 1] * (half_width + FENCE_OFFSET))
    meadow = (f["forest"] < 0.15) & (f["rocky"] < 0.3) & (f["wet"] < 0.5) & (f["slope"] < 0.3) & (f["snow"] < 0.1)
    i = 0
    while i < len(base):
        run = int(rng.uniform(*FENCE_RUN_M) / PROP_STEP)
        j = min(i + run, len(base))
        if meadow[i:j].mean() > 0.8 and rng.random() < FENCE_SHARE * 2.5:
            side = rng.choice([-1.0, 1.0])
            wall = rng.random() < 0.18
            off = half_width + FENCE_OFFSET + (0.3 if wall else 0.0)
            line = np.stack([base[i:j, 0] + normal[i:j, 0] * side * off, base[i:j, 2] + normal[i:j, 1] * side * off], 1)
            shanty = False   # the plank fence scan is gone too: every fence is timber (TIMBER_FENCES)
            # cut the offset line into pieces: equal ones, or the plank fence's mixed panels
            d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
            if shanty:
                variant = rng.integers(0, len(SHANTY_M), 2000)
                lens = np.array(SHANTY_M)[variant]
                marks = np.r_[0, np.cumsum(lens)][:-1]
                keep_ = marks + lens < d[-1]
                marks, lens, variant = marks[keep_], lens[keep_], variant[keep_]
            else:
                piece = WALL_M if wall else FENCE_RAIL_M
                marks = np.arange(0, d[-1] - piece, piece)
                lens = np.full(len(marks), piece)
                variant = np.zeros(len(marks), int)
            if wall or not shanty:
                # short stretches only: a long wall repeats its scan visibly, and the long fences
                # (dark scans, seen in their own shade from the road) read as black barriers. A
                # fence is 2-4 bays of timber now (TIMBER_FENCES), the wall 2-4 sections
                n = int(rng.integers(2, 5))
                start = int(rng.integers(0, max(1, len(marks) - n)))
                marks, lens, variant = marks[start:start + n], lens[start:start + n], variant[start:start + n]
            px = np.interp(marks, d, line[:, 0])
            pz = np.interp(marks, d, line[:, 1])
            qx = np.interp(marks + lens, d, line[:, 0])
            qz = np.interp(marks + lens, d, line[:, 1])
            mx, mz = (px + qx) / 2, (pz + qz) / 2
            s = sample(mx, mz)
            ok = (s["rd"] > half_width + 2.0) & (s["ground"] > s["water"] + 0.3)
            for k in range(len(marks)):
                yaw = math.degrees(math.atan2(qz[k] - pz[k], qx[k] - px[k]))
                if not ok[k] or not free(mx[k], mz[k], 0.6):
                    continue
                if wall:
                    # the scan is one-sided (open behind), so a second copy turned round
                    # backs onto it: a wall seen from the far side was black and full of holes
                    k_ = rng.uniform(0.95, 1.1)
                    rows.append((mx[k], mz[k], s["ground"][k], "wall0", k_, yaw))
                    rows.append((mx[k], mz[k], s["ground"][k], "wall0", k_, yaw + 180.0))
                elif shanty:
                    # one-sided like the wall, and it showed its black back to the road: a
                    # second panel turned round, pivot at the other end, backs onto it
                    g0 = sample(np.array([px[k]]), np.array([pz[k]]))["ground"][0]
                    g1 = sample(np.array([qx[k]]), np.array([qz[k]]))["ground"][0]
                    rows.append((px[k], pz[k], g0, f"planks{variant[k]}", 1.0, yaw))
                    rows.append((qx[k], qz[k], g1, f"planks{variant[k]}", 1.0, yaw + 180.0))
                else:
                    g0 = sample(np.array([px[k]]), np.array([pz[k]]))["ground"][0]
                    g1 = sample(np.array([qx[k]]), np.array([qz[k]]))["ground"][0]
                    TIMBER_FENCES.append(((px[k], pz[k], g0), (qx[k], qz[k], g1)))
            for k in range(len(marks)):
                occ[(int(math.floor(mx[k])), int(math.floor(mz[k])))] = 1.0
        i = j

    # guideposts every couple of km on the verge, moved to just past a bridge when one is near
    # (where they stand on real routes); the gaps in the stations are where bridges were cut out
    gaps = np.flatnonzero(np.linalg.norm(np.diff(base[:, [0, 2]], axis=0), axis=1) > 5.0) + 1
    dist = np.r_[0, np.cumsum(np.minimum(np.linalg.norm(np.diff(base[:, [0, 2]], axis=0), axis=1), PROP_STEP * 2))]
    target = rng.uniform(*GUIDEPOST_EVERY_M) * 0.5
    while target < dist[-1] - 50.0:
        i = int(np.searchsorted(dist, target))
        near = [g for g in gaps if 0 <= dist[g] - dist[i] < 250.0]
        if near:
            i = min(int(np.searchsorted(dist, dist[near[0]] + 25.0)), len(base) - 1)
        side = 1.0 if rng.random() < 0.5 else -1.0
        gx_ = base[i, 0] + normal[i, 0] * side * (half_width + GUIDEPOST_OFFSET)
        gz_ = base[i, 2] + normal[i, 1] * side * (half_width + GUIDEPOST_OFFSET)
        g = sample(np.array([gx_]), np.array([gz_]))
        if g["ground"][0] > g["water"][0] + 0.3 and free(gx_, gz_, 0.8):
            occ[(int(math.floor(gx_)), int(math.floor(gz_)))] = 1.0
            yaw = math.degrees(math.atan2(tang[i, 1], tang[i, 0]))
            rows.append((gx_, gz_, g["ground"][0], "guidepost0", 1.0, yaw))
        target = dist[i] + rng.uniform(*GUIDEPOST_EVERY_M)

    # stone markers every km, on the verge, same side as the previous one unless blocked
    k_side = 1.0
    for target in np.arange(MARKER_EVERY_M, dist[-1], MARKER_EVERY_M):
        i = min(int(np.searchsorted(dist, target)), len(base) - 1)
        for side in (k_side, -k_side):
            mx_ = base[i, 0] + normal[i, 0] * side * (half_width + GUIDEPOST_OFFSET - 0.3)
            mz_ = base[i, 2] + normal[i, 1] * side * (half_width + GUIDEPOST_OFFSET - 0.3)
            m_ = sample(np.array([mx_]), np.array([mz_]))
            if m_["ground"][0] > m_["water"][0] + 0.3 and free(mx_, mz_, 0.5):
                occ[(int(math.floor(mx_)), int(math.floor(mz_)))] = 0.6
                rows.append((mx_, mz_, m_["ground"][0], "marker0", 1.0, math.degrees(math.atan2(tang[i, 1], tang[i, 0])) + 90.0))
                k_side = side
                break

    # cliff outcrops on steep rocky ground back from the road, big and deep-set
    n = 0
    for _ in range(4000):
        if n >= CLIFF_COUNT:
            break
        i = int(rng.integers(0, len(base)))
        side = 1.0 if rng.random() < 0.5 else -1.0
        off_ = half_width + rng.uniform(*CLIFF_BAND)
        cx_, cz_ = base[i, 0] + normal[i, 0] * side * off_, base[i, 2] + normal[i, 1] * side * off_
        c_ = sample(np.array([cx_]), np.array([cz_]))
        if c_["slope"][0] > 0.55 and c_["rocky"][0] > 0.4 and c_["snow"][0] < 0.3 and c_["rd"][0] > half_width + 25.0 \
                and c_["ground"][0] > c_["water"][0] + 1.0 and free(cx_, cz_, 6.0):
            occ[(int(math.floor(cx_)), int(math.floor(cz_)))] = 6.0
            v = int(rng.integers(0, 2))   # 0: layered cliff (15 m tall as scanned), 1: sandstone mesa (77 m)
            k = rng.uniform(0.35, 0.7) if v == 0 else rng.uniform(0.06, 0.12)
            rows.append((cx_, cz_, c_["ground"][0], f"cliff{v}", k, rng.uniform(0, 360)))
            n += 1

    # a few forest trails leaving the road: two or three path patches heading into the trees
    n = 0
    for _ in range(4000):
        if n >= TRAIL_COUNT:
            break
        i = int(rng.integers(0, len(base)))
        side = 1.0 if rng.random() < 0.5 else -1.0
        pts_ = [(base[i, 0] + normal[i, 0] * side * (half_width + 1.5 + 6.3 * (k + 0.5)),
                 base[i, 2] + normal[i, 1] * side * (half_width + 1.5 + 6.3 * (k + 0.5))) for k in range(3)]
        t_ = sample(np.array([p[0] for p in pts_]), np.array([p[1] for p in pts_]))
        if t_["forest"][-1] > 0.5 and (t_["slope"] < 0.25).all() and (t_["wet"] < 0.3).all() \
                and (t_["ground"] > t_["water"] + 0.5).all() and all(free(x, z, 1.2) for x, z in pts_):
            yaw = math.degrees(math.atan2(normal[i, 1] * side, normal[i, 0] * side))
            for (x, z), g in zip(pts_, t_["ground"]):
                occ[(int(math.floor(x)), int(math.floor(z)))] = 1.5
                rows.append((x, z, g, "trail0", 1.0, yaw))
            n += 1

    # scattered props: one candidate per station, on a random side
    side = rng.choice([-1.0, 1.0], len(base))
    off = half_width + PROP_BAND[0] + (PROP_BAND[1] - PROP_BAND[0]) * rng.random(len(base)) ** 1.6
    along = rng.uniform(-PROP_STEP, PROP_STEP, len(base))
    cx = base[:, 0] + normal[:, 0] * side * off + tang[:, 0] * along
    cz = base[:, 2] + normal[:, 1] * side * off + tang[:, 1] * along
    s = sample(cx, cz)
    ok = (s["rd"] > half_width + PROP_BAND[0] - 0.3) & (s["ground"] > s["water"] + 0.4) & (s["snow"] < 0.3) & (s["slope"] < 1.2)
    edge = smoothstep(0.1, 0.35, s["forest"]) * (1 - smoothstep(0.8, 0.97, s["forest"]))
    p = {
        "boulder": 0.012 + 0.10 * s["clump"] + 0.30 * s["rocky"] + 0.04 * smoothstep(0.25, 0.7, s["slope"]),
        "rubble": 0.25 * s["scree"] + 0.04 * s["rocky"],
        "deadwood": 0.06 * edge + 0.03 * smoothstep(0.5, 0.9, s["forest"]),
        "shrub": (0.03 + 0.22 * edge) * (1 - 0.7 * s["wet"]) * (1 - s["rocky"]),
        "bones": 0.004 * (1 - s["wet"]) * (1 - smoothstep(half_width + 5.0, half_width + 8.0, s["rd"])),
        "memorial": 0.025 * smoothstep(0.05, 0.3, s["forest"]) * (1 - smoothstep(half_width + 4.0, half_width + 8.0, s["rd"])),
        "flowerbush": 0.03 * (1 - smoothstep(0.05, 0.3, s["forest"])) * (1 - s["rocky"]) * (1 - s["wet"])
                      * (1 - smoothstep(half_width + 6.0, half_width + 12.0, s["rd"])),
    }
    u = rng.random(len(base))
    lo = np.zeros(len(base))
    for kind, prob in p.items():
        weights, (k0, k1), radius = PROP_KINDS[kind]
        hit = ok & (u >= lo) & (u < lo + prob)
        lo = lo + prob
        wn = np.array(weights, float) / sum(weights)
        for i in np.flatnonzero(hit):
            v = rng.choice(len(wn), p=wn)
            clear, r_ = BIG_PROPS.get((kind, v), (0.0, radius))
            if s["rd"][i] < half_width + PROP_BAND[0] + clear or not free(cx[i], cz[i], r_):
                continue
            occ[(int(math.floor(cx[i])), int(math.floor(cz[i])))] = r_
            rows.append((cx[i], cz[i], s["ground"][i], f"{kind}{v}", rng.uniform(k0, k1), rng.uniform(0, 360)))
    return rows


# kind: (layer painted under it, half length along its yaw, half width, offset of the middle
# along the yaw from the placed point): metre-scale capsules. Trails get bare dirt; fences, walls
# and the small markers a strip of short heath grass, like a mown edge, or the meadow grass (1 m)
# hides them; bones lie on short grass so they're seen at all.
STAMPS = {
    "trail": ("Dirt", 3.4, 1.0, 0.0),
    "fence_rail": ("Heath", 1.5, 0.9, 1.5),
    "planks": ("Heath", 1.3, 0.9, 1.3),
    "wall": ("Heath", 2.2, 1.1, 0.0),
    "guidepost": ("Heath", 0.0, 1.3, 0.0),
    "marker": ("Heath", 0.0, 1.1, 0.0),
    "memorial": ("Heath", 0.0, 1.3, 0.0),
    "bones": ("Heath", 1.0, 1.8, 0.0),
}


def stamp_props(w, props, xs):
    """Paints each STAMPS prop's footprint into the layer weights (in place)."""
    x0 = xs[0]
    n = len(xs)
    for x, z, _y, kind, k, yaw in props:
        st = STAMPS.get(kind.rstrip("0123456789"))
        if not st:
            continue
        layer, half_len, half_w, mid = st
        a = math.radians(yaw)
        ux, uz = math.cos(a), math.sin(a)
        cx, cz = x + ux * mid * k, z + uz * mid * k
        hl, hw_ = half_len * k, half_w
        r = int(math.ceil(hl + hw_ + 1.5))
        ci, cj = int(round((cx - x0) / CORE_STEP)), int(round((cz - x0) / CORE_STEP))
        i0, i1, j0, j1 = max(ci - r, 0), min(ci + r + 1, n), max(cj - r, 0), min(cj + r + 1, n)
        if i0 >= i1 or j0 >= j1:
            continue
        dx = xs[i0:i1][None, :] - cx
        dz = xs[j0:j1][:, None] - cz
        along = np.clip(dx * ux + dz * uz, -hl, hl)
        d = np.hypot(dx - along * ux, dz - along * uz)
        alpha = 1 - smoothstep(hw_ * 0.6, hw_ + 0.6, d)
        for name in w:
            w[name][j0:j1, i0:i1] *= (1 - alpha)
        w[layer][j0:j1, i0:i1] += alpha


def sample_core(h, xs, x, z):
    return bilinear(h, xs[0], CORE_STEP, np.asarray(x), np.asarray(z), points=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--export", type=Path, help="an existing Godot export (default: run it)")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()

    out = args.out or GENERATED / f"riverlands-{args.seed}"
    ex = args.export or out / "godot"
    if not args.export:
        run_export(args.seed, ex)
    meta = json.loads((ex / "meta.json").read_text())
    out.mkdir(parents=True, exist_ok=True)
    (out / "layers").mkdir(exist_ok=True)
    seed = meta["seed"]

    far = grid(ex / "far.f32", meta["far_n"])
    core_half = (CORE_N - 1) * CORE_STEP / 2.0
    xs = np.linspace(-core_half, core_half, CORE_N)
    print("core heights")
    h = core_heights(ex, meta, far, xs)
    road = np.loadtxt(ex / "road.csv", delimiter=",", skiprows=1)
    dw = bilinear(grid(ex / "maps" / "dw.f32", meta["na"]), -meta["half"], meta["a_step"], xs, xs)
    road_d = bilinear(grid(ex / "maps" / "road_d.f32", meta["n"]), -meta["half"], meta["step"], xs, xs)
    h = add_relief(h, xs, dw, road_d, seed)
    print("road")
    h, road_dist = carve_road(h, xs, road, meta["road_half_width"])
    h, _, under = carve_beds(h, xs, ex, meta)

    print("far land")
    far_half = (FAR_N - 1) * FAR_STEP / 2.0
    fxs = np.linspace(-far_half, far_half, FAR_N)
    hf = cubic2d(far, -meta["far"], meta["far_step"], fxs)
    hf += crags(fxs, hf, FAR_STEP, seed)
    fedge = np.maximum(np.abs(fxs)[None, :], np.abs(fxs)[:, None])
    hf -= FAR_SINK * (1 - smoothstep(core_half - 8.0, core_half - 1.0, fedge))

    print("far paint layers")
    (out / "far_layers").mkdir(exist_ok=True)
    fw8 = to_u8_weights(far_layers(fxs, hf, fedge, core_half, seed))
    for name in LAYERS:
        png(out / "far_layers" / f"{name}.png", fw8[name], 8)

    # one height range for both, so their Z scales match
    zmin = math.floor(min(h.min(), hf.min()) - 5.0)
    zmax = math.ceil(max(h.max(), hf.max()) + 5.0)
    png(out / "core_height.png", to_u16(h, zmin, zmax), 16)
    png(out / "far_height.png", to_u16(hf, zmin, zmax), 16)

    print("paint layers")
    weights = layers(xs, meta, ex, h, road_dist, seed, under)
    del under

    # road (cm, Unreal axes), surface heights from Godot; bridge flag kept
    with open(out / "road.csv", "w") as f:
        f.write("X,Y,Z,Bridge\n")
        for x, y, z, b in road:
            f.write(f"{x * 100:.1f},{z * 100:.1f},{y * 100:.1f},{int(b)}\n")

    road_ribbon(out, road, meta["road_half_width"], h, xs)
    bridges(out, road, h, xs)
    grass_clumps(out, seed)

    # trees on the final 1 m ground
    trees = np.genfromtxt(ex / "trees.csv", delimiter=",", names=True, dtype=None, encoding="utf-8")
    tz = sample_core(h, xs, trees["x"], trees["z"])
    rng = np.random.default_rng(seed + 1100)
    yaw = rng.uniform(0, 360, len(trees))
    # each broadleaf's autumn palette (its own species, so the build can tint its leaves): as
    # Godot orders them (the hue noise, +-0.25 at random per tree), but in AUTUMN_SHARES; Godot's
    # own bins left only 2 % red
    jitter = np.random.default_rng(seed + 1200).uniform(-0.25, 0.25, len(trees))
    v = trees["hue"] * 0.5 + 0.5 + jitter
    broad = trees["species"] == "broadleaf"
    cuts = np.quantile(v[broad], np.cumsum(AUTUMN_SHARES)[:-1]) if broad.any() else []
    palette = np.searchsorted(cuts, v)
    with open(out / "trees.csv", "w") as f:
        f.write("X,Y,Z,Species,Scale,Hue,Yaw\n")
        for t, z, a, k in zip(trees, tz, yaw, palette):
            sp = t["species"]
            if sp == "broadleaf":
                sp += "_" + AUTUMN_PALETTES[k]
            f.write(f"{t['x'] * 100:.0f},{t['z'] * 100:.0f},{z * 100:.0f},{sp},{t['scale']:.3f},{t['hue']:.3f},{a:.0f}\n")

    # roadside rocks and shrubs, placed like trees (TreeField, same columns)
    half = meta["half"]
    water_lvl = bilinear(np.nan_to_num(grid(ex / "water.f32", meta["na"]), nan=-1e9), -half, meta["a_step"], xs, xs)
    props = roadside_props(road, h, xs, road_dist, weights, water_lvl, zip(trees["x"], trees["z"]),
                           meta["road_half_width"], seed)
    del water_lvl
    with open(out / "props.csv", "w") as f:
        f.write("X,Y,Z,Species,Scale,Hue,Yaw\n")
        for x, z, y, kind, k, a in props:
            f.write(f"{x * 100:.0f},{z * 100:.0f},{y * 100:.0f},{kind},{k:.3f},0,{a:.0f}\n")
    timber_fences(out)
    counts = {}
    for p in props:
        k = p[3].rstrip("0123456789")
        counts[k] = counts.get(k, 0) + 1
    print(f"roadside props: {counts}")
    # the ground under some props, painted before the layers are written (so no grass grows there)
    stamp_props(weights, props, xs)
    w8 = to_u8_weights(weights)
    for name in LAYERS:
        png(out / "layers" / f"{name}.png", w8[name], 8)

    # water: vertices in cm, Unreal axes; triangles reversed, since swapping y and z flips the winding
    wv = np.fromfile(ex / "water_verts.f32", dtype="<f4").reshape(-1, 3)
    wt = np.fromfile(ex / "water_tris.i32", dtype="<i4").reshape(-1, 3)
    (np.stack([wv[:, 0], wv[:, 2], wv[:, 1]], axis=1) * 100.0).astype("<f4").tofile(out / "water_verts.f32")
    wt[:, ::-1].astype("<i4").tofile(out / "water_tris.i32")

    # Unreal landscape scale: X/Y in cm per quad; Z so that 65535 spans zmin..zmax
    # (a Z scale of 100 covers 512 m: -256..+256 m around the actor)
    zscale = (zmax - zmin) / 512.0 * 100.0
    zloc = (zmin + zmax) / 2.0 * 100.0
    info = {
        "seed": seed,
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
        "road_shoulder_m": ROAD_SHOULDER,
        "grass_clumps": {k: [f"grass_{k}_verts.f32", f"grass_{k}_tris.i32", f"grass_{k}_uvs.f32"] for k in GRASS_KINDS}, "road_half_width_m": meta["road_half_width"], "road_length_m": meta["road_length"],
        "trees": "trees.csv", "tree_count": int(len(trees)), "props": "props.csv",
        "water_verts": "water_verts.f32", "water_tris": "water_tris.i32", "bridges": "bridges", "fences": "fences",
        "sun_pitch": meta["sun_pitch"], "sun_yaw": meta["sun_yaw"],
        "sun_dir_unreal": [meta["sun_dir"][0], meta["sun_dir"][2], meta["sun_dir"][1]],
    }
    (out / "landscape.json").write_text(json.dumps(info, indent=2))

    # top-down check picture of the paint layers (same colours as a rough map)
    colours = {"Grass": (120, 150, 70), "Forest": (70, 60, 35), "Heath": (165, 140, 85), "Wet": (85, 110, 60),
               "Rock": (130, 125, 118), "Scree": (150, 140, 125), "Dirt": (150, 120, 85), "Snow": (240, 242, 248),
               "Bed": (110, 95, 75)}
    pic = sum(w8[k][..., None].astype(np.float64) * np.array(colours[k]) for k in LAYERS) / 255.0
    water_px = ~np.isnan(bilinear(grid(ex / "water.f32", meta["na"]), -meta["half"], meta["a_step"], xs, xs))
    pic[water_px] = (50, 110, 200)
    shade = np.clip(1.0 + np.gradient(h, axis=1) * 0.6 - np.gradient(h, axis=0) * 0.3, 0.6, 1.3)
    pic = np.clip(pic * shade[..., None], 0, 255)[::4, ::4].astype(np.uint8)
    write_rgb(out / "preview.png", pic)
    print(f"wrote {out}  (heights {zmin}..{zmax} m, {len(trees)} trees, Z scale {zscale:.2f})")


def write_rgb(path, rgb):
    h, w, _ = rgb.shape
    raw = b"".join(b"\x00" + rgb[y].tobytes() for y in range(h))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)))
        f.write(chunk(b"IDAT", zlib.compress(raw, 6)))
        f.write(chunk(b"IEND", b""))


if __name__ == "__main__":
    sys.exit(main())
