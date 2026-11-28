"""toonkit: shared helpers for script-built cartoon assets (Blender 4.x).

Import from an asset script run as:
  blender -b --factory-startup --python-exit-code 1 -P build_x.py -- --export

Conventions: metres, Z up, the asset faces -Y, pivot at the world origin.
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

OUTLINE_HEX = "#141014"
_MATS = {}  # material name -> info needed for export


def args():
    """Flags passed after `--` on the Blender command line."""
    return sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def srgb(hex_str):
    h = hex_str.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def linear(hex_str):
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
                 for c in srgb(hex_str)) + (1.0,)


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _MATS.clear()


# ---------------------------------------------------------------- geometry

def mesh_object(name, verts, faces, uvs=None, smooth=True):
    """uvs: one list per face holding one (u, v) per corner, all inside 0..1."""
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    if uvs:
        layer = me.uv_layers.new(name="UVMap")
        loop = 0
        for face_uv in uvs:
            for uv in face_uv:
                layer.data[loop].uv = uv
                loop += 1
    me.polygons.foreach_set("use_smooth", [smooth] * len(me.polygons))
    me.update()
    obj = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(obj)
    return obj


def catmull_rom(points, samples):
    """Smooth 2D curve through the control points, resampled to `samples` points."""
    p = [np.array(q, float) for q in points]
    p = [2 * p[0] - p[1]] + p + [2 * p[-1] - p[-2]]
    segs = len(p) - 3
    out = []
    for i in range(samples):
        t = i / (samples - 1) * segs
        k = min(int(t), segs - 1)
        t -= k
        a, b, c, d = p[k:k + 4]
        out.append(tuple(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t
                                + (3 * b - a - 3 * c + d) * t ** 3)))
    return out


def revolve(name, profile, segments=64, displace=None, uv_rect=(0, 0, 1, 1)):
    """Spin a (radius, height) profile around Z.

    Order the profile from bottom to top along the OUTER side so normals face out.
    A radius of 0 at either end closes the shape with a pole.
    displace(theta, t, r, z) -> (r, z) adds folds, droop and wobble (t is 0..1
    along the profile). It must give the same result at theta and theta + 2*pi,
    and must leave poles at radius 0 with a height that does not depend on theta
    (scale tilts by r), otherwise the pole dents.
    """
    n = len(profile)
    u0, v0, u1, v1 = uv_rect
    verts, index = [], []
    for j, (r, z) in enumerate(profile):
        t = j / (n - 1)
        pole = r < 1e-6
        row = []
        for i in range(1 if pole else segments):
            th = 2 * math.pi * i / segments
            rr, zz = displace(th, t, r, z) if displace else (r, z)
            row.append(len(verts))
            verts.append((rr * math.cos(th), rr * math.sin(th), zz))
        index.append(row * segments if pole else row)
    faces, uvs = [], []
    for j in range(n - 1):
        va = v0 + (v1 - v0) * j / (n - 1)
        vb = v0 + (v1 - v0) * (j + 1) / (n - 1)
        for i in range(segments):
            k = (i + 1) % segments
            ua = u0 + (u1 - u0) * i / segments
            ub = u0 + (u1 - u0) * (i + 1) / segments
            corners = [(index[j][i], (ua, va)), (index[j][k], (ub, va)),
                       (index[j + 1][k], (ub, vb)), (index[j + 1][i], (ua, vb))]
            seen, face = set(), []
            for vid, uv in corners:  # poles collapse a quad into a triangle
                if vid not in seen:
                    seen.add(vid)
                    face.append((vid, uv))
            if len(face) > 2:
                faces.append([f[0] for f in face])
                uvs.append([f[1] for f in face])
    return mesh_object(name, verts, faces, uvs)


def scallop(theta, count, power=0.75):
    """0..1 pillowy folds with sharp creases: |sin(count*theta/2)|^power."""
    return abs(math.sin(count * theta / 2)) ** power


def smart_uv(obj, margin=0.02):
    """Automatic UVs for shapes that were not built parametrically."""
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=margin)
    bpy.ops.object.mode_set(mode="OBJECT")


# ---------------------------------------------------------------- painting

def paint_texture(obj, name, paint, size=1024, bleed=8):
    """Paint a texture in code.

    paint(pos, normal) receives (N, 3) arrays of object-space positions and
    normals, one row per texel, and returns (N, 3) sRGB colours in 0..1.
    Give each object that shares a texture its own region of UV space.
    """
    me = obj.data
    me.calc_loop_triangles()
    uv = me.uv_layers.active.data
    normals = me.corner_normals
    rgb = np.zeros((size, size, 3), np.float32)
    filled = np.zeros((size, size), bool)
    for tri in me.loop_triangles:
        t = np.array([uv[l].uv[:] for l in tri.loops]) * size - 0.5
        lo = np.maximum(np.floor(t.min(0)).astype(int), 0)
        hi = np.minimum(np.ceil(t.max(0)).astype(int), size - 1)
        if (hi < lo).any():
            continue
        xs, ys = np.meshgrid(np.arange(lo[0], hi[0] + 1), np.arange(lo[1], hi[1] + 1))
        a, b, c = t
        den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(den) < 1e-12:
            continue
        w0 = ((b[1] - c[1]) * (xs - c[0]) + (c[0] - b[0]) * (ys - c[1])) / den
        w1 = ((c[1] - a[1]) * (xs - c[0]) + (a[0] - c[0]) * (ys - c[1])) / den
        w = np.stack([w0, w1, 1 - w0 - w1], -1)
        inside = (w >= -1e-4).all(-1)
        if not inside.any():
            continue
        w = w[inside]
        pos = w @ np.array([me.vertices[v].co[:] for v in tri.vertices])
        nrm = w @ np.array([normals[l].vector[:] for l in tri.loops])
        nrm /= np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-9
        rgb[ys[inside], xs[inside]] = np.clip(paint(pos, nrm), 0, 1)
        filled[ys[inside], xs[inside]] = True
    for _ in range(bleed):  # grow colours past UV seams so no gaps show
        for axis, step in ((0, 1), (0, -1), (1, 1), (1, -1)):
            take = np.roll(filled, step, axis) & ~filled
            rgb[take] = np.roll(rgb, step, axis)[take]
            filled |= take
    img = bpy.data.images.new(name, size, size, alpha=True)
    rgba = np.ones((size, size, 4), np.float32)
    rgba[..., :3] = rgb
    img.pixels.foreach_set(rgba.ravel())
    return img


def mix(a, b, f):
    """Blend colours. a and b are hex strings or (N, 3) arrays; f is (N,) or a number."""
    a = np.array(srgb(a)) if isinstance(a, str) else a
    b = np.array(srgb(b)) if isinstance(b, str) else b
    f = np.asarray(f, float)
    if f.ndim:
        f = f[:, None]
    return a * (1 - f) + b * f


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- look

def toon_material(name, color="#FFFFFF", shadow_tint="#B8909C", image=None,
                  threshold=0.35, rim=0.0, highlight=0.0):
    """Two-tone preview material. shadow_tint multiplies the base colour."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    new, link = nt.nodes.new, nt.links.new

    def blend(kind, fac, a, b):
        node = new("ShaderNodeMix")
        node.data_type = "RGBA"
        node.blend_type = kind
        for socket, value in ((node.inputs[0], fac), (node.inputs[6], a), (node.inputs[7], b)):
            if isinstance(value, bpy.types.NodeSocket):
                link(value, socket)
            else:
                socket.default_value = value
        return node.outputs[2]

    def step(source, at):
        ramp = new("ShaderNodeValToRGB")
        ramp.color_ramp.interpolation = "CONSTANT"
        ramp.color_ramp.elements[0].color = (0, 0, 0, 1)
        ramp.color_ramp.elements[1].position = at
        ramp.color_ramp.elements[1].color = (1, 1, 1, 1)
        link(source, ramp.inputs[0])
        return ramp.outputs[0]

    if image:
        tex = new("ShaderNodeTexImage")
        tex.image = image
        base = tex.outputs["Color"]
    else:
        flat = new("ShaderNodeRGB")
        flat.outputs[0].default_value = linear(color)
        base = flat.outputs[0]
    diffuse = new("ShaderNodeBsdfDiffuse")
    diffuse.inputs["Color"].default_value = (1, 1, 1, 1)
    to_rgb = new("ShaderNodeShaderToRGB")
    link(diffuse.outputs[0], to_rgb.inputs[0])
    shadow = blend("MULTIPLY", 1.0, base, linear(shadow_tint))
    out_color = blend("MIX", step(to_rgb.outputs[0], threshold), shadow, base)
    if rim > 0:
        weight = new("ShaderNodeLayerWeight")
        weight.inputs["Blend"].default_value = 0.2
        amount = new("ShaderNodeMath")
        amount.operation = "MULTIPLY"
        amount.inputs[1].default_value = rim
        link(step(weight.outputs["Facing"], 0.75), amount.inputs[0])
        out_color = blend("SCREEN", amount.outputs[0], out_color, (1, 1, 1, 1))
    if highlight > 0:  # leave at 0 for cloth, food crusts and other matte things
        gloss = new("ShaderNodeBsdfGlossy")
        gloss.inputs["Roughness"].default_value = 0.25
        gloss_rgb = new("ShaderNodeShaderToRGB")
        link(gloss.outputs[0], gloss_rgb.inputs[0])
        amount = new("ShaderNodeMath")
        amount.operation = "MULTIPLY"
        amount.inputs[1].default_value = highlight
        link(step(gloss_rgb.outputs[0], 0.7), amount.inputs[0])
        out_color = blend("SCREEN", amount.outputs[0], out_color, (1, 1, 1, 1))
    emit = new("ShaderNodeEmission")
    link(out_color, emit.inputs[0])
    link(emit.outputs[0], new("ShaderNodeOutputMaterial").inputs[0])
    _MATS[mat.name] = {"image": image, "color": color}
    return mat


def _outline_material():
    mat = bpy.data.materials.get("Outline")
    if mat:
        return mat
    mat = bpy.data.materials.new("Outline")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    emit = nt.nodes.new("ShaderNodeEmission")
    emit.inputs[0].default_value = linear(OUTLINE_HEX)
    nt.links.new(emit.outputs[0], nt.nodes.new("ShaderNodeOutputMaterial").inputs[0])
    mat.use_backface_culling = True
    _MATS[mat.name] = {"image": None, "color": OUTLINE_HEX}
    return mat


def add_outline(obj, width):
    """Inverted-hull outline. width is in metres, about 0.5-2% of the asset size."""
    if not obj.data.materials:
        raise ValueError(f"{obj.name}: assign a material before add_outline")
    offset = len(obj.data.materials)
    obj.data.materials.append(_outline_material())
    m = obj.modifiers.new("Outline", "SOLIDIFY")
    m.thickness = width
    m.offset = 1.0
    m.use_flip_normals = True
    m.use_rim = False
    m.use_even_offset = False
    m.material_offset = offset


# ---------------------------------------------------------------- inspect

def meshes():
    return [o for o in bpy.context.scene.objects if o.type == "MESH"]


def tri_count():
    deps = bpy.context.evaluated_depsgraph_get()
    total = 0
    for o in meshes():
        ev = o.evaluated_get(deps)
        me = ev.to_mesh()
        me.calc_loop_triangles()
        total += len(me.loop_triangles)
        ev.to_mesh_clear()
    return total


def bounds():
    pts = [o.matrix_world @ Vector(c) for o in meshes() for c in o.bound_box]
    lo = Vector([min(p[i] for p in pts) for i in range(3)])
    hi = Vector([max(p[i] for p in pts) for i in range(3)])
    return lo, hi


VIEWS = {"front": (0, -1, 0.05), "three_quarter": (0.7, -1, 0.5), "side": (1, 0, 0.05),
         "back": (0, 1, 0.2), "top": (0, -0.01, 1), "under": (0.3, -0.5, -1)}


def render_previews(folder, prefix="", size=640, background="#8FA3B8"):
    """Render every view and combine them into <prefix>sheet.png (3 x 2, in VIEWS order)."""
    os.makedirs(folder, exist_ok=True)
    scene = bpy.context.scene
    for engine in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        try:
            scene.render.engine = engine
            break
        except TypeError:
            continue
    scene.view_settings.view_transform = "Standard"  # keeps palette colours true
    scene.render.resolution_x = scene.render.resolution_y = size
    scene.render.image_settings.file_format = "PNG"
    world = bpy.data.worlds.new("PreviewWorld")
    world.use_nodes = True
    bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs[0].default_value = linear(background)
    # Camera sees the background colour, but it must not light the toon shadows.
    nt = world.node_tree
    path = nt.nodes.new("ShaderNodeLightPath")
    nt.links.new(path.outputs["Is Camera Ray"], bg.inputs[1])
    scene.world = world
    cam = bpy.data.objects.new("PreviewCam", bpy.data.cameras.new("PreviewCam"))
    sun = bpy.data.objects.new("PreviewSun", bpy.data.lights.new("PreviewSun", "SUN"))
    sun.data.energy = 3.0
    sun.data.use_shadow = False  # the outline hull would shade the whole model
    for o in (cam, sun):
        scene.collection.objects.link(o)
    scene.camera = cam
    lo, hi = bounds()
    center, radius = (lo + hi) / 2, (hi - lo).length / 2
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = radius * 2.15
    cam.data.clip_start, cam.data.clip_end = radius * 0.01, radius * 20
    tiles = []
    for view, direction in VIEWS.items():
        d = Vector(direction).normalized()
        cam.location = center + d * radius * 5
        cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
        # key light follows the camera, from the upper left
        rot = cam.rotation_euler.to_matrix()
        key = rot @ Vector((-0.5, 0.6, 0.65))
        sun.rotation_euler = (-key).to_track_quat("-Z", "Y").to_euler()
        path_png = os.path.join(folder, f"{prefix}{view}.png")
        scene.render.filepath = path_png
        bpy.ops.render.render(write_still=True)
        img = bpy.data.images.load(path_png, check_existing=False)
        px = np.empty(size * size * 4, np.float32)
        img.pixels.foreach_get(px)
        tiles.append(px.reshape(size, size, 4))
        bpy.data.images.remove(img)
    rows = [np.hstack(tiles[i:i + 3]) for i in range(0, len(tiles), 3)]
    sheet = np.vstack(rows[::-1])  # image rows are stored bottom-up
    out = bpy.data.images.new("sheet", size * 3, size * len(rows), alpha=True)
    out.pixels.foreach_set(sheet.astype(np.float32).ravel())
    out.filepath_raw = os.path.join(folder, f"{prefix}sheet.png")
    out.file_format = "PNG"
    out.save()
    bpy.data.images.remove(out)
    for o in (cam, sun):
        bpy.data.objects.remove(o)


# ---------------------------------------------------------------- export

def save_textures(folder):
    os.makedirs(folder, exist_ok=True)
    for info in _MATS.values():
        img = info["image"]
        if img:
            img.filepath_raw = os.path.join(folder, img.name + ".png")
            img.file_format = "PNG"
            img.save()


def _plain_copy(name, info):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Roughness"].default_value = 1.0
    if info["image"]:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = info["image"]
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = linear(info["color"])
    if name == "Outline":
        mat.use_backface_culling = True
    return mat


def export_model(path, outline=True):
    """Export all meshes to .fbx or .glb. Call save_textures() first."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    swapped, hidden, popped = [], [], []
    originals = {n: bpy.data.materials[n] for n in _MATS}
    plain = {}
    for name, mat in originals.items():
        mat.name = name + "__toon"
        plain[mat] = _plain_copy(name, _MATS[name])
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes():
        o.select_set(True)
        for slot in o.material_slots:
            if slot.material in plain:
                swapped.append((slot, slot.material))
                slot.material = plain[slot.material]
        for m in o.modifiers:
            if m.name == "Outline" and not outline:
                m.show_viewport = m.show_render = False
                hidden.append(m)
                # drop the empty slot so painting tools see no extra texture set
                popped.append((o, o.data.materials.pop()))
    try:
        if path.lower().endswith(".fbx"):
            bpy.ops.export_scene.fbx(
                filepath=path, use_selection=True, object_types={"MESH", "EMPTY"},
                use_mesh_modifiers=True, mesh_smooth_type="FACE",
                axis_forward="-Z", axis_up="Y", apply_scale_options="FBX_SCALE_UNITS",
                bake_space_transform=False, path_mode="COPY", embed_textures=True)
        else:
            bpy.ops.export_scene.gltf(filepath=path, use_selection=True, export_apply=True)
    finally:
        for o, mat in popped:
            o.data.materials.append(mat)
        for slot, mat in swapped:
            slot.material = mat
        for m in hidden:
            m.show_viewport = m.show_render = True
        for mat in plain.values():
            bpy.data.materials.remove(mat)
        for name, mat in originals.items():
            mat.name = name
