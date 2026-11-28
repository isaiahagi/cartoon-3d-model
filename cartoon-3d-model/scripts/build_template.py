"""Cartoon mushroom: the starting point for a new asset. Copy to
ArtSource/<Asset>/build_<asset>.py and replace SETTINGS and build().

blender -b --factory-startup --python-exit-code 1 -P build_template.py -- --export
"""
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "_toonkit")]
import toonkit as tk  # noqa: E402

# ---- SETTINGS (change these, then run again) ----------------------------
NAME = "Mushroom"
SEED = 7
HEIGHT = 0.20            # metres
CAP_RADIUS = 0.11
CAP_FOLDS = 9
FOLD_DEPTH = 0.06        # fraction of radius
LEAN = 0.012
OUTLINE_CAP, OUTLINE_STEM = 0.0028, 0.0020
CAP_COLOR, CAP_DEEP, SPOT_COLOR = "#E8483C", "#B52E3A", "#FFF1D6"
STEM_COLOR, STEM_DEEP = "#F6E3BF", "#CFA98A"
SEGMENTS = {"high": (96, 48), "low": (36, 14)}   # (around, along)
# -------------------------------------------------------------------------


def build(detail, textures=None):
    """textures: folder of already-saved PNGs to reuse instead of painting."""
    around, along = SEGMENTS[detail]
    rng = np.random.default_rng(SEED)
    base_z = HEIGHT * 0.45

    # Stem: fat foot, narrow neck. Profile runs bottom to top.
    stem_profile = tk.catmull_rom(
        [(0.03, 0.004), (0.052, 0.018), (0.040, 0.050), (0.034, base_z + 0.02)], along)
    stem_profile = [(0.0, 0.0)] + stem_profile + [(0.0, base_z + 0.025)]
    stem = tk.revolve("Stem", stem_profile, around)

    # Cap: underside first (centre outward), then over the lip and up the dome.
    top = HEIGHT - base_z
    cap_profile = tk.catmull_rom(
        [(0.025, 0.012), (0.075, 0.004), (CAP_RADIUS, 0.0), (CAP_RADIUS * 1.04, 0.018),
         (CAP_RADIUS * 0.82, top * 0.65), (CAP_RADIUS * 0.45, top * 0.95), (0.012, top)],
        along)
    cap_profile = [(0.0, 0.014)] + cap_profile + [(0.0, top)]

    def cap_shape(theta, t, r, z):
        fade = float(1 - tk.smoothstep(0.45, 0.85, t))       # smooth dome
        wobble = 0.02 * math.sin(2 * theta + 1.3)            # hand-made unevenness
        r *= 1 + FOLD_DEPTH * (tk.scallop(theta, CAP_FOLDS) - 0.6) * fade + wobble
        droop = 0.008 * max(0.0, math.cos(theta - 0.6)) * (r / CAP_RADIUS) ** 2
        lean = LEAN * (r / CAP_RADIUS) * math.cos(theta)  # zero at the pole
        return r, z + base_z - droop - lean

    cap = tk.revolve("Cap", cap_profile, around, cap_shape)

    # Spots: random directions on the dome, fixed by SEED.
    spots = []
    for k in range(9):
        a = k * 2.39996 + rng.uniform(-0.3, 0.3)
        rr = CAP_RADIUS * (0.15 + 0.8 * math.sqrt((k + 0.5) / 9))
        spots.append((rr * math.cos(a), rr * math.sin(a), rng.uniform(0.013, 0.022)))
    # Snap each spot centre onto the top surface so spots stay round on the sides.
    upper = np.array([v.co[:] for v in cap.data.vertices])
    upper = upper[upper[:, 2] > base_z + 0.02]
    spots = [(upper[np.argmin(np.hypot(upper[:, 0] - x, upper[:, 1] - y))], s)
             for x, y, s in spots]

    def paint_cap(pos, nrm):
        rad = np.hypot(pos[:, 0], pos[:, 1])
        th = np.arctan2(pos[:, 1], pos[:, 0])
        col = tk.mix(CAP_DEEP, CAP_COLOR, tk.smoothstep(base_z, base_z + top * 0.7, pos[:, 2]))
        crease = 1 - np.abs(np.sin(CAP_FOLDS * th / 2)) ** 0.75
        low = 1 - tk.smoothstep(base_z + 0.01, base_z + top * 0.55, pos[:, 2])
        col = tk.mix(col, CAP_DEEP, crease * low)
        for centre, s in spots:
            d = np.linalg.norm(pos - centre, axis=1)
            on = (1 - tk.smoothstep(s * 0.9, s, d)) * (nrm[:, 2] > -0.1)
            col = tk.mix(col, SPOT_COLOR, on)
        under = tk.smoothstep(0.2, 0.7, -nrm[:, 2])
        gills = 0.5 + 0.5 * np.sign(np.sin(40 * th))
        under_col = tk.mix(STEM_COLOR, STEM_DEEP, gills * tk.smoothstep(0.03, 0.06, rad))
        return tk.mix(col, under_col, under)

    def paint_stem(pos, nrm):
        under_cap = tk.smoothstep(base_z - 0.04, base_z, pos[:, 2])  # contact shadow
        col = tk.mix(STEM_COLOR, STEM_DEEP, under_cap)
        foot = 1 - tk.smoothstep(0.0, 0.025, pos[:, 2])
        return tk.mix(col, STEM_DEEP, foot * 0.7)

    for obj, paint, tint, width in ((cap, paint_cap, "#B77F9E", OUTLINE_CAP),
                                    (stem, paint_stem, "#C79A9A", OUTLINE_STEM)):
        # Both detail levels share one UV layout, so the low model reuses the PNGs.
        tex_name = f"{NAME}_{obj.name}"
        if textures:
            image = tk.bpy.data.images.load(os.path.join(textures, tex_name + ".png"))
            image.name = tex_name
        else:
            image = tk.paint_texture(obj, tex_name, paint)
        obj.data.materials.append(tk.toon_material(obj.name, image=image, shadow_tint=tint))
        tk.add_outline(obj, width)


def main():
    preview = os.path.join(HERE, "preview")
    out = os.path.join(HERE, "export")
    export = "--export" in tk.args()
    for detail in ("high", "low"):
        tk.reset_scene()
        tex = os.path.join(out, "textures")
        build(detail, tex if export and detail == "low" else None)
        print(f"[{NAME}] {detail}: {tk.tri_count()} triangles (with outline)")
        lo, hi = tk.bounds()
        print(f"[{NAME}] size in metres: {tuple(round(v, 3) for v in hi - lo)}")
        if export:
            if detail == "high":
                tk.save_textures(tex)
                tk.export_model(os.path.join(out, f"{NAME}_ForPainting.fbx"), outline=False)
                tk.export_model(os.path.join(out, f"{NAME}_WithOutline.fbx"))
            else:
                # Reuse the high-detail textures so one set fits both models.
                tk.export_model(os.path.join(out, f"{NAME}_Low_WithOutline.fbx"))
        tk.render_previews(preview, prefix=f"{detail}_")
    print(f"[{NAME}] done")


if __name__ == "__main__":
    main()
