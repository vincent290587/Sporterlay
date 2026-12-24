# Sporterlay World (Unreal Engine 5 experiment)

A first-person ride through an Unreal level. Sporterlay only **sends power**. The world
works out speed with its own physics: gravity on the road's grade, rolling resistance, air
drag and inertia. Nothing goes back to the trainer, so ERG, gears and Sporterlay's own
speed and distance don't change. Climbs slow you down on screen, but the trainer won't get
harder.

```
Sporterlay ──UDP 127.0.0.1:47810, 4 Hz──▶ USporterlayLink ──▶ ARiderPawn ──▶ follows ARideRoute
            {"v":1,"power":245}             (latest W,          (physics,        (spline + road,
                                             0 W after 2 s)      camera)          grade from it)
```

## Setup

1. Install Unreal Engine 5.6 or newer (Epic Games Launcher on Windows). Installing the
   editor also installs the C++ toolchain (Visual Studio 2022 with "Game development with
   C++").
2. Right-click `SporterlayWorld.uproject` → *Generate Visual Studio project files*, then
   open the `.uproject` and let it build the module. If your engine isn't 5.6, change
   `EngineAssociation` or pick it in *Switch Unreal Engine version*.
3. Make a level: *File → New Level → Open World* (or *Basic*). Sculpt a Landscape, or
   download one from Fab (*Window → Fab*, Quixel Megascans are free) and dress it with
   Megascans foliage and rocks. Lumen, virtual shadow maps and TSR are already enabled in
   `Config/DefaultEngine.ini`.
4. Drag a **RideRoute** into the level (Place Actors, search for "RideRoute"). Then either
   - edit its spline points in the viewport (Alt-drag a point to add one), then click
     **Snap To Ground**, or
   - set **GPX File** and click **Import GPX**. Turn off *Use GPX Elevation* to put the
     track on your landscape instead of on its real elevation profile.
   A track that ends where it starts becomes a loop. The road surface is the engine cube
   stretched along the spline. Set **Road Mesh / Road Material** to a road kit from Fab,
   or clear Road Mesh if the landscape already has a road.
5. Make the level the default map (*Project Settings → Maps & Modes*). The game mode is
   already set: it spawns a **RiderPawn**, which rides the first RideRoute in the level.
6. In Sporterlay: tray → *Extras* → *Virtual world* → *World* → **Riverlands (Unreal)** or
   **Transylvania (Unreal)**, then *Start the virtual world*: it runs the level with
   `-game -port=<world_port>` in a packaged build under `world/unreal/build/`, or else the
   Unreal editor (*Choose the Unreal program…* if it isn't found), and sends power to it. Or
   press Play in the editor with *Send power to the virtual world* on. The corner text shows
   `W  km/h  grade  km  [Sporterlay]` once power arrives.

On Linux, `--demo` Sporterlay sends demo power too.

**Space** or **M** (or the *Mark this spot* Click button in Sporterlay) marks the spot to fix
later, like the Godot world: a screenshot in `SporterlayWorld/Saved/Marks/` and a line in its
`marks.txt` with the map, the distance and the command line that rides back to it (`-at=`).

## Tuning

`Config/DefaultGame.ini`, `[/Script/SporterlayWorld.RiderPawn]`: `TotalMassKg` (rider +
bike), `CdA`, `Crr`, `AirDensity`, `DrivetrainEfficiency`. The defaults are a gravel bike on
50-55 mm tyres (86 kg, CdA 0.39, Crr 0.010, as Godot's `rider.gd`), capped at 38 km/h
(`MaxSpeed` in `RiderPawn.cpp`): 250 W gives ~32 km/h flat, 18 km/h at 4 %, 11 km/h at 8 %. The port must match Sporterlay's `world_port` (settings.json, default 47810).

On the pawn (place one in the level to edit it, or subclass it in Blueprint): `EyeHeight`,
`LaneOffset` (keep right), `LookAhead` (how far ahead the camera aims). On the route:
`GradeWindow` (grade measured over ±15 m), `SegmentLength`, `RoadWidth`.

## Riverlands

The Godot autumn river basin as `/Game/Riverlands/Riverlands` (the default map):

    sh tools/riverlands_trees.sh        # once: the PVE tree models
    sh tools/riverlands_build.sh [seed] # prep (runs the Godot export) + headless build, ~5 min

After regrowing a model (`riverlands_trees.sh <model>`), run `tools/refresh_levels.py` in the
editor (`-ExecutePythonScript=`, headless, ~3 min) rather than rebuilding: tree fields bake their
instance scales from the mesh bounds, so the levels would place a regrown model at the old
model's size.

The trees are PVE models (`riverlands_trees.py`) in Godot's autumn colours: prep sorts the
broadleaves along Godot's hue noise (±0.25 at random per tree) into `broadleaf_green/yellow/
orange/red`, 10/40/25/25 % (`AUTUMN_SHARES`; Godot's own bins left 2 % red), and the build
recolours their leaves (`AUTUMN_LEAVES`): the PVE leaf material greyed (`BaseColor Controls
Leaves` is saturation, brightness, gamma), then tinted, with a saturated glow through the
leaves so trees against the sun stay gold instead of brown. Birches are gold, twisted trees red.

Water: prep cuts the river and lake beds again at 1 m (`carve_beds()`: from the waterline down
over a few metres to Godot's depth for that catchment, 0.8-3 m; the shoreline stays put) and
paints them with the Bed layer (river bank rocks, no grass). The water is translucent, clear at the shore and
dark with depth (`water_material()`). Bridges (`bridges()` in both scripts) are built along the
road where Godot flags one: a timber deck, stringers, kerbs and railings that follow the road's
curve, stone piers every 12 m where the ground is well below, and stone abutments at the ends. The
roadside fences are short (2-4 bays of posts and two rails) in the same timber (`timber_fences()`):
the long scanned fences were dark wood seen in their own shade, black barriers from the road.

## Transylvania

The Godot world's dusk ride to the vampire's castle (`world/godot/scripts/worlds/transylvania`),
rebuilt in Unreal as `/Game/Transylvania/Transylvania`:

    sh tools/trans_build.sh [seed]     # prep (runs the Godot export) + headless build, ~5 min

- `tools/trans_prep.py`: the Godot export (`TransWorld.export_data`: heights, road, trees,
  rocks, fires, bats, the castle and the wayside crosses baked into meshes, where the torches,
  braziers and wall brackets stand) into 1 m landscapes, paint layers with Riverlands' layer
  names (dark heath, forest litter, mud in the misty hollows, scree on the crag), the props and
  flame cards, and six thunder clips (near to far).
- `tools/trans_build.py` (reuses `riverlands_build.py`): Godot's navy night sky on a sky dome
  (stars, the moon with seas, an afterglow), the moon as the light behind the castle, fixed
  dark exposure, haze and mist below the mist line; the castle (Megascans castle wall, mossy at
  its foot) with glowing windows, `AFireField` (32 flickering point lights follow the fires
  and jack-o'-lanterns nearest the camera, 4 with shadows), autumn beech, small dark-rust
  twisted trees and bare dead trees, mossy boulders, black
  pools, `ABatSwarm`.
- Fab models (local, git-ignored; `tools/fix_fab_assets.py` once after downloading): the
  Megascans medieval library torch on the climb and, larger, in the courtyard; the medieval
  lamp post by the gates; jack-o'-lanterns at the wayside crosses and the gates (their own
  material, the carved face glowing, and a dim candle light just in front of the face); the rigged bat in its bind pose as the swarm's static mesh
  (`UWorldTools::SkeletalMeshToBuffers`, the wings beaten by the material). Flames: the
  FreeFlameFx pack's filmed-fire flipbooks (`Content/F_FreeFlameFx_Pack`) on one card per fire,
  turned to the camera and played at a random point of the loop, the grey smoke cut out.
- Thunder: `ALightningStorm` strikes every 15-45 s 1.5-7 km away: a directional flash in
  2-4 pulses, the sky lights up towards the strike, a jagged bolt with branches, and the
  thunder after the time sound takes to arrive (capped at 9 s), quieter further off. The six
  clips (near to far, the storm picks by distance) come from a physical model in
  `trans_prep.thunder`: N-waves from every few metres of a tortuous channel (leader, branches,
  a long run in the cloud), spread in time by their distance, loudest square-on, muffled by the
  air, then the valley's echoes; stereo.
- The moon is the real one: `trans_prep.moon_texture` projects the near side from NASA's LRO
  colour map (public domain, downloaded once into `Generated/_cache`; needs Pillow) into a disc
  the sky material draws where the moon stands, a little more contrast than the map.
- Bats hunt fast (10.5-15.5 m/s) in loops and figures of eight 6-15 m across, with a flutter and dives, round a point drifting
  slowly round a tower or along the road, pointed along their flight and banked into turns.
  `-stormhold=T` strikes at T s and holds the flash for 2 s (for screenshots).

Open it with the map on the command line: `UnrealEditor SporterlayWorld.uproject
/Game/Transylvania/Transylvania -game` (the default map is Riverlands). Dev box (7900 XT,
1080p): ~100 fps average, 1 % lows 59-71 (68 with the Fab props and bats).

## Giant Wetland

The Godot flooded giant world (`world/godot/scripts/worlds/giant`): a 15 km boardwalk over
water and islands, trees at 10x, rebuilt in Unreal as `/Game/Giant/Giant`:

    sh tools/giant_build.sh [seed]     # prep (runs the Godot export) + headless build, ~6 min

- `GiantWorld.export_data` writes the land uncarved (`natural` on a 4 m grid, the mountain skirt
  on 20 m out to 12 km), the boardwalk's line, and what `GiantScenery` placed (its `placed_*`
  lists: trees by kind, the swamp trees' roots and their three root meshes, giant ferns,
  reeds, lily pads with their blooms).
- `tools/giant_prep.py`: a 1.5 m core landscape (+-3 km, the whole loop) with the ground
  lowered under the deck the way `GiantLand.carve` does (never raised), the far land at ~6 m
  to +-12 km; Riverlands' paint layers (Bed under water, Wet on the shore, Grass on the islands,
  Forest round the land trees, Dirt under the deck so no grass grows through it); the
  boardwalk as one mesh (planks; fascia, stringers, railings, posts and piles in beams, the
  piles down to the bed every 16 m); a water plane at 2 m; the lily pads and blooms in one mesh by material group.
- `tools/giant_build.py` (reuses `riverlands_build.py`): Megascans ground and grass, the
  bridges' timber on the boardwalk, Riverlands' water in a tea-green tint, the PVE trees sized
  to Godot's (broadleaves 70-130 m, pines and spruces to 170 m, olive swamp trees and bare
  snags standing in the water), the roots in plain bark, Megascans ferns stretched to 10-50 m
  across, wet grass as reeds.
- Vertex colours don't show on these meshes (they came out black, Nanite or not), so the roots
  and pads use plain materials; the castle and crosses in Transylvania do use them.

Dev box (7900 XT, 1080p): 103 fps average, 1 % low 72.

## Endless

The Godot endless world (`world/godot/scripts/worlds/endless`): a road that never ends,
generated from the seed as you ride, through valley, dusk forest, autumn and canyon in
6-10 km stretches with a col every 5-15 km. Nothing is exported or baked: the generator is
ported to C++ and runs in the game (`/Game/Endless/Endless`, tray: *Endless (Unreal)*, which
passes the tray's seed as `-seed=`):

    sh tools/endless_build.sh     # sets the level up, ~20 s; rebuild C++ first after changes

- `EndlessGen.*` is `StreamRoute`, `EndlessClimbs`, `EndlessBiomes`, `EndlessLand` and
  `EndlessScatter` line for line, with Godot's FastNoiseLite (`ThirdParty/FastNoiseLite.h`,
  the copy Godot 4.7 ships, MIT) and its PCG random numbers, in Godot's float/double types:
  seed 7 gives the same biomes, cols, road and tile heights as Godot out to 50 km (checked with
  `AEndlessWorld::DescribeSeed`). The scatter follows the same rules with its own random
  numbers, so the trees aren't on the very same spots.
- `AEndlessWorld` streams like `EndlessStream`: near tiles (256 m, 4 m grid) along the road
  from 400 m behind to 1.8 km ahead, far tiles (1 km, 16 m grid) to 4.2 km, built on worker
  threads as procedural meshes (from a pool); props as instanced meshes per tile and kind, a
  few per frame. It's also the rider's track (`IRideTrack`, which `ARideRoute` implements too),
  and it blends the sun, fog, exposure and saturation by biome like `EndlessSky` (the dusk
  forest is a real dusk, the sun on the horizon, not Godot's moonlit night).
- `tools/endless_build.py`: the ground material (Godot's vertex colours with Megascans detail:
  real grass tinted by the biome, gravel on canyon flats, layered rock on steep ground, the
  canyon's sandstone bands per pixel), Riverlands' road material, and the 30 prop kinds: PVE
  trees (autumn, bare and sage leaves), Megascans rocks, ferns and flowers, Riverlands' grass
  clumps in per-biome colours. No cacti (saguaros are left out, barrels and pears are Zamia
  palms).
- Landmarks are planned where `EndlessLandmarks` puts them (every 10-20 km by biome, kept off
  the cols, the ground levelled or raised for them through the same pads, so the scatter leaves
  a clearing) and built from kits of pieces (`AEndlessWorld.Landmarks`, set by
  `endless_build.py`), from Unreal assets already in the project: Transylvania's castle on a
  crag 115 m off the road (dusk forest); in the canyon a gate of two layered sandstone cliffs
  where Godot has a natural arch, and a ruined fort of stone walls, rubble and tower stumps
  (both in a world-aligned sandstone material: the scans came out near black); an autumn lake
  in a dug hollow with a plank jetty on posts; a cairn of boulders and a guidepost on every
  col's summit. Their spacing comes from their own random numbers, not Godot's. Seed 7 has
  castles at 10.7, 29.4, 47.8 km, gate and fort at 108.7 km, summits at 8.3, 28.5, 46.4 km
  and no lake in 125 km (seed 11 has one at 45.8 km).
- Not ported: the valley's village (no house assets here; to come from a Fab village kit),
  and Godot's boathouse and raft at the lake.

Dev box (7900 XT, 1080p), riding at 300 W: valley 133 fps (1 % low 96), dusk forest 135 (97),
canyon 152 (106); the same with the landmarks (castle, gate and fort in view).

## Running on the ride PC

The Megascans (`Content/Fab`, licensed, not in the public repo) and the built levels and trees
(`Content/Riverlands`, `Content/Transylvania`, `Content/Giant`, `Content/Endless`, git-ignored) and the flame pack
(`Content/F_FreeFlameFx_Pack`) travel as a zip, ~3.2 GB with the
few generated files the levels read while running (`Generated/<world>/fires.csv`, `bats.csv`):

    python tools/bundle_content.py --bundle riverlands-content.zip     # on the dev box
    python tools/bundle_content.py --unbundle riverlands-content.zip   # on the ride PC

The ride PC's engine must be the same version as the one that built the content (assets saved
by a newer engine won't load in an older one), with `r.Nanite.Foliage=1` from
`DefaultEngine.ini` for the trees.

Package with *Platforms → Windows → Package Project*. The game runs in borderless windowed
fullscreen (`DefaultGameUserSettings.ini`). Keep it that way: exclusive fullscreen would
cover Sporterlay's always-on-top HUD.

## Status

Compiled and run on the Windows ride PC (UE 5.9, i7-13700K, 16 GB), 2026-11-30.

**First start on a new PC.** Unbundled content has no derived-data cache: the first `-game`
start draws nothing (a black, "not responding" window) until Unreal has built textures, Nanite
meshes and shaders. On the ride PC that took 30 min for Transylvania, 29 of them on one tree,
`SM_Spruce_B` (2.7 M triangles, ~6.7 GB estimated for its Nanite build; a first try ran out of
memory), then 66 s for Riverlands. Afterwards both open in ~30 s (asset registry ~11 s, level
~7 s). So after unbundling, start each map once off the bike, e.g. `UnrealEditor
SporterlayWorld.uproject /Game/Transylvania/Transylvania -game -RenderOffscreen` until the log
shows a frame number other than 0. Sporterlay's tray shows that progress while a world starts.
`SM_Spruce_B` has since been regrown from the conifer sample's own preset (3.3 MB instead of
72 MB, like the other trees), which should take most of those 30 min away; not yet timed on
the ride PC.

**DirectX 12 needs SM6.** The engine's default for D3D12 is `PCD3D_SM5` only, and the ride PC
then ran at SM5 (log: `Using Highest Feature Level of D3D12: SM5`): the PVE trees' leaves came
out as solid triangles up close, burying the trunks (Nanite Foliage's masked leaf cards need
SM6; far trees, drawn from voxels, looked fine). Linux was unaffected, since Vulkan already
targets SM6. `DefaultEngine.ini` adds `+D3D12TargetedShaderFormats=PCD3D_SM6`; fixed
2026-12-01, all four maps start at SM6 in 22-35 s.

**Generated data paths.** The levels store `csv_file` relative to the project
(`Generated/transylvania-7/fires.csv`, `riverlands_build.data_file`); `SporterlayData.h`
resolves that against the project dir, and still maps an old absolute path from another PC to
this project's `Generated/<folder>/`.

### To do on the Linux box

- [ ] Engine: content saved by a newer engine won't load in an older one. Keep both PCs on 5.9.
- [ ] Dead trees and snags hide their leaves with `M_Hidden` (opacity 0); under Nanite Foliage
      those leaves come back far off as voxels (first seen on Transylvania's twisted trees,
      faf1ed0). `rb.bare_mesh` now gives them `SM_*_Bare` copies built without voxels, and
      `tools/bare_trees.py` swaps those into the built levels (no rebuild or CSVs needed, so it
      also runs on the ride PC: `tools\bare_trees.bat`, or `bare_trees.bat undo` for the old models). **Not run in Unreal
      yet**: check dead trees near and far, and the frame rate. If leaves still come back, the
      voxels are in the leaf parts of the PVE assembly; then delete the leaves (Geometry Script
      `delete_triangles_by_material_id`; the material ID is not the slot index, only 1
      triangle matched ID 1, check the histogram).

### To do on the ride PC

- [ ] Endless (`/Game/Endless/Endless`, tray: *Endless (Unreal)*) is new: pull, rebuild the C++
      (new module dependency: ProceduralMeshComponent), unbundle a bundle that has
      `Content/Endless`, start it once off the bike, then ride a few km and watch for hitches
      as tiles stream in.

- [ ] The Giant Wetland (`/Game/Giant/Giant`, tray: *Giant Wetland (Unreal)*) is new: unbundle a
      bundle made after it (it carries `Content/Giant`), start it once off the bike (first
      start builds its meshes and shaders), and check the fps.

- [ ] Unbundle the new `riverlands-content.zip` (2026-11-30: lighter `SM_Spruce_B`, both levels
      refreshed with relative CSV paths, fires and bats data included), then start Transylvania
      once off the bike and note how long the first start takes now. Torch light and bats
      should be there (no `LogFireField` / `LogBatSwarm` errors).
