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
- the road ribbon and grass clumps (riverlands_prep), trees.csv, rocks.csv, bats.csv in Unreal
  axes (X = x, Y = z, Z = y, cm); props.csv (Fab torches, lamp posts, jack-o'-lanterns where
  Godot's torches, braziers and wall brackets stood), fires.csv and the flame cards from them;
  the castle and the wayside crosses as mesh buffers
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
MESHES = ["castle_stone", "castle_roof", "castle_glow", "fixtures"]   # fixtures: the wayside crosses

# Fire on Fab models (trans_build.py places them from props.csv). The standing torch is the
# Megascans medieval library torch (1.83 m, a cage on a tripod), the castle braziers the same
# larger, the gate brackets become the medieval lamp post (a stone pillar, a lantern hanging
# 75 cm out on its -Y side). Heights in m of the model before scaling.
TORCH_SCALE = 1.25         # 2.3 m: Godot's torch flame sat at 2.45 m
BRAZIER_SCALE = 1.4
TORCH_FUEL_M = 1.62        # the fire's base in the torch's cage (cage 1.53..1.83 m)
LAMP_ARM_M, LAMP_FIRE_M = 0.75, 1.62   # the lantern: out along -Y, and its candle's height
LAMP_OFF_WALL_M = 0.45
# flame cards: the flipbook cell's height in m (the flame fills ~half of it) and where the
# flame's base sits in the cell (fraction from the bottom)
FLAME_CELL_M = {0: 1.2, 1: 1.25, 2: 0.32}   # torch, brazier, lantern candle
FLAME_BASE = {0: 0.06, 1: 0.12, 2: 0.06}
FLAME_SLOT = {0: 0, 1: 1, 2: 0}               # 0: the torch flipbook, 1: the bonfire one
FIRE_ABOVE_M = {0: 0.3, 1: 0.45, 2: 0.08, 3: 0.0}   # the light, over the flame's base
# a jack-o'-lantern's candle light (fires.csv kind 3, no flame card): just in front of the carved
# face, so the shell doesn't swallow it when it's one of the shadowed lights
PUMPKIN_LIGHT_UP_M, PUMPKIN_LIGHT_OUT_M = 0.18, 0.3
# jack-o'-lanterns by the wayside crosses and at the outer gate: (model, scale to ~40 cm)
# (model, scale to ~40 cm, which way its carved face looks: degrees in the model's XY; all four
# +Y, measured from where the outer shell has its holes)
PUMPKINS = [("TripoPumpkin", 0.45, 90.0), ("KitPumpkin1", 1.2, 90.0), ("EvilPumpkin1", 0.7, 90.0), ("LoonyPumpkin1", 1.0, 90.0)]


def facing(k, to_x, to_y, rng):
    """The yaw that turns pumpkin k's face towards (to_x, to_y) (Unreal axes), give or take."""
    return math.degrees(math.atan2(to_y, to_x)) - PUMPKINS[k][2] + rng.uniform(-30, 30)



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


BAT_SPAN_M = (0.25, 0.45)
THUNDER_RATE = 44100
THUNDER_S = 16.0
THUNDER_KM = [1.6, 2.2, 3.2, 4.2, 5.5, 6.8]   # the six clips, near to far (the storm picks by distance)
THUNDER_SEED = 1507                            # the clips' own seeds from here: the same storm in Godot
SOUND_MS = 343.0


def _lowpass_fft(x, cutoff, order=2):
    """Butterworth-shaped low-pass in the frequency domain (no phase shift: fine for noise)."""
    f = np.fft.rfftfreq(len(x), 1 / THUNDER_RATE)
    return np.fft.irfft(np.fft.rfft(x) / np.sqrt(1 + (f / cutoff) ** (2 * order)), len(x))


def _highpass_fft(x, cutoff, order=2):
    f = np.fft.rfftfreq(len(x), 1 / THUNDER_RATE)
    g = (f / cutoff) ** order / np.sqrt(1 + (f / cutoff) ** (2 * order))
    return np.fft.irfft(np.fft.rfft(x) * g, len(x))


def _channel(rng, dist_m):
    """A lightning channel as points (m, listener at the origin): a tortuous leader from the
    ground strike up to the cloud base, a couple of branches, and a long run inside the cloud."""
    yaw = rng.uniform(-0.6, 0.6)
    ground = np.array([math.cos(yaw) * dist_m, math.sin(yaw) * dist_m, 0.0])
    top = rng.uniform(2500.0, 4000.0)

    def walk(start, goal, step, n_max):
        pts, p = [start], start.copy()
        d = (goal - start) / np.linalg.norm(goal - start)
        for _ in range(n_max):
            to = goal - p
            if np.linalg.norm(to) < step * 2:
                break
            # tortuous: the direction wanders (~16 degrees a step), pulled towards the goal
            d = d + rng.normal(0, 0.32, 3) + 0.25 * to / np.linalg.norm(to)
            d /= np.linalg.norm(d)
            p = p + d * step
            pts.append(p.copy())
        return np.array(pts)

    main = walk(ground, ground + [rng.uniform(-800, 800), rng.uniform(-800, 800), top], 6.0, 4000)
    parts = [main]
    for _ in range(rng.integers(2, 5)):
        s = main[rng.integers(len(main) // 4, len(main))]
        tip = s + [rng.uniform(-900, 900), rng.uniform(-900, 900), -rng.uniform(300, 1500)]
        tip[2] = max(tip[2], 50.0)
        parts.append(walk(s, tip, 6.0, 400))
    cloud = main[-1]
    for _ in range(rng.integers(1, 3)):   # inside the cloud: long and mostly level
        ang = rng.uniform(0, 2 * math.pi)
        far = cloud + [math.cos(ang) * rng.uniform(2000, 5000), math.sin(ang) * rng.uniform(2000, 5000), rng.uniform(-300, 600)]
        parts.append(walk(cloud, far, 8.0, 1200))
    return parts


def thunder(path, seed, dist_km):
    """thunder_samples as a stereo 16-bit WAV."""
    import wave
    pcm = (thunder_samples(seed, dist_km).T * 0.92 * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(THUNDER_RATE)
        w.writeframes(pcm.tobytes())


def thunder_samples(seed, dist_km):
    """Thunder from a physical model (after Ribner & Roy): every few metres of a tortuous
    channel sends out an N-wave; they reach the listener spread over seconds by their distance,
    loudest from stretches square-on to the listener (the claps), muffled by the air the further
    they came. Then the valley's echoes. Stereo (2, n) in -1..1 at THUNDER_RATE, starting at
    the first sound. Godot's storm plays the same clips (world/godot/tools/thunder_clips.py)."""
    rng = np.random.default_rng(seed)
    n = int(THUNDER_RATE * THUNDER_S)
    parts = _channel(rng, dist_km * 1000.0)
    seg_mid, seg_dir, seg_len = [], [], []
    for pts in parts:
        d = np.diff(pts, axis=0)
        seg_mid.append(pts[:-1] + d / 2)
        seg_len.append(np.linalg.norm(d, axis=1))
        seg_dir.append(d / seg_len[-1][:, None])
    mid, dirs, ln = np.concatenate(seg_mid), np.concatenate(seg_dir), np.concatenate(seg_len)
    ear = np.array([0.0, 0.0, 1.5])
    to = mid - ear
    r = np.linalg.norm(to, axis=1)
    cos_a = np.abs((dirs * to).sum(1) / r)
    # a line segment radiates broadside: a narrow lobe square-on to its length
    lobe = np.exp(-(cos_a ** 2) / 0.04) + 0.08
    # the leader to ground is the loud return stroke, the cloud's channels weaker
    stroke = np.concatenate([np.full(len(p) - 1, 1.0 if k == 0 else (0.6 if p[-1][2] < p[0][2] else 0.35))
                             for k, p in enumerate(parts)])
    amp = stroke * lobe * ln / r * rng.lognormal(0, 0.35, len(r))
    t_arr = (r - r.min()) / SOUND_MS + 0.03
    keep = t_arr < THUNDER_S - 1.0
    t_arr, amp, r = t_arr[keep], amp[keep], r[keep]
    # distance bands, each muffled by its air (high frequencies die off with distance)
    out = np.zeros((2, n))
    edges = np.quantile(r, np.linspace(0, 1, 7))
    for b in range(6):
        sel = (r >= edges[b]) & (r <= edges[b + 1])
        if not sel.any():
            continue
        rk = r[sel].mean() / 1000.0
        cut = 2600.0 / rk ** 1.35
        group = rng.integers(0, 5, sel.sum())   # N-waves of five lengths: one length rings as a comb
        for ch in range(2):
            band = np.zeros(n)
            # each ear a hair different (the sound came round trees and hills): stereo width
            jit = rng.normal(0, 0.0015, sel.sum())
            idx = np.clip(((t_arr[sel] + jit) * THUNDER_RATE).astype(int), 0, n - 1)
            a = amp[sel] * (1.0 + 0.25 * rng.choice([-1.0, 1.0], sel.sum()))
            for gk in range(5):
                imp = np.zeros(n)
                g = group == gk
                np.add.at(imp, idx[g], a[g])
                # the N-wave: a few ms, longer the further it has travelled (it stretches)
                m = int(rng.uniform(0.002, 0.006) * (1 + 0.15 * rk) * THUNDER_RATE)
                band += np.convolve(imp, np.linspace(1, -1, m))[:n]
            out[ch] += _lowpass_fft(band, cut, 3)
    # the valley: a few late echoes off the slopes, then a long diffuse tail
    for ch in range(2):
        dry = out[ch].copy()
        for _ in range(rng.integers(3, 6)):
            d = int(rng.uniform(0.6, 3.5) * THUNDER_RATE)
            g = rng.uniform(0.15, 0.4)
            out[ch][d:] += g * _lowpass_fft(dry, 700.0)[:n - d]
        tail = rng.standard_normal(int(5.0 * THUNDER_RATE)) * np.exp(-np.arange(int(5.0 * THUNDER_RATE)) / (1.6 * THUNDER_RATE))
        wet = np.fft.irfft(np.fft.rfft(dry, 2 * n) * np.fft.rfft(_lowpass_fft(tail, 500.0), 2 * n), 2 * n)[:n]
        out[ch] += 0.5 * wet / (np.abs(wet).max() + 1e-9) * np.abs(dry).max()
        out[ch] = _highpass_fft(out[ch], 28.0)
    out /= np.abs(out).max() + 1e-9
    out = np.tanh(out * 1.8) / np.tanh(1.8)   # a little compression, like a recording
    t = np.arange(n) / THUNDER_RATE
    out *= np.minimum(1.0, (THUNDER_S - t) / 2.5)   # fade the tail
    return out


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


MOON_MAP_URL = "https://svs.gsfc.nasa.gov/vis/a000000/a004700/a004720/lroc_color_poles_2k.tif"   # NASA LRO, public domain
MOON_PX = 1024
MOON_CONTRAST = 1.3
MOON_SATURATION_CUT = 0.3


def moon_texture(path):
    """The moon's near side, as seen from Earth (north up), from NASA's LRO colour map
    (equirectangular, downloaded once into Generated/_cache): an orthographic projection into an
    RGBA disc, the alpha its antialiased edge, a touch of limb darkening. Needs Pillow (the map
    is an LZW TIFF). Returns False when it can't be had: the build then keeps a plain disc."""
    import urllib.request
    try:
        from PIL import Image
    except ImportError:
        print("moon: no Pillow, plain disc")
        return False
    cache = GENERATED / "_cache" / "lroc_color_poles_2k.tif"
    if not cache.exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        try:
            urllib.request.urlretrieve(MOON_MAP_URL, cache)
        except OSError as e:
            print(f"moon: can't download the LRO map ({e}): plain disc")
            return False
    src = np.asarray(Image.open(cache).convert("RGB"), dtype=np.float32) / 255.0
    h, w, _ = src.shape
    s = (np.arange(MOON_PX) + 0.5) / MOON_PX * 2 - 1
    x, y = np.meshgrid(s, -s)   # x right, y up
    r2 = x * x + y * y
    z = np.sqrt(np.clip(1 - r2, 0, 1))
    lat = np.arcsin(np.clip(y, -1, 1))
    lon = np.arctan2(x, z)   # 0 at the centre of the near side
    u = (lon / (2 * np.pi) + 0.5) * w
    v = (0.5 - lat / np.pi) * h
    # bilinear
    u0, v0 = np.floor(u - 0.5).astype(int), np.floor(v - 0.5).astype(int)
    fu, fv = (u - 0.5 - u0)[..., None], (v - 0.5 - v0)[..., None]
    g = lambda a, b: src[np.clip(b, 0, h - 1), a % w]
    rgb = (g(u0, v0) * (1 - fu) + g(u0 + 1, v0) * fu) * (1 - fv) + (g(u0, v0 + 1) * (1 - fu) + g(u0 + 1, v0 + 1) * fu) * fv
    # the map is flat; the moon seen at night has darker seas against bright highlands
    lum = rgb.mean(-1, keepdims=True)
    rgb = np.clip(lum.mean() + (rgb - lum.mean()) * MOON_CONTRAST, 0, 1) * (1 - MOON_SATURATION_CUT) + \
        np.clip(lum.mean() + (lum - lum.mean()) * MOON_CONTRAST, 0, 1) * MOON_SATURATION_CUT
    rgb *= (0.82 + 0.18 * z)[..., None]          # the full moon darkens only a little at the limb
    # the edge antialiased, and clear 2 px inside the border: the clamped texture repeats its
    # border pixels outwards (they drew a cross through the sky)
    edge = np.clip((1 - np.sqrt(r2)) * MOON_PX / 2 - 2.0, 0, 1)
    rgba = np.concatenate([rgb * edge[..., None], edge[..., None]], -1)   # black outside the disc
    Image.fromarray((np.clip(rgba, 0, 1) * 255).astype(np.uint8), "RGBA").save(path)
    return True


def srgb_u8(lin):
    """Linear 0..1 -> the byte Unreal reads back as that value (vertex colours are sRGB)."""
    lin = np.clip(lin, 0, 1)
    s = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - 0.055)
    return np.round(s * 255).astype(np.uint8)


def u(v):
    """Godot (x, y, z) m -> Unreal (X, Y, Z) cm."""
    return np.array([v[0], v[2], v[1]]) * 100.0


def fire_props(ex, out, h, xs, road, seed):
    """props.csv (ATreeField's columns, the scale on the model's own size), fires.csv for AFireField, and the flame
    cards: one quad per fire at its base, X across, the material turns it to the camera."""
    rng = np.random.default_rng(seed + 2100)
    fx = np.genfromtxt(ex / "fixtures.csv", delimiter=",", names=True, dtype=None, encoding="utf-8")
    godot_fires = np.genfromtxt(ex / "fires.csv", delimiter=",", names=True)
    ground = lambda gx, gz: float(rp.sample_core(h, xs, np.array([gx]), np.array([gz]))[0])
    road_xz = road[:, [0, 2]]
    props, fires = [], []   # fires: (Unreal base cm, kind)
    glows = []              # jack-o'-lantern lights: Unreal cm

    def pumpkin_light(x, y, z, look):
        d = np.asarray(look[:2], float) / max(np.hypot(*look[:2]), 1e-6)
        glows.append(np.array([x + d[0] * PUMPKIN_LIGHT_OUT_M * 100, y + d[1] * PUMPKIN_LIGHT_OUT_M * 100,
                               z + PUMPKIN_LIGHT_UP_M * 100]))
    for r in fx:
        m = np.array([[r["m00"], r["m01"], r["m02"]], [r["m10"], r["m11"], r["m12"]], [r["m20"], r["m21"], r["m22"]]])
        o = np.array([r["ox"], r["oy"], r["oz"]])
        if r["part"] in ("torch", "brazier"):
            s = (TORCH_SCALE if r["part"] == "torch" else BRAZIER_SCALE) * m[1, 1]
            p = u(o)
            props.append(("torch", "lib", *p, rng.uniform(0, 360), s))
            fires.append((p + [0, 0, TORCH_FUEL_M * s * 100], 0 if r["part"] == "torch" else 1))
        else:   # a wall bracket: its local -z points out of the wall
            out_dir = -m[:, 2] / np.linalg.norm(m[:, 2])
            base = o + out_dir * LAMP_OFF_WALL_M
            base[1] = ground(base[0], base[2])
            # the lantern towards the road (through the gate)
            kr = np.argmin(((road_xz - base[[0, 2]]) ** 2).sum(1))
            d = road_xz[kr] - base[[0, 2]]
            arm = np.array([d[0], 0.0, d[1]]) / max(np.hypot(*d), 1e-6)
            au = u(arm) / 100.0
            yaw = math.degrees(math.atan2(au[0], -au[1]))   # the model's -Y onto the arm
            p = u(base)
            props.append(("lamp", "lamp", *p, yaw, 1.0))
            fires.append((p + au * LAMP_ARM_M * 100 + [0, 0, LAMP_FIRE_M * 100], 2))
            if rng.random() < 0.7:
                side = np.cross([0, 0, 1], au)
                q = p + side * rng.choice([-1, 1]) * 70 + au * -30
                k = rng.integers(len(PUMPKINS))
                q[2] = ground(q[0] / 100, q[1] / 100) * 100
                tg = road_xz[min(kr + 1, len(road_xz) - 1)] - road_xz[max(kr - 1, 0)]
                look = au[:2] - 0.9 * np.array([tg[0], tg[1]]) / max(np.hypot(*tg), 1e-6)
                props.append(("pumpkin", PUMPKINS[k][0], *q, facing(k, look[0], look[1], rng), PUMPKINS[k][1]))
                pumpkin_light(*q, look)
    # the wayside crosses keep Godot's lantern (baked with the cross); a pumpkin or two at the foot
    for g in godot_fires:
        if int(g["kind"]) != 2:
            continue
        base = np.array([g["x"], g["y"] - 0.3 * 0.45, g["z"]])
        fires.append((u(base), 2))
        # on the verge between the cross and the road, out of the tall grass
        k = np.argmin(((road_xz - [g["x"], g["z"]]) ** 2).sum(1))
        d = road_xz[k] - [g["x"], g["z"]]
        to_road = d / max(np.hypot(*d), 1e-6)
        along = np.array([-to_road[1], to_road[0]])
        # faces towards the road and back down it, at the riders coming (the route's direction)
        tangent = road_xz[min(k + 1, len(road_xz) - 1)] - road_xz[max(k - 1, 0)]
        look = to_road - 0.9 * tangent / max(np.hypot(*tangent), 1e-6)
        for side in rng.permutation([-1.0, 1.0])[:rng.integers(1, 3)]:
            q = np.array([g["x"], g["z"]]) + to_road * rng.uniform(1.0, 1.5) + along * side * rng.uniform(0.4, 0.9)
            gx, gz = q
            k = rng.integers(len(PUMPKINS))
            props.append(("pumpkin", PUMPKINS[k][0], gx * 100, gz * 100, ground(gx, gz) * 100 - 3,
                          facing(k, look[0], look[1], rng), PUMPKINS[k][1]))
            pumpkin_light(gx * 100, gz * 100, ground(gx, gz) * 100 - 3, look)
    with open(out / "props.csv", "w") as f:
        f.write("X,Y,Z,Species,Scale,Hue,Yaw\n")   # ATreeField's columns: Species is the model
        for kind, model, x, y, z, yaw, s in props:
            f.write(f"{x:.1f},{y:.1f},{z:.1f},{model},{s:.3f},0,{yaw:.1f}\n")
    with open(out / "fires.csv", "w") as f:
        f.write("X,Y,Z,Kind\n")
        for p, kind in fires:
            q = p + [0, 0, FIRE_ABOVE_M[kind] * 100]
            f.write(f"{q[0]:.1f},{q[1]:.1f},{q[2]:.1f},{kind}\n")
        for q in glows:
            f.write(f"{q[0]:.1f},{q[1]:.1f},{q[2]:.1f},3\n")
    # flame cards
    verts, uvs, cols, tris, groups = [], [], [], [], []
    for p, kind in fires:
        cell = FLAME_CELL_M[kind] * rng.uniform(0.9, 1.1) * 100
        b = len(verts)
        bottom = p[2] - FLAME_BASE[kind] * cell
        phase, mirror = rng.random(), float(rng.random() < 0.5)
        for uu, vv in ((0, 0), (1, 0), (1, 1), (0, 1)):
            verts.append((p[0] + (uu - 0.5) * cell, p[1], bottom + vv * cell))
            uvs.append((uu, vv))
            cols.append((cell / 200.0, phase, mirror, 1.0))
        tris += [(b, b + 2, b + 1), (b, b + 3, b + 2)]
        groups += [FLAME_SLOT[kind]] * 2
    np.asarray(verts, "<f4").tofile(out / "flames_verts.f32")
    np.asarray(uvs, "<f4").tofile(out / "flames_uvs.f32")
    srgb_u8(np.asarray(cols)).tofile(out / "flames_colors.u8")
    np.asarray(tris, "<i4").tofile(out / "flames_tris.i32")
    np.asarray(groups, "<i4").tofile(out / "flames_groups.i32")
    np.tile(np.array([0, -1, 0], "<f4"), (len(verts), 1)).tofile(out / "flames_normals.f32")
    kinds = {k: sum(1 for x in props if x[0] == k) for k in ("torch", "lamp", "pumpkin")}
    print(f"fire: {kinds}, {len(fires)} flames, {len(glows)} pumpkin lights")
    return len(fires)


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
    fires = fire_props(ex, out, h, xs, road, seed)
    bats = np.genfromtxt(ex / "bats.csv", delimiter=",", names=True)
    # the scale is the wingspan in m (trans_build makes the bat 1 m across): life size, not Godot's
    spans = np.random.default_rng(seed + 2300).uniform(*BAT_SPAN_M, len(bats))
    with open(out / "bats.csv", "w") as f:
        f.write("X,Y,Z,Scale,Radius,Speed,Height,Phase\n")
        for b, span in zip(bats, spans):
            f.write(f"{b['x'] * 100:.0f},{b['z'] * 100:.0f},{b['y'] * 100:.0f},{span:.3f},{b['radius'] * 100:.0f},"
                    f"{b['speed']:.4f},{b['height'] * 100:.0f},{b['phase']:.3f}\n")
    counts = {name: to_unreal_mesh(ex, out, name) for name in MESHES}
    windows = split_windows(out)
    moon = moon_texture(out / "T_Moon.png")
    (out / "sounds").mkdir(exist_ok=True)
    for k in range(len(THUNDER_KM)):
        thunder(out / "sounds" / f"Thunder_{k}.wav", THUNDER_SEED + k, THUNDER_KM[k])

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
        "thunder": [f"sounds/Thunder_{k}.wav" for k in range(len(THUNDER_KM))], "props": "props.csv", "moon_texture": "T_Moon.png" if moon else None,
        "flames": ["flames_verts.f32", "flames_tris.i32", "flames_uvs.f32", "flames_colors.u8", "flames_groups.i32"],
    }
    (out / "landscape.json").write_text(json.dumps(info, indent=2))
    print(f"wrote {out}  (heights {zmin}..{zmax} m, {len(trees)} trees, {len(rocks)} rocks, {fires} fires, "
          f"{len(bats)} bats, meshes {counts})")


if __name__ == "__main__":
    sys.exit(main())
