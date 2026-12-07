# GodotGrass (MIT)

The blade grass of Painted Fields (`shaders/painted_blades.gdshader`,
`scripts/worlds/painted/painted_blades.gd`) is adapted from
[GodotGrass](https://github.com/2Retr0/GodotGrass) by Ethan Truong, under the MIT
licence in `LICENSE` (kept with it, as the licence asks).

Taken: the grass blade shader (per-blade height and width hashes, clumping from a
cellular noise, wind direction and strength from a scrolling noise with turbulence,
height-based bend, view-space thickening of blades seen edge-on, rounded normals,
vertical colour and fake ambient occlusion, the diffuse/subsurface light model), the two
blade shapes (rebuilt in code from its `grass_high.obj` / `grass_low.obj`), the noise
settings of `mat_grass.tres`, and its camera-following tile LOD (densities and ranges).

Changed: blades sit on our terrain through a baked height/road/slope map instead of the
demo's heightmap, take their colour from our ground's colour map, keep off the road and
the rock faces, sink away at the edge of the field, and the player-crush effect is gone.
Nothing else from that repository (models, sounds, sky, addons) is used.
