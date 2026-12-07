# GodotGrass (MIT)

The grass of Painted Fields (`shaders/painted_blades.gdshader`,
`scripts/worlds/painted/painted_blades.gd`) is adapted from
[GodotGrass](https://github.com/2Retr0/GodotGrass) by Ethan Truong, under the MIT
licence in `LICENSE` (kept with it, as the licence asks).

Taken: parts of the grass blade shader (per-blade hashes, wind direction and strength
from a scrolling noise, view-space thickening of blades seen edge-on, vertical colour and
fake ambient occlusion, the diffuse/subsurface light model), the wind noise settings of
`mat_grass.tres`, and the idea of camera-following MultiMesh tiles.

Since then the blades follow the Ghost of Tsushima talk GodotGrass itself cites (Bézier
blades, Voronoi clumps, smooth per-blade density), which replaced its blade meshes,
height-based bend, cellular-noise clumping and ring LOD.

Changed: blades sit on our terrain through a baked height/road/slope map instead of the
demo's heightmap, take their colour from our ground's colour map, keep off the road and
the rock faces, sink away at the edge of the field, and the player-crush effect is gone.
Nothing else from that repository (models, sounds, sky, addons) is used.
