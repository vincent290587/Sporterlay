# Grass recipe

How the grass of Painted Fields (`--world=painted`) is built, and how to put the same grass
into any other world. The code is `scripts/worlds/painted/painted_blades.gd`
(`PaintedBlades`) and `shaders/painted_blades.gdshader`; the ground shader's tie-in is in
`shaders/painted_ground.gdshader`.

It follows *Procedural Grass in Ghost of Tsushima* (Eric Wohllaib, GDC 2021) on top of
[GodotGrass](https://github.com/2Retr0/GodotGrass) by Ethan Truong (MIT). **Keep
`third_party/godot_grass/` (its `LICENSE` and the note on what was taken) wherever this
code goes**: the MIT licence asks for it. Nothing in it comes from any game.

## The idea in one paragraph

Dense grass is drawn only around the camera, from a few small MultiMeshes reused as tiles
that jump along with the camera. The CPU never places a blade on the land: every tile
holds the same flat pattern of tuft positions, and the vertex shader looks up the land
under each tuft in baked textures (height, slope and colour; road distance on a finer map), then builds
each blade as a Bézier curve, shapes it by its clump, bends it in the wind, and drops it if
it is on the road, on rock, or not needed at this distance. The ground underneath is
shaded the colour the grass has from afar, so where the blades end nothing shows.

## What a world must provide

| Need | Why | In Painted Fields |
|---|---|---|
| A height grid (or any `height(x, z)`) | blades stand on it | `ValleyTerrain.heights`, `N`×`N` at `STEP` = 5 m |
| The road's centre line | no blades on the road, short ones on the verge | `route.points`, baked by `PaintedBlades._bake_road_map` into a 1 m map of exact distances (the terrain's 5 m `road_d`, blended between grid points, put the grass edge a metre or two off the road: blades on it in places, a bare strip in others) |
| Slope (normal y) | no blades on rock faces | `normal_at(x, z).y` |
| Ground colour (sRGB) | each blade takes the colour of the ground under it | `color_at(x, z, h, ny, 1e9)` (1e9: the green, not the road's dirt tint) |
| A ground shader you can edit | to match the grass from afar | `painted_ground.gdshader` |

Streamed worlds (`endless`) have no single grid: bake one map per ground tile, or one
moving map around the rider that is re-baked when the rider has moved half its size
(copy the map's origin into `map_origin` each time).

## Step by step: adding it to another world

1. **Generalise `PaintedBlades`.** Today it takes a `PaintedTerrain` and reads
   `ValleyTerrain.N/HALF/STEP`, `heights`, `road_d`, `normal_at`, `color_at`. Give it a
   small interface instead (e.g. `size`, `origin`, `step`, `height_at(x, z)`,
   `road_distance_at(x, z)`, `normal_at(x, z)`, `grass_color_at(x, z)`), or a callable per
   value, and move it to `scripts/common/` as e.g. `BladeGrass`. The shader needs no
   change.
2. **Bake the maps** (`_bake_maps()`): one `FORMAT_RGBAF` image with R = height, G = road
   distance (m from the road centre), B = normal y; one `FORMAT_RGBA8` image with the
   ground colour (sRGB; the shader declares it `source_color`). Texel *centres* sit on the
   grid points: `map_origin` is the world xz of texel (0, 0), `map_step` the spacing.
   Linear filtering then matches the ground mesh closely enough (a few cm).
3. **Add the node** once, after the ground: `parent.add_child(BladeGrass.new(land, route,
   ground_material))`. It finds the camera itself each frame (`get_viewport().
   get_camera_3d()`), so it works with the rider, `--cam=` and `--look=`.
4. **Tie in the ground shader.** Copy the block from `painted_ground.gdshader`: the
   uniforms `road_map`, `road_origin`, `road_step`, `road_clear`, `grass_tint`, and in
   `fragment()` the part that mixes the ground colour towards
   `mix(COLOR.rgb, painted, 0.35) * grass_tint` where the road distance is past
   `road_clear`. `PaintedBlades._init` copies the road map uniforms to the ground material.
   Without this the grass field has a visible rim when seen from above.
5. **Set the colours.** The blade colours come from the colour map: base
   `g * (0.3, 0.5, 0.22)`, tip `g * (1.2, 1.18, 0.75) + (0.07, 0.07, 0)`. A world with
   another palette (autumn, dry) only needs another colour map; tweak those two lines if
   the tips should be warmer or paler.
6. **Check** (see *Checking* below) from the road, from beside the road looking across,
   and from 25 m and 80 m up.

## The parts, and what each one fixed

### Tiles that follow the camera (from GodotGrass)
Two `Grid`s of `MultiMeshInstance3D`: 5 m tiles out to `SPLIT` (47 m), 20 m tiles out to
`RADIUS` (250 m). Each grid snaps to its own tile size when the camera crosses a tile, and
each tile is moved to the terrain height at its centre (the shader adds the rest). The
near grid draws blades closer than `SPLIT` to the camera and the far grid the rest
(`keep_from` / `keep_to` instance uniforms), so the two never double up. Big far tiles cut
the draw calls (a single 5 m grid out to 250 m would be ~7900 nodes). Every tile has a
`custom_aabb` ±30 m high, because the shader moves the blades vertically.

### Tufts, not single blades
Each instance is a tuft of 3 blades fanned out in different directions (yaw, small root
offset and height scale per blade in `CUSTOM0`). Single blades all leaning the same way
left the ground showing between them; tufts cover it. Past `FINE_TO` (35 m) a tuft is one
coarse blade, widened 3× to keep the cover.

### Bézier blades (from the talk)
The mesh only says where a vertex is along the blade (`UV.y`: 1 root, 0 tip, rows closer
together towards the tip) and which side (`UV.x`). The shader builds a cubic Bézier from
height, tilt and bend: `p0` root, `p1` straight up at 0.45 h, `p3` the tip leaning by the
tilt, `p2` between them lifted by the bend. Fine blades have 15 vertices (7 rows + tip),
coarse ones 7 (3 + tip). Width tapers as `(1 - t)^0.7`.

### Clumps (from the talk)
Voronoi cells (`clump_size` 1.6 m, 3×3 search in the shader). A clump shares height (mixed
40 % with the blade's own), tilt, how much its blades face away from its centre (up to
55 %), a pull towards its centre (up to 15 %) and a slight tint. A stronger pull (35 %) or
clump-only heights made blocky patches with ground between them: keep them mild.

### Wind (after the talk)
One steady direction for the field (`wind_dir`). Gusts are bands of a smooth noise (two
octaves of value noise with quintic easing; the lattice is a 64×64 texture of random values,
read at `i + quintic(f)` so the hardware's bilinear filter does the smooth interpolation in
one fetch: hashing the four corners in the shader cost ~1 ms more), travelling downwind at
`gust_speed` (4 m/s), `gust_length` (8 m) along the wind and `gust_width` (22 m) across
it, so they sweep over the field. A gust turns blades towards the wind, leans the tip
control point (up to `gust_lean`, 0.9 rad), and turns the blade's upper part pale (`gust_white`, `gust_sheen`), which is
what makes the bands read from afar. A small flutter rides along with the bands, nearly in
step between neighbours.

What went wrong before, so it doesn't come back:
- A bilinear noise texture scrolled under the blades: each blade's lean speed jumped at
  every texel the gusts crossed, which looked like stutter (worse the slower the gusts).
- Every blade bobbed with its own frequency and phase: the field looked alive, not windy.
- Anything phased by `dot(world position, wind direction)` with a turning wind moves
  faster the further from the origin; keep the direction fixed (or work in local
  coordinates).

It only shows in motion and in real time: judge it in a ride, not a still or a
fixed-rate `--write-movie` clip (which hides stutter).

### Level of detail without rings
The area density the field wants is `min(1, (FULL_DENSITY_TO / d) ^ DENSITY_FALL)` with
15 m and 1.3. Tiles come in a few density levels (`LEVELS`, tufts per row); each takes the
lowest that still holds what its nearest point wants, and every blade keeps or drops itself
by its own hash against `want / tile_density`. So density falls smoothly with no ring
jumps, and a blade that is dropped stays dropped while the camera moves (its hash is tied to
its world position). Kept blades widen by `1 / sqrt(want)` (capped at `max_widen` 9) to keep
the cover.

The first version (12 m, exponent 1.6, out to 100 m) emptied the field too fast; seen from
25 m up there was almost no grass. Keep the fall gentle and the radius large.

### The edge: blades drop out, they don't sink
Over the last 35 m (`fade_start`..`fade_end`) blades drop out one by one. An earlier version
sank them into the ground there while GodotGrass's view-distance widening stretched them to
~7 m: flat slivers that caught the sun and glittered in a line (with bloom). Never flatten
a widened blade.

### Far shading
`near_k = exp(-dist * 0.008)`: with distance the normals turn towards the ground's, the
specular fades, and the colour moves partly (65 %) towards `g * 0.78`, the colour the
ground shader uses under grass. A faster fall (0.03) made the distant grass blend into the
ground completely, which read as "no distant grass".

### Light
GodotGrass's light: `pow(4, N·L) / 4` (never 0, fakes bounce light) plus a subsurface term
when looking towards the sun, times **0.55** to match our toon ground (GodotGrass has no
1/π; with 1/π the grass was much darker than the ground). Blades cast no shadows
(expensive) but receive them.

## Parameters

| Where | Name | Value | Does |
|---|---|---|---|
| `PaintedBlades` | `BLADES_PER_M` | 10 | tufts per metre of row at density 1 (100 tufts/m², 300 blades/m² near) |
| | `TUFT_BLADES` | 3 | blades per near tuft |
| | `FULL_DENSITY_TO` / `DENSITY_FALL` | 15 m / 1.3 | density curve |
| | `FINE_TO` | 35 m | fine 3-blade tufts inside, single coarse blades outside |
| | `RADIUS` / `FADE` | 250 / 35 m | where grass ends, and over how much |
| | `NEAR_TILE` / `FAR_TILE` / `SPLIT` | 5 / 20 / 47 m | the two grids |
| | `LEVELS` | 1.0 … 0.13 | tile density levels (tufts per row, relative) |
| shader | `blade_height` | 1.0 | blades are 0.5-0.95 m × clump × blade × verge |
| | `clump_size` | 1.6 m | Voronoi cell size |
| | `wind_speed` | 1.0 | overall wind strength |
| | `wind_dir` | (0.94, 0.34) | where the wind blows to; keep it fixed |
| | `gust_speed` / `gust_length` / `gust_width` | 4 m/s / 8 m / 22 m | the gust bands |
| | `gust_lean` | 0.9 rad | how far a full gust tips the blades downwind |
| | `gust_white` / `gust_sheen` | 0.25 / pale green | how pale a gust turns the blades |
| | `road_clear` | road half width + 0.1 | no blades inside; verge blades shorter for 2.5 m |
| | slope cut | normal y > 0.76-0.80 | no blades on rock |
| ground shader | `grass_tint` | 0.78 | ground under grass: the grass's far colour |

## Checking

In the cloud (llvmpipe), with the 250 m field, one `--shot` takes ~16 minutes: run with a
timeout of at least 1700 s, one or two at a time. Views that showed every problem so far:

```
--world=painted --at=900                                   # rider view
--world=painted --at=300 --look=70 --pitch=-6              # across the field from the road
--world=painted --at=900 --cam=40,25,600,200,0,420         # 25 m up: the far field and its edge
--world=painted --at=900 --cam=-50,80,700,250,0,400        # 80 m up
```

What to look for: ground showing between blades (needs tufts or more density), patches with
bare ground between them (clump pull too strong), a rim or glitter line where the grass
ends, distant grass vanishing (density falling too fast, or far shading too strong), grass
on the road or on rock faces, blades floating or sunk (map origin off by half a texel).

## Cost

Roughly 1.2 M tufts are drawn at full radius, ~0.7 M fine blades near and ~1 M coarse ones
far. Frame rate was out of scope for Painted Fields and is unmeasured on the Sports PC. To
make it cheaper, in order of effect: a smaller `RADIUS`, a steeper `DENSITY_FALL`, a
smaller `FINE_TO`, fewer `TUFT_BLADES`; or hook the radius to the `Lod` manager
(`Lod.add_param`) so it shrinks under load.
