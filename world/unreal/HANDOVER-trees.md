# Handover: PVE trees drawn as solid triangles on the ride PC (2026-12-01)

For a Claude Code session on the Windows ride PC, picking up from the Linux dev box. Delete
this file once the bug is fixed.

## Symptom

On the ride PC (UE 5.9, DX12, RTX 3060 Ti), in **both** Unreal Endless and Unreal Riverlands,
trees **up close** look broken: the leaves are solid triangles (opaque leaf cards, as if the
opacity mask were ignored), and the trunk is buried under them, unrecognisable. Trees further
off look normal. It persists across restarts (second run of Endless was the same). The user
reports this is the first time the ride PC ran these levels (README's *Status* says Riverlands
and Transylvania ran there on 2026-11-30; ask the user if trees looked right then).

The same content looks correct on the Linux dev box (UE 5.9, Vulkan, Radeon 7900 XT).

## What's known

- The trees are PVE models (`tools/riverlands_trees.py`) in `/Game/Riverlands/Trees/SM_*`,
  Nanite on, built for Nanite Foliage (`r.Nanite.Foliage=1` in `Config/DefaultEngine.ini`,
  `[/Script/Engine.RendererSettings]`). Mesh Nanite settings (SM_Broadleaf_C, SM_Twisted_B):
  `shape_preservation: Voxelize`, `voxel_ndf: True`, `voxel_opacity: False`,
  `fallback_relative_error: 1.0`. Slots: 0 `MI_PVE_Tree_01_Bark`, 1 `MI_LeafTree_01_Foliage`
  (masked leaves), 2 `MI_LeafTree_01_Bark`, parents in the engine plugin
  `/ProceduralVegetationEditor/SampleAssets/StarterContent/DeciduousTree_01/Materials/`.
  Autumn leaves are MIs of that leaf material (`riverlands_build.tinted_leaves`).
- Far trees render from voxels (no mask needed), near trees from the real leaf cards with the
  masked material through Nanite's programmable raster. Only the near path is broken.
- Not Endless-specific (Riverlands' HISM TreeField shows it too), not the launch arguments
  (Sporterlay runs `<map> -game -port=`), not the hidden-leaf issue of dead trees.

## Leading hypothesis

The leaf material's Nanite programmable-raster shader (masked + WPO) isn't available on
PCD3D_SM6 on this PC (failed compile, or a stale/corrupt cached shader), so Nanite falls
back to the fixed-function raster, which draws the cards without their mask.

## Steps

1. Log: `world\unreal\SporterlayWorld\Saved\Logs\SporterlayWorld.log` after a run. Look for
   `Failed to compile`, shader errors, `LeafTree`, `Foliage`, `Nanite`, `ProceduralVegetation`.
2. In game (`~` console): `r.Nanite 0` draws the non-Nanite path. If the leaves look right
   then, the problem is in Nanite's handling of the material, not the material itself.
3. Check `Saved\Config\Windows\*.ini` for overrides of `r.Nanite*` or scalability that could
   differ from the Linux box; check the engine is 5.9 (`EngineAssociation` in the .uproject)
   and the GPU driver is current.
4. If it's a cached shader: clear the project's `DerivedDataCache` / `Saved\ShaderDebugInfo`
   and the local DDC/Zen cache for the engine, then start a level once off the bike (first
   start rebuilds shaders, see README *First start on a new PC*).
5. Fix in the tools (not by hand in the editor), rebuild/refresh the levels on the Linux box if
   content changes, and note the cause in `world/unreal/README.md`.

## Leftovers

Four unused meshes `SM_Broadleaf_A_Bare`, `SM_Broadleaf_C_Bare`, `SM_Birch_B_Bare`,
`SM_Twisted_B_Bare` in `/Game/Riverlands/Trees` on the Linux box (a dropped attempt, nothing
references them; they'd travel in a new content bundle). Delete them on the Linux box.

Separate, still open: dead trees and snags hide their leaves with `M_Hidden` (opacity 0);
under Nanite Foliage those leaves come back far off as voxels (see Transylvania's twisted
trees, faf1ed0). Real fix: leafless meshes (Geometry Script `delete_triangles_by_material_id`;
the material ID is not the slot index, only 1 triangle matched ID 1, check the histogram).
