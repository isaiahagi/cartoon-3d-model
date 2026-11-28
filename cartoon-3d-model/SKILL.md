---
name: cartoon-3d-model
description: Make any cartoon-style, toon-shaded, game-ready 3D model by writing a Python script that Blender runs in the background, with black outlines, hand-painted-look textures, preview renders, a low-poly version and FBX/GLB export. Use this whenever someone asks to make, model or build a 3D prop, character accessory, food, furniture, toy, building or other object in a cartoon, stylized, cel-shaded, anime or low-poly style, shares a reference picture and wants it as a 3D model, or wants to change an asset that was built this way, even if they never mention Blender or scripts.
compatibility: Blender 4.x installed locally (tested on 4.4) and the ability to run shell commands and view image files.
---

# Cartoon 3D models from scripts

Every asset is a Python script that builds the model from nothing. Nothing is sculpted by hand, which means every run gives the same result, a change is one number plus a re-run, and no live Blender connection is needed.

The loop: find the simple shape behind the object, build it with maths, add deliberate flaws for charm, paint it with a small palette and tinted shadows, outline it, render, compare, fix, export.

## Before building

Work out these four things from the request. Ask only for what you cannot sensibly assume, and state your assumptions.

1. **Reference.** If there is a picture, look at it closely and write down its silhouette, proportions, number of repeated features (folds, tiles, petals), colours and where the shading sits. Without one, describe the look you are aiming for in two or three lines.
2. **Real size** in metres.
3. **Pivot.** Bottom centre for things that stand, back centre for things on a wall, the attachment point for things worn or held.
4. **Target** (Unity, Roblox, Godot, web, renders only) and any triangle budget. For engine import, read [references/engines.md](references/engines.md).

## Find Blender

- Windows: `C:\Program Files\Blender Foundation\Blender <version>\blender.exe`
- macOS: `/Applications/Blender.app/Contents/MacOS/Blender`
- Linux: `blender` on the PATH

If it is not there, ask. Do not install it unasked.

## Set up the files

```
ArtSource/
  _toonkit/toonkit.py          copied from this skill's scripts/
  <Asset>/build_<asset>.py     copied from scripts/build_template.py
  <Asset>/preview/             renders (generated)
  <Asset>/export/              models and textures (generated)
```

Copy both files into the user's project so the asset still builds without the skill. If `_toonkit/toonkit.py` already exists, keep it: other assets depend on it.

Run from the asset folder:

```
"<blender>" -b --factory-startup --python-exit-code 1 -P build_<asset>.py -- --export
```

`-b` means no window. `--factory-startup` stops personal settings changing the result. `--python-exit-code 1` makes a script error fail the command instead of looking like success; it must come before `-P`. Leave off `--export` while iterating.

The template is a complete working mushroom. Keep its structure (settings block, `build(detail)`, `main()`) and replace the contents. Put every number a person might want to change in the settings block. `toonkit.py` has the helpers; read its docstrings before writing your own.

## 1. Shape

Break the object into parts, and pick the simplest construction for each:

| The part looks like | Build it as |
|---|---|
| Round things: hats, cups, mushrooms, lamps, bottles | `tk.revolve` of a 2D profile, smoothed with `tk.catmull_rom` |
| Rings and bands | A closed rounded-rectangle profile, revolved, so it has thickness |
| Folded or bent sheets: shells, leaves, capes | A flat grid, bent with maths, then thickened |
| Tubes, handles, tails, strands | A circle swept along a curve, tapered |
| Boxy things | Cubes with bevelled, rounded edges |
| Repeats: keys, tiles, studs | A loop making named objects (`Key_A`) |
| Scattered toppings or debris | Cast rays down onto the base mesh (`obj.ray_cast`) and place each piece at its hit point |

Use `tk.mesh_object` for custom geometry. Give it UVs while you generate it (you know each vertex's parameters then); use `tk.smart_uv` when you cannot.

**Charm.** Perfect symmetry reads as CAD. Add two or three small imperfections: a droop to one side, a slight lean, a wavy rim, uneven fold widths. Chunky proportions help: thicker rims, fatter bases, exaggerated main features.

**Folds.** `tk.scallop(theta, N)` pushes the radius in and out for round folds with sharp creases. Fade them along the profile so smooth areas stay smooth. Keep the depth small (a few percent); deep, evenly spaced folds turn a cloth shape into a pumpkin.

**Randomness** uses `np.random.default_rng(SEED)`, so pieces land in the same places every run.

## 2. Look

**Palette.** Choose 2 to 4 related shades per part, never one flat fill.

**Painting.** `tk.paint_texture` hands your function the 3D position and normal of every texture pixel, so shading can follow the shape. Layer, in this order:

1. A soft gradient between two shades.
2. Darkening in creases, using the same formula as the folds.
3. Contact shadows where parts meet, and shading under overhangs.
4. Details: spots, stitches, seams, toasted patches, wood lines.

This painted shading is what gives the hand-painted look; the toon light alone looks flat. Two parts sharing one texture need separate UV regions (`uv_rect`). For mottled surfaces you can instead build procedural noise materials and bake them to PNG with Cycles.

**Toon material.** `tk.toon_material` cuts the light into two tones. The shadow is the base colour multiplied by `shadow_tint`: warm tints for food and wood, cool lavender for white things so they stay crisp rather than grey. `highlight` stays 0 for matte things (cloth with a shine looks like plastic). Use a little `rim` to separate dark shapes.

**Outline.** `tk.add_outline(obj, width)` adds an inverted hull: a slightly larger inside-out copy that only shows around the silhouette. Call it after assigning the material. Use thicker lines on big parts and thinner ones on small parts, roughly 0.5 to 2% of the asset size. It is real geometry, so it survives export.

## 3. Preview, compare, fix

Each run writes `preview/high_sheet.png` and `low_sheet.png`. Both are 3 x 2 grids: front, three-quarter, side on top; back, top, underneath below.

Open the image and look at it. A script that finishes without errors says nothing about whether the model looks right. Compare against the reference and list concrete differences (silhouette first, then proportions, colour, detail), fix them, and run again. Expect 2 or 3 rounds.

| Symptom | Likely cause |
|---|---|
| Whole model sits in the shadow tone | A light is casting shadows and the outline hull covers the model; keep shadows off |
| Model is solid black | Outline normals not flipped, or backface culling off |
| Dent or spike at the top | `displace` moves a pole differently depending on theta |
| Patches of inside-out faces | Profile ordered top to bottom, or inconsistent face winding |
| Spots or decals stretched on the sides | Measured in 2D; measure 3D distance to a point on the surface |
| Gaps or streaks in the outline | Sharp thin edges or split vertices; round the edge or merge vertices |
| Colours look washed out | View transform is not Standard |
| Black seams on the texture | Overlapping UVs or too little bleed |

When you show the user, send the preview sheet and say plainly what still differs from the reference.

## 4. Export

With `--export` the template writes:

- `<Asset>_ForPainting.fbx`: clean detailed mesh without the outline, for texture painting tools
- `<Asset>_WithOutline.fbx`: detailed, with outline
- `<Asset>_Low_WithOutline.fbx`: low-poly, for games and VR
- `textures/*.png`: one set that fits both detail levels

Make the low version by calling `build("low")` with fewer segments, keeping UVs parametric so the textures still fit. Keep at least 4 segments per fold or the folds vanish. Aim for roughly a fifth to a tenth of the detailed triangle count, and report the printed counts.

Keep the exporter settings in `tk.export_model`. In particular `bake_space_transform=False`: baking the axis change is an easy way to get models that arrive sideways. For web or Godot, pass a `.glb` path instead.

The toon shading is a Blender preview and does not travel with the file. The engine receives the textures and outline geometry, and needs its own unlit or toon material.

## Finish

Tell the user where the script and exports are, the size in metres, the triangle counts, which settings to edit for likely changes, and what was not checked (for example, not yet imported into an engine).
