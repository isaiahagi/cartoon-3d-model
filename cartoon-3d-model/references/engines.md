# Getting the model into an engine

If you can control the engine (an MCP connector or command-line mode), automate the import, then verify it. If not, give the user these steps. Check current engine documentation for limits, since they change.

## All engines

- The outline needs a material that is unlit, near-black (`#141014`) and renders **front faces only**. A double-sided material turns the whole model black.
- Use an unlit or toon material for the painted textures. Heavy realistic lighting hides the painted shading.
- Verify after import: size, upright orientation, pivot, textures assigned, outline visible only at the edges, no console errors.

## Unity

1. Import the FBX and textures.
2. Remap the FBX material slots to project materials (URP Unlit or a toon shader) so Unity does not make its own copies.
3. Build a prefab.
4. When placing in a scene, measure with raycasts against walls and floors instead of guessing coordinates.
5. If the project rebuilds scenes from a script or menu, add the new asset there so a rebuild keeps it.
6. Render a temporary camera to a PNG, look at it, and read the Console.

## Roblox

- Use the low-poly FBX. A MeshPart has a triangle limit (20,000 at the time of writing).
- Check the imported size: Roblox works in studs, so set the importer's scale unit to match metres.
- Confirm that the outline arrived as its own surface that can be coloured black, with `DoubleSided` off. If the two materials were merged, export the outline as a separate object.

## Godot and web

Export `.glb`. Set the outline material to unshaded with back-face culling.
