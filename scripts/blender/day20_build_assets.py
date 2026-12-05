"""
Day 20 "SWIRL MASTER 3D" — High-Craft Blender 4.5 PBR Asset Pipeline
====================================================================
Runs headlessly via:
    "C:\\Program Files\\Blender Foundation\\Blender 4.5\\blender.exe" --background --python scripts/blender/day20_build_assets.py

Generates 4 mobile-optimized glTF 2.0 binary (.glb) assets in games/day20-soft-swirl-3d/assets/:
  1. waffle_cone.glb   — Sculpted diamond-embossed waffle cone + spiral rolled rim + folded linen sleeve
                         Origin: (0, 0, 0) at TOP RIM CENTER (cone extends to y = -1.35, rim outer r = 0.46)
  2. soft_machine.glb  — Artisanal commercial soft-serve dispenser with 8-point star nozzle & "LeverPivot"
                         Origin: (0, 0, 0) at 8-POINT STAR NOZZLE TIP CENTER (facing +Z in glTF/Three.js)
  3. cafe_counter.glb  — Sunlit Japanese artisanal gelato cafe backdrop aligned to machine (countertop y = -1.85)
  4. toppings.glb      — 5 separate root objects centered at attachment base (0, 0, 0):
                         Topping_Strawberry, Topping_Wafer, Topping_ChocoStick, Topping_Macaron, Topping_GoldLeaf

Optionally renders 2 studio EEVEE Next preview PNGs when --preview-dir <dir> is passed (after `--`).
"""

import math
import os
import sys
import random
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix, Euler


# ---------------------------------------------------------------------------
# Paths & CLI arguments
# ---------------------------------------------------------------------------
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "..", ".."))
ASSETS_DIR = os.path.join(REPO_ROOT, "games", "day20-soft-swirl-3d", "assets")
os.makedirs(ASSETS_DIR, exist_ok=True)


def parse_extra_args():
    preview_dir = None
    argv = sys.argv
    if "--" in argv:
        extra = argv[argv.index("--") + 1:]
        i = 0
        while i < len(extra):
            if extra[i] == "--preview-dir" and i + 1 < len(extra):
                preview_dir = extra[i + 1]
                i += 2
            else:
                i += 1
    return preview_dir


# ---------------------------------------------------------------------------
# Scene & Mesh Utilities
# ---------------------------------------------------------------------------
def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for col in list(bpy.data.collections):
        bpy.data.collections.remove(col)


def ensure_collection(name):
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    col = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(col)
    return col


def link_obj(obj, col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)


def set_smooth(obj, auto_angle_deg=None):
    if obj.type != 'MESH':
        return
    mesh = obj.data
    n_polys = len(mesh.polygons)
    if n_polys > 0:
        mesh.polygons.foreach_set("use_smooth", [True] * n_polys)
    mesh.update()


def add_bevel_and_apply(obj, width=0.015, segments=2, angle_limit=math.radians(32)):
    mod = obj.modifiers.new(name="Bevel", type='BEVEL')
    mod.width = width
    mod.segments = segments
    mod.limit_method = 'ANGLE'
    mod.angle_limit = angle_limit
    mod.harden_normals = False
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.modifier_apply(modifier=mod.name)
    obj.select_set(False)


def add_subsurf_and_apply(obj, levels=1):
    mod = obj.modifiers.new(name="Subsurf", type='SUBSURF')
    mod.levels = levels
    mod.render_levels = levels
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.modifier_apply(modifier=mod.name)
    obj.select_set(False)


def apply_box_uv(obj, scale=1.0):
    """Fast cubic/box UV projection using bmesh (works cleanly in headless mode without edit-mode viewport)."""
    mesh = obj.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    uv_layer = bm.loops.layers.uv.verify()
    for face in bm.faces:
        n = face.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in face.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                u, v = co.x * scale, co.y * scale
            elif ax >= ay and ax >= az:
                u, v = co.y * scale, co.z * scale
            else:
                u, v = co.x * scale, co.z * scale
            loop[uv_layer].uv = (u, v)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()


def mesh_from_bm(name, bm, col, mat=None, smooth=True):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    link_obj(obj, col)
    if mat is not None:
        if len(obj.data.materials) == 0:
            obj.data.materials.append(mat)
        else:
            obj.data.materials[0] = mat
    if smooth:
        set_smooth(obj)
    return obj


def join_objects(objs, target_name, col):
    """Join a list of mesh objects into a single clean mesh object while keeping origin at (0,0,0)."""
    if not objs:
        return None
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    res = bpy.context.view_layer.objects.active
    res.name = target_name
    if res.data is not None:
        res.data.name = target_name
    res.select_set(False)
    link_obj(res, col)
    return res


def create_beveled_box(name, size_xyz, center_xyz, bevel_w, col, mat=None, segments=2, uv_scale=1.0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    sx, sy, sz = size_xyz
    cx, cy, cz = center_xyz
    for v in bm.verts:
        v.co.x = v.co.x * sx + cx
        v.co.y = v.co.y * sy + cy
        v.co.z = v.co.z * sz + cz
    if bevel_w > 0:
        bmesh.ops.bevel(
            bm,
            geom=list(bm.edges),
            offset=bevel_w,
            segments=segments,
            affect='EDGES',
            clamp_overlap=True,
        )
    obj = mesh_from_bm(name, bm, col, mat=mat, smooth=True)
    apply_box_uv(obj, scale=uv_scale)
    return obj


def create_lathe_mesh(name, profile_rz, radial_segs, col, mat=None, cap_bottom=True, cap_top=True, uv_v_scale=1.0):
    """
    Revolve a list of (r, z) profile points around Z axis.
    Generates clean cylindrical UVs (u around angle, v along profile arc length).
    """
    bm = bmesh.new()
    rings = []
    n_prof = len(profile_rz)
    # Compute cumulative arc length for V coordinate
    arc = [0.0]
    for i in range(1, n_prof):
        dr = profile_rz[i][0] - profile_rz[i - 1][0]
        dz = profile_rz[i][1] - profile_rz[i - 1][1]
        arc.append(arc[-1] + math.hypot(dr, dz))
    total_arc = max(arc[-1], 1e-6)

    for r, z in profile_rz:
        ring = []
        for j in range(radial_segs):
            ang = 2.0 * math.pi * j / radial_segs
            x = r * math.cos(ang)
            y = r * math.sin(ang)
            ring.append(bm.verts.new((x, y, z)))
        rings.append(ring)

    uv_layer = bm.loops.layers.uv.verify()
    for i in range(n_prof - 1):
        v0 = (arc[i] / total_arc) * uv_v_scale
        v1 = (arc[i + 1] / total_arc) * uv_v_scale
        for j in range(radial_segs):
            jn = (j + 1) % radial_segs
            u0 = j / radial_segs
            u1 = (j + 1) / radial_segs
            try:
                f = bm.faces.new((rings[i][j], rings[i][jn], rings[i + 1][jn], rings[i + 1][j]))
                f.loops[0][uv_layer].uv = (u0, v0)
                f.loops[1][uv_layer].uv = (u1, v0)
                f.loops[2][uv_layer].uv = (u1, v1)
                f.loops[3][uv_layer].uv = (u0, v1)
            except ValueError:
                pass

    if cap_bottom and profile_rz[0][0] > 1e-5:
        c = bm.verts.new((0.0, 0.0, profile_rz[0][1]))
        for j in range(radial_segs):
            jn = (j + 1) % radial_segs
            try:
                f = bm.faces.new((rings[0][jn], rings[0][j], c))
                for lp in f.loops:
                    lp[uv_layer].uv = (0.5, 0.0)
            except ValueError:
                pass

    if cap_top and profile_rz[-1][0] > 1e-5:
        c = bm.verts.new((0.0, 0.0, profile_rz[-1][1]))
        for j in range(radial_segs):
            jn = (j + 1) % radial_segs
            try:
                f = bm.faces.new((rings[-1][j], rings[-1][jn], c))
                for lp in f.loops:
                    lp[uv_layer].uv = (0.5, 1.0)
            except ValueError:
                pass

    return mesh_from_bm(name, bm, col, mat=mat, smooth=True)


# ---------------------------------------------------------------------------
# Procedural Numpy Image & PBR Material Generators
# ---------------------------------------------------------------------------
def image_from_rgba(name, rgba_float, colorspace='sRGB'):
    """Create a packed bpy.data.images from a (H, W, 4) float32 numpy array in [0, 1]."""
    h, w, _ = rgba_float.shape
    img = bpy.data.images.new(name, width=w, height=h, alpha=True, float_buffer=False)
    img.colorspace_settings.name = colorspace
    # Blender expects bottom-to-top flattened RGBA
    arr = np.clip(rgba_float, 0.0, 1.0).astype(np.float32)
    img.pixels.foreach_set(arr.ravel())
    img.pack()
    return img


def height_to_normal(height_2d, strength=3.0):
    """Convert a (H, W) float heightfield into a tangent-space RGB normal map (H, W, 4) in [0, 1]."""
    # Sobel / central finite differences with wrap-around
    dx = (np.roll(height_2d, -1, axis=1) - np.roll(height_2d, 1, axis=1)) * 0.5 * strength
    dy = (np.roll(height_2d, -1, axis=0) - np.roll(height_2d, 1, axis=0)) * 0.5 * strength
    nx = -dx
    ny = -dy
    nz = np.ones_like(height_2d)
    norm = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-8
    out = np.zeros((height_2d.shape[0], height_2d.shape[1], 4), dtype=np.float32)
    out[..., 0] = (nx / norm) * 0.5 + 0.5
    out[..., 1] = (ny / norm) * 0.5 + 0.5
    out[..., 2] = (nz / norm) * 0.5 + 0.5
    out[..., 3] = 1.0
    return out


def value_noise_2d(h, w, grid_y, grid_x, seed=42):
    """Smooth tileable 2D value noise using numpy bilinear interpolation."""
    rng = np.random.default_rng(seed)
    grid = rng.random((grid_y, grid_x), dtype=np.float32)
    ys = np.linspace(0, grid_y, h, endpoint=False)
    xs = np.linspace(0, grid_x, w, endpoint=False)
    yi = np.floor(ys).astype(np.int32)
    xi = np.floor(xs).astype(np.int32)
    yf = ys - yi
    xf = xs - xi
    # Smoothstep
    yf = yf * yf * (3.0 - 2.0 * yf)
    xf = xf * xf * (3.0 - 2.0 * xf)
    y0 = yi % grid_y
    y1 = (yi + 1) % grid_y
    x0 = xi % grid_x
    x1 = (xi + 1) % grid_x
    v00 = grid[np.ix_(y0, x0)]
    v10 = grid[np.ix_(y0, x1)]
    v01 = grid[np.ix_(y1, x0)]
    v11 = grid[np.ix_(y1, x1)]
    vx0 = v00 * (1.0 - xf[None, :]) + v10 * xf[None, :]
    vx1 = v01 * (1.0 - xf[None, :]) + v11 * xf[None, :]
    return vx0 * (1.0 - yf[:, None]) + vx1 * yf[:, None]


def fbm_2d(h, w, base_grid=8, octaves=4, seed=42):
    acc = np.zeros((h, w), dtype=np.float32)
    amp = 0.5
    norm = 0.0
    for k in range(octaves):
        g = base_grid * (2 ** k)
        acc += amp * value_noise_2d(h, w, g, g, seed=seed + k * 13)
        norm += amp
        amp *= 0.5
    return acc / max(norm, 1e-6)


# Crisp 5x7 pixel font for crisp procedural decals (chalkboard menu, machine LED, sleeve emblem)
FONT_5X7 = {
    'A': ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    'B': ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    'C': ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    'D': ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    'E': ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    'F': ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    'G': ["01110", "10001", "10000", "10111", "10001", "10001", "01110"],
    'H': ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    'I': ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    'J': ["00111", "00010", "00010", "00010", "10010", "10010", "01100"],
    'K': ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    'L': ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    'M': ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    'N': ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    'O': ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    'P': ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    'Q': ["01110", "10001", "10001", "10001", "10101", "10010", "01101"],
    'R': ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    'S': ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    'T': ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    'U': ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    'V': ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    'W': ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    'X': ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    'Y': ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    'Z': ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    '0': ["01110", "10011", "10101", "10101", "11001", "10001", "01110"],
    '1': ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    '2': ["01110", "10001", "00001", "00110", "01000", "10000", "11111"],
    '3': ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    '4': ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    '5': ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    '6': ["01110", "10000", "11110", "10001", "10001", "10001", "01110"],
    '7': ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    '8': ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    '9': ["01110", "10001", "10001", "01111", "00001", "00001", "01110"],
    '-': ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    '.': ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    ':': ["00000", "01100", "01100", "00000", "01100", "01100", "00000"],
    '/': ["00001", "00010", "00100", "00100", "01000", "10000", "00000"],
    '&': ["01100", "10010", "10100", "01000", "10101", "10010", "01101"],
    '!': ["00100", "00100", "00100", "00100", "00100", "00000", "00100"],
    '*': ["00100", "10101", "01110", "11111", "01110", "10101", "00100"],
    '°': ["01100", "10010", "01100", "00000", "00000", "00000", "00000"],
    '¥': ["10001", "01010", "00100", "11111", "00100", "11111", "00100"],
    ' ': ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
}


def draw_text(img_rgba, text, cx, cy, scale, color_rgb, align='center', alpha=1.0):
    """Draw crisp bitmap text onto a bottom-up (H, W, 4) numpy image."""
    h, w, _ = img_rgba.shape
    char_w = 6 * scale
    total_w = len(text) * char_w - scale
    if align == 'center':
        x0 = int(cx - total_w * 0.5)
    elif align == 'right':
        x0 = int(cx - total_w)
    else:
        x0 = int(cx)
    # In bottom-up image, row 0 of glyph is TOP (higher y)
    y_top = int(cy + 3.5 * scale)
    c = np.array(color_rgb, dtype=np.float32)
    for idx, ch in enumerate(text.upper()):
        glyph = FONT_5X7.get(ch, FONT_5X7[' '])
        gx = x0 + idx * char_w
        for r_idx, row in enumerate(glyph):
            for c_idx, bit in enumerate(row):
                if bit == '1':
                    px0 = gx + c_idx * scale
                    px1 = px0 + scale
                    py1 = y_top - r_idx * scale
                    py0 = py1 - scale
                    if px1 > 0 and px0 < w and py1 > 0 and py0 < h:
                        x_a, x_b = max(0, px0), min(w, px1)
                        y_a, y_b = max(0, py0), min(h, py1)
                        img_rgba[y_a:y_b, x_a:x_b, :3] = (
                            img_rgba[y_a:y_b, x_a:x_b, :3] * (1.0 - alpha) + c * alpha
                        )


def make_pbr_material(
    name,
    base_color=(0.8, 0.8, 0.8, 1.0),
    metallic=0.0,
    roughness=0.5,
    albedo_img=None,
    normal_img=None,
    normal_strength=1.0,
    roughness_img=None,
    emissive_img=None,
    emissive_color=None,
    emissive_strength=0.0,
    alpha=1.0,
    coat_weight=0.0,
    coat_roughness=0.1,
):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new('ShaderNodeOutputMaterial')
    out.location = (400, 0)
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.location = (0, 0)
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])

    bsdf.inputs['Base Color'].default_value = base_color
    bsdf.inputs['Metallic'].default_value = metallic
    bsdf.inputs['Roughness'].default_value = roughness
    bsdf.inputs['Alpha'].default_value = alpha
    if coat_weight > 0.0 and 'Coat Weight' in bsdf.inputs:
        bsdf.inputs['Coat Weight'].default_value = coat_weight
        bsdf.inputs['Coat Roughness'].default_value = coat_roughness

    if alpha < 0.999:
        mat.blend_method = 'BLEND' if hasattr(mat, 'blend_method') else 'HASHED'

    if albedo_img is not None:
        tex = nt.nodes.new('ShaderNodeTexImage')
        tex.image = albedo_img
        tex.location = (-350, 250)
        nt.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])

    if roughness_img is not None:
        rtex = nt.nodes.new('ShaderNodeTexImage')
        rtex.image = roughness_img
        rtex.location = (-350, -50)
        nt.links.new(rtex.outputs['Color'], bsdf.inputs['Roughness'])

    if normal_img is not None:
        ntex = nt.nodes.new('ShaderNodeTexImage')
        ntex.image = normal_img
        ntex.location = (-550, -320)
        nmap = nt.nodes.new('ShaderNodeNormalMap')
        nmap.inputs['Strength'].default_value = normal_strength
        nmap.location = (-250, -320)
        nt.links.new(ntex.outputs['Color'], nmap.inputs['Color'])
        nt.links.new(nmap.outputs['Normal'], bsdf.inputs['Normal'])

    if emissive_img is not None:
        etex = nt.nodes.new('ShaderNodeTexImage')
        etex.image = emissive_img
        etex.location = (-350, -600)
        nt.links.new(etex.outputs['Color'], bsdf.inputs['Emission Color'])
        bsdf.inputs['Emission Strength'].default_value = emissive_strength
    elif emissive_color is not None and emissive_strength > 0.0:
        bsdf.inputs['Emission Color'].default_value = emissive_color
        bsdf.inputs['Emission Strength'].default_value = emissive_strength

    return mat


# ---------------------------------------------------------------------------
# Procedural Texture Factories
# ---------------------------------------------------------------------------
def build_waffle_textures():
    """Generate 512x512 toasted waffle albedo + normal + 256x256 roughness."""
    W, H = 512, 512
    u = np.linspace(0.0, 1.0, W, endpoint=False)[None, :]
    v = np.linspace(0.0, 1.0, H, endpoint=False)[:, None]  # v=0 tip, v=1 top rim

    # 45-degree diagonal diamond grid (matches our 3D mesh displacement frequency!)
    freq_u = 18.0
    freq_v = 14.0
    d1 = (u * freq_u + v * freq_v) % 1.0
    d2 = (u * freq_u - v * freq_v) % 1.0
    # Crisp raised ridge profile at cell borders, recessed flat-ish pocket inside
    r1 = np.abs(d1 - 0.5) * 2.0  # 0 at pocket center, 1 at ridge center
    r2 = np.abs(d2 - 0.5) * 2.0
    ridge = np.maximum(r1, r2)
    # Sharp crisp waffle iron bevel curve
    waffle_h = np.clip((ridge - 0.58) / 0.34, 0.0, 1.0)
    waffle_h = waffle_h * waffle_h * (3.0 - 2.0 * waffle_h)

    # Fine baked biscuit pores & golden blotch variation
    pores = fbm_2d(H, W, base_grid=24, octaves=3, seed=101)
    toast_blotch = fbm_2d(H, W, base_grid=6, octaves=3, seed=202)

    height = waffle_h * 0.85 + pores * 0.15

    # Warm golden-brown baked gradient:
    # - Crisp toasted amber-brown along top rim (v -> 1.0), bottom tip (v -> 0.0), and seam (u near 0/1)
    rim_toast = np.clip((v - 0.82) / 0.18, 0.0, 1.0) ** 1.6
    tip_toast = np.clip((0.16 - v) / 0.16, 0.0, 1.0) ** 1.5
    seam_dist = np.minimum(u, 1.0 - u)
    seam_toast = np.clip((0.06 - seam_dist) / 0.06, 0.0, 1.0) ** 1.5
    edge_dark = np.clip(rim_toast * 0.78 + tip_toast * 0.55 + seam_toast * 0.45, 0.0, 1.0)

    # Rich Pixar/anime-90% appetizing golden waffle palette
    c_pocket = np.array([0.48, 0.25, 0.08], dtype=np.float32)   # deeply toasted warm pocket
    c_ridge = np.array([0.85, 0.57, 0.24], dtype=np.float32)    # crisp golden-honey ridge
    c_crispy = np.array([0.34, 0.16, 0.05], dtype=np.float32)   # caramelized crispy edge

    col = c_pocket * (1.0 - waffle_h[..., None]) + c_ridge * waffle_h[..., None]
    # Add natural oven-baked warm tonal mottling
    col *= (0.88 + 0.22 * toast_blotch[..., None] - 0.08 * (1.0 - pores[..., None]))
    col = col * (1.0 - edge_dark[..., None] * 0.58) + c_crispy * (edge_dark[..., None] * 0.58)

    albedo = np.ones((H, W, 4), dtype=np.float32)
    albedo[..., :3] = np.clip(col, 0.0, 1.0)

    normal = height_to_normal(height, strength=4.2)

    # Roughness: matte dry biscuit pockets (0.78), slightly satin caramelized ridges & rim (0.52)
    r_val = 0.78 - 0.18 * waffle_h - 0.10 * edge_dark + 0.08 * (pores - 0.5)
    r_val = np.clip(r_val, 0.44, 0.88)
    r_small = r_val[::2, ::2]
    rough = np.ones((H // 2, W // 2, 4), dtype=np.float32)
    rough[..., 0] = r_small
    rough[..., 1] = r_small
    rough[..., 2] = r_small

    return (
        image_from_rgba("Waffle_Albedo", albedo, 'sRGB'),
        image_from_rgba("Waffle_Normal", normal, 'Non-Color'),
        image_from_rgba("Waffle_Roughness", rough, 'Non-Color'),
    )


def build_sleeve_textures():
    """Generate 512x512 cream linen paper napkin sleeve with crisp artisanal shop emblem."""
    W, H = 512, 512
    u = np.linspace(0.0, 1.0, W, endpoint=False)[None, :]
    v = np.linspace(0.0, 1.0, H, endpoint=False)[:, None]  # v=0 bottom, v=1 top collar

    # Linen weave micro-grain
    weave_x = np.sin(u * 2.0 * np.pi * 160.0) * 0.5 + 0.5
    weave_y = np.sin(v * 2.0 * np.pi * 160.0) * 0.5 + 0.5
    fiber = fbm_2d(H, W, base_grid=16, octaves=3, seed=303)
    paper_h = 0.35 * weave_x + 0.35 * weave_y + 0.30 * fiber

    # Base warm cream craft paper
    cream = np.array([0.97, 0.94, 0.87], dtype=np.float32)
    mint = np.array([0.62, 0.81, 0.73], dtype=np.float32)
    gold = np.array([0.78, 0.58, 0.22], dtype=np.float32)
    espresso = np.array([0.24, 0.16, 0.11], dtype=np.float32)

    img = np.ones((H, W, 4), dtype=np.float32)
    img[..., :3] = cream * (0.96 + 0.05 * (fiber[..., None] - 0.5))

    # Subtle vertical pastel mint artisan stripes across lower sleeve
    stripe = (np.sin(u * 2.0 * np.pi * 24.0) > 0.45).astype(np.float32) * (v < 0.86).astype(np.float32)
    img[..., :3] = img[..., :3] * (1.0 - 0.14 * stripe[..., None]) + mint * (0.14 * stripe[..., None])

    # Crisp pastel mint band & double gold pinstripe near top collar (v in [0.85, 0.96])
    top_band = ((v >= 0.86) & (v <= 0.95)).astype(np.float32)
    img[..., :3] = img[..., :3] * (1.0 - top_band[..., None]) + mint * top_band[..., None]
    gold_line = (
        ((np.abs(v - 0.85) < 0.008) | (np.abs(v - 0.955) < 0.007) | (np.abs(v - 0.14) < 0.008))
    ).astype(np.float32)
    img[..., :3] = img[..., :3] * (1.0 - gold_line[..., None]) + gold * gold_line[..., None]

    # Front-facing circular shop emblem centered at u = 0.5 (which we map to Blender -Y / Three.js +Z!)
    # Aspect-corrected radius around (u=0.5, v=0.54)
    du = (u - 0.50) * 1.45
    dv = (v - 0.54) * 1.0
    dist = np.sqrt(du * du + dv * dv)

    # Cream medallion disc + crisp gold double-ring + mint inner accent
    medallion = (dist < 0.24).astype(np.float32)
    ring_outer = ((dist >= 0.22) & (dist <= 0.242)).astype(np.float32)
    ring_inner = ((dist >= 0.195) & (dist <= 0.205)).astype(np.float32)
    img[..., :3] = img[..., :3] * (1.0 - medallion[..., None]) + cream * medallion[..., None]
    img[..., :3] = img[..., :3] * (1.0 - ring_outer[..., None]) + gold * ring_outer[..., None]
    img[..., :3] = img[..., :3] * (1.0 - ring_inner[..., None]) + mint * ring_inner[..., None]

    # Cute crisp graphic soft-serve swirl icon inside upper half of medallion
    # 3 stacked tapering rounded ovals + cone triangle
    icon_cx, icon_cy = 0.50, 0.57
    iu = (u - icon_cx) * 1.45
    iv = (v - icon_cy)
    tier1 = ((iu / 0.068) ** 2 + ((iv - 0.005) / 0.022) ** 2) < 1.0
    tier2 = ((iu / 0.048) ** 2 + ((iv - 0.032) / 0.020) ** 2) < 1.0
    tier3 = ((iu / 0.028) ** 2 + ((iv - 0.056) / 0.018) ** 2) < 1.0
    peak = (np.abs(iu) < np.maximum(0.0, 0.016 * (1.0 - (iv - 0.068) / 0.032))) & (iv >= 0.068) & (iv <= 0.100)
    cone_tri = (iv < -0.012) & (iv > -0.088) & (np.abs(iu) < (iv + 0.088) * 0.62)
    swirl_mask = (tier1 | tier2 | tier3 | peak).astype(np.float32)
    cone_mask = cone_tri.astype(np.float32)
    img[..., :3] = img[..., :3] * (1.0 - swirl_mask[..., None]) + mint * swirl_mask[..., None]
    img[..., :3] = img[..., :3] * (1.0 - cone_mask[..., None]) + gold * cone_mask[..., None]

    # Crisp emblem typography
    draw_text(img, "SWIRL", cx=W * 0.5, cy=H * 0.445, scale=3, color_rgb=espresso)
    draw_text(img, "* ARTISAN *", cx=W * 0.5, cy=H * 0.39, scale=2, color_rgb=gold)

    # Embossed normal map
    emboss_h = paper_h * 0.35 + (ring_outer + ring_inner) * 0.65
    normal = height_to_normal(emboss_h[::2, ::2], strength=1.6)

    return (
        image_from_rgba("Sleeve_Albedo", img, 'sRGB'),
        image_from_rgba("Sleeve_Normal", normal, 'Non-Color'),
    )


def build_brushed_steel_textures():
    """Generate 512x512 fine horizontal brushed stainless steel albedo, roughness, normal."""
    W, H = 512, 512
    # Fine horizontal anisotropic grain
    rng = np.random.default_rng(77)
    row_streaks = rng.normal(0.0, 1.0, (H, 1)).astype(np.float32)
    fine_streaks = value_noise_2d(H, W, 256, 8, seed=78)
    med_streaks = value_noise_2d(H, W, 96, 4, seed=79)
    grain = np.clip(0.5 + 0.16 * row_streaks + 0.25 * (fine_streaks - 0.5) + 0.22 * (med_streaks - 0.5), 0.0, 1.0)

    # Cool clean commercial stainless steel albedo
    albedo = np.ones((H, W, 4), dtype=np.float32)
    base = 0.78 + 0.11 * (grain - 0.5)
    albedo[..., 0] = np.clip(base * 0.98, 0.0, 1.0)
    albedo[..., 1] = np.clip(base * 0.99, 0.0, 1.0)
    albedo[..., 2] = np.clip(base * 1.02, 0.0, 1.0)

    # Roughness variation along brush strokes (0.19 .. 0.35)
    rough = np.ones((H, W, 4), dtype=np.float32)
    r = np.clip(0.26 + 0.13 * (grain - 0.5), 0.17, 0.38)
    rough[..., 0] = r
    rough[..., 1] = r
    rough[..., 2] = r

    normal = height_to_normal(grain, strength=1.1)

    return (
        image_from_rgba("Steel_Albedo", albedo, 'sRGB'),
        image_from_rgba("Steel_Roughness", rough, 'Non-Color'),
        image_from_rgba("Steel_Normal", normal, 'Non-Color'),
    )


def build_machine_panel_textures():
    """Generate crisp front LED temperature readout & artisanal nameplate (512x256)."""
    W, H = 512, 256
    albedo = np.ones((H, W, 4), dtype=np.float32)
    emissive = np.zeros((H, W, 4), dtype=np.float32)
    emissive[..., 3] = 1.0

    # Deep satin charcoal brushed fascia plate
    grain = value_noise_2d(H, W, 128, 6, seed=91)
    albedo[..., 0] = 0.09 + 0.03 * grain
    albedo[..., 1] = 0.10 + 0.03 * grain
    albedo[..., 2] = 0.12 + 0.03 * grain

    # Brushed gold thin border frame
    gold = np.array([0.84, 0.67, 0.30], dtype=np.float32)
    albedo[8:14, 12:W - 12, :3] = gold
    albedo[H - 14:H - 8, 12:W - 12, :3] = gold
    albedo[8:H - 8, 12:18, :3] = gold
    albedo[8:H - 8, W - 18:W - 12, :3] = gold

    # Recessed dark glass LED screen box on the left
    albedo[48:156, 36:256, :3] = np.array([0.02, 0.04, 0.05], dtype=np.float32)
    # Glowing mint-cyan digital temp "-6.5°C"
    cyan = (0.18, 0.96, 0.80)
    draw_text(albedo, "-6.5°C", cx=146, cy=104, scale=5, color_rgb=cyan)
    draw_text(emissive, "-6.5°C", cx=146, cy=104, scale=5, color_rgb=cyan)

    # Top title across the fascia
    draw_text(albedo, "SWIRL MASTER PRO-20", cx=W * 0.5, cy=205, scale=3, color_rgb=(0.94, 0.89, 0.78))

    # Status LEDs on the right
    yy, xx = np.mgrid[0:H, 0:W]
    # Green READY LED
    led1 = ((xx - 310) ** 2 + (yy - 125) ** 2) < 13 ** 2
    albedo[led1, :3] = (0.20, 0.95, 0.42)
    emissive[led1, :3] = (0.20, 0.95, 0.42)
    draw_text(albedo, "READY", cx=395, cy=125, scale=3, color_rgb=(0.86, 0.92, 0.88))

    # Warm Amber MIX LED
    led2 = ((xx - 310) ** 2 + (yy - 72) ** 2) < 13 ** 2
    albedo[led2, :3] = (1.0, 0.68, 0.18)
    emissive[led2, :3] = (1.0, 0.68, 0.18)
    draw_text(albedo, "CHILL", cx=395, cy=72, scale=3, color_rgb=(0.95, 0.86, 0.70))

    return (
        image_from_rgba("MachinePanel_Albedo", albedo, 'sRGB'),
        image_from_rgba("MachinePanel_Emissive", emissive, 'sRGB'),
    )


def build_oak_wood_textures():
    """Generate 512x512 warm sunlit Japanese oak woodgrain planks (albedo + normal)."""
    W, H = 512, 512
    u = np.linspace(0.0, 1.0, W, endpoint=False)[None, :]
    v = np.linspace(0.0, 1.0, H, endpoint=False)[:, None]

    # 5 horizontal oak planks with per-plank offset & tone
    n_planks = 5
    plank_id = np.floor(v * n_planks).astype(np.int32)
    plank_v = (v * n_planks) % 1.0
    seam = ((plank_v < 0.025) | (plank_v > 0.975)).astype(np.float32)

    warp = fbm_2d(H, W, base_grid=6, octaves=3, seed=401)
    fine = value_noise_2d(H, W, 128, 12, seed=402)
    # Flowing woodgrain rings stretched along U
    phase = (v * 26.0 + plank_id * 3.7 + warp * 3.2 + 0.18 * np.sin(u * 2.0 * np.pi * 2.0 + plank_id))
    rings = 0.5 + 0.5 * np.sin(phase * 2.0 * np.pi)
    rings = rings ** 1.4

    plank_tones = np.array([0.94, 1.02, 0.97, 1.05, 0.92], dtype=np.float32)
    tone = plank_tones[plank_id % len(plank_tones)]

    c_light = np.array([0.78, 0.56, 0.34], dtype=np.float32)
    c_dark = np.array([0.55, 0.36, 0.19], dtype=np.float32)
    col = (c_dark * (1.0 - rings[..., None]) + c_light * rings[..., None]) * tone[..., None]
    col *= (0.93 + 0.12 * fine[..., None])
    # Darken plank bevel seams
    col *= (1.0 - 0.45 * seam[..., None])

    albedo = np.ones((H, W, 4), dtype=np.float32)
    albedo[..., :3] = np.clip(col, 0.0, 1.0)

    hfield = rings * 0.35 + fine * 0.25 - seam * 0.7
    normal = height_to_normal(hfield, strength=2.0)

    return (
        image_from_rgba("Oak_Albedo", albedo, 'sRGB'),
        image_from_rgba("Oak_Normal", normal, 'Non-Color'),
    )


def build_subway_tile_textures():
    """Generate 512x512 pastel mint-cream handmade ceramic subway tiles (albedo + normal + roughness)."""
    W, H = 512, 512
    u = np.linspace(0.0, 1.0, W, endpoint=False)[None, :]
    v = np.linspace(0.0, 1.0, H, endpoint=False)[:, None]

    rows = 12
    cols = 6
    row_idx = np.floor(v * rows).astype(np.int32)
    u_shift = (u * cols + 0.5 * (row_idx % 2))
    col_idx = np.floor(u_shift).astype(np.int32)
    fu = u_shift % 1.0
    fv = (v * rows) % 1.0

    # Grout line mask
    grout_u = 0.032
    grout_v = 0.058
    in_tile_u = np.clip(np.minimum(fu, 1.0 - fu) / grout_u, 0.0, 1.0)
    in_tile_v = np.clip(np.minimum(fv, 1.0 - fv) / grout_v, 0.0, 1.0)
    bevel_u = np.clip((np.minimum(fu, 1.0 - fu) - grout_u) / 0.06, 0.0, 1.0)
    bevel_v = np.clip((np.minimum(fv, 1.0 - fv) - grout_v) / 0.10, 0.0, 1.0)
    tile_mask = ((in_tile_u >= 1.0) & (in_tile_v >= 1.0)).astype(np.float32)
    tile_height = tile_mask * (0.55 + 0.45 * np.minimum(bevel_u, bevel_v))

    # Subtle handmade glaze ripple + per-tile warm pastel tint variation
    ripple = fbm_2d(H, W, base_grid=12, octaves=2, seed=505)
    tile_height += tile_mask * 0.06 * (ripple - 0.5)

    # Deterministic per-tile hash for subtle artisanal ceramic variation
    tile_hash = ((row_idx * 37 + col_idx * 73) % 19) / 18.0
    c_tile_a = np.array([0.85, 0.93, 0.89], dtype=np.float32)  # sunlit pastel sage-mint cream
    c_tile_b = np.array([0.92, 0.95, 0.91], dtype=np.float32)  # warm ceramic ivory-mint
    c_grout = np.array([0.78, 0.75, 0.69], dtype=np.float32)   # warm mortar grout

    tile_col = c_tile_a * (1.0 - tile_hash[..., None]) + c_tile_b * tile_hash[..., None]
    tile_col *= (0.96 + 0.06 * ripple[..., None])
    col = c_grout * (1.0 - tile_mask[..., None]) + tile_col * tile_mask[..., None]

    albedo = np.ones((H, W, 4), dtype=np.float32)
    albedo[..., :3] = np.clip(col, 0.0, 1.0)

    normal = height_to_normal(tile_height, strength=3.4)

    # Glossy ceramic tiles (0.16) vs matte grout (0.86)
    r = 0.86 * (1.0 - tile_mask) + (0.16 + 0.05 * ripple) * tile_mask
    r_small = r[::2, ::2]
    rough = np.ones((H // 2, W // 2, 4), dtype=np.float32)
    rough[..., 0] = r_small
    rough[..., 1] = r_small
    rough[..., 2] = r_small

    return (
        image_from_rgba("Tile_Albedo", albedo, 'sRGB'),
        image_from_rgba("Tile_Normal", normal, 'Non-Color'),
        image_from_rgba("Tile_Roughness", rough, 'Non-Color'),
    )


def build_chalkboard_texture():
    """Generate 512x512 artisanal gelato cafe chalkboard menu."""
    W, H = 512, 512
    dust = fbm_2d(H, W, base_grid=8, octaves=4, seed=606)
    img = np.ones((H, W, 4), dtype=np.float32)
    # Deep matte cafe chalkboard green-slate with soft chalk smudge glow in center
    yy, xx = np.mgrid[0:H, 0:W]
    rad = np.sqrt(((xx - W * 0.5) / (W * 0.5)) ** 2 + ((yy - H * 0.5) / (H * 0.5)) ** 2)
    smudge = np.clip(1.0 - rad * 0.7, 0.0, 1.0) * dust
    img[..., 0] = 0.08 + 0.06 * smudge
    img[..., 1] = 0.13 + 0.07 * smudge
    img[..., 2] = 0.11 + 0.06 * smudge

    chalk_w = (0.94, 0.93, 0.88)
    chalk_y = (0.98, 0.86, 0.45)
    chalk_p = (0.97, 0.66, 0.72)
    chalk_m = (0.64, 0.90, 0.72)

    # Hand-drawn chalk double border
    b = 22
    img[b:b + 4, b:W - b, :3] = chalk_w
    img[H - b - 4:H - b, b:W - b, :3] = chalk_w
    img[b:H - b, b:b + 4, :3] = chalk_w
    img[b:H - b, W - b - 4:W - b, :3] = chalk_w

    # Header
    draw_text(img, "* SWIRL CAFE *", cx=W * 0.5, cy=432, scale=4, color_rgb=chalk_y)
    draw_text(img, "ARTISAN SOFT SERVE", cx=W * 0.5, cy=386, scale=2, color_rgb=chalk_w)
    # Divider line
    img[362:366, 56:W - 56, :3] = chalk_y

    # Menu items
    draw_text(img, "VANILLA", cx=64, cy=318, scale=3, color_rgb=chalk_w, align='left')
    draw_text(img, "¥450", cx=448, cy=318, scale=3, color_rgb=chalk_y, align='right')

    draw_text(img, "UJI MATCHA", cx=64, cy=266, scale=3, color_rgb=chalk_m, align='left')
    draw_text(img, "¥500", cx=448, cy=266, scale=3, color_rgb=chalk_y, align='right')

    draw_text(img, "BERRY MIX", cx=64, cy=214, scale=3, color_rgb=chalk_p, align='left')
    draw_text(img, "¥550", cx=448, cy=214, scale=3, color_rgb=chalk_y, align='right')

    draw_text(img, "GOLD MANGO", cx=64, cy=162, scale=3, color_rgb=chalk_y, align='left')
    draw_text(img, "¥650", cx=448, cy=162, scale=3, color_rgb=chalk_y, align='right')

    img[124:128, 56:W - 56, :3] = chalk_p
    draw_text(img, "MEGA TOWER  ¥980!", cx=W * 0.5, cy=86, scale=3, color_rgb=chalk_p)
    draw_text(img, "FRESH DAILY", cx=W * 0.5, cy=48, scale=2, color_rgb=chalk_m)

    # Slight chalk dust grain modulation
    img[..., :3] *= (0.90 + 0.15 * dust[..., None])
    return image_from_rgba("Chalkboard_Albedo", img, 'sRGB')


def build_poster_texture():
    """Generate 256x384 warm retro Japanese gelato poster for the left wall."""
    W, H = 256, 384
    u = np.linspace(0.0, 1.0, W)[None, :]
    v = np.linspace(0.0, 1.0, H)[:, None]
    img = np.ones((H, W, 4), dtype=np.float32)

    cream = np.array([0.98, 0.94, 0.85], dtype=np.float32)
    coral = np.array([0.91, 0.45, 0.40], dtype=np.float32)
    mint = np.array([0.55, 0.78, 0.68], dtype=np.float32)
    gold = np.array([0.85, 0.60, 0.24], dtype=np.float32)
    ink = np.array([0.20, 0.16, 0.14], dtype=np.float32)

    img[..., :3] = cream
    # Sunburst circle behind cone
    dist = np.sqrt(((u - 0.5) * 1.0) ** 2 + ((v - 0.56) * 1.5) ** 2)
    sun = (dist < 0.36).astype(np.float32)
    img[..., :3] = img[..., :3] * (1.0 - sun[..., None]) + coral * sun[..., None]

    # Stylized soft-serve cone silhouette in center
    iu = u - 0.5
    iv = v - 0.52
    cone = (iv < 0.0) & (iv > -0.26) & (np.abs(iu) < (iv + 0.26) * 0.62)
    s1 = ((iu / 0.17) ** 2 + ((iv - 0.03) / 0.055) ** 2) < 1.0
    s2 = ((iu / 0.125) ** 2 + ((iv - 0.10) / 0.050) ** 2) < 1.0
    s3 = ((iu / 0.075) ** 2 + ((iv - 0.16) / 0.042) ** 2) < 1.0
    swirl = (s1 | s2 | s3).astype(np.float32)
    img[..., :3] = img[..., :3] * (1.0 - cone[..., None].astype(np.float32)) + gold * cone[..., None].astype(np.float32)
    img[..., :3] = img[..., :3] * (1.0 - swirl[..., None]) + cream * swirl[..., None]

    # Bottom mint ribbon + typography
    img[18:84, 16:W - 16, :3] = mint
    draw_text(img, "GELATO", cx=W * 0.5, cy=344, scale=4, color_rgb=ink)
    draw_text(img, "SOFT SERVE", cx=W * 0.5, cy=58, scale=3, color_rgb=cream)
    draw_text(img, "TOKYO 1998", cx=W * 0.5, cy=32, scale=2, color_rgb=ink)

    return image_from_rgba("Poster_Albedo", img, 'sRGB')


def build_wafer_textures():
    """Generate 512x512 diagonal spiral striped rolled wafer stick (Picola/Pirouette style)."""
    W, H = 512, 512
    u = np.linspace(0.0, 1.0, W, endpoint=False)[None, :]
    v = np.linspace(0.0, 1.0, H, endpoint=False)[:, None]

    # Spiral caramel-chocolate stripe wrapping tightly along the cylinder
    phase = (u * 2.0 + v * 6.5) % 1.0
    stripe_cocoa = np.clip(1.0 - np.abs(phase - 0.5) / 0.17, 0.0, 1.0)
    stripe_cocoa = stripe_cocoa * stripe_cocoa * (3.0 - 2.0 * stripe_cocoa)
    seam_groove = np.exp(-((phase - 0.08) / 0.03) ** 2)

    bake = fbm_2d(H, W, base_grid=16, octaves=3, seed=707)

    c_wafer = np.array([0.89, 0.70, 0.42], dtype=np.float32)
    c_cocoa = np.array([0.28, 0.13, 0.06], dtype=np.float32)
    c_toast = np.array([0.74, 0.49, 0.22], dtype=np.float32)

    col = c_wafer * (1.0 - stripe_cocoa[..., None]) + c_cocoa * stripe_cocoa[..., None]
    col = col * (0.90 + 0.16 * bake[..., None]) - 0.12 * seam_groove[..., None] * (col - c_toast)

    albedo = np.ones((H, W, 4), dtype=np.float32)
    albedo[..., :3] = np.clip(col, 0.0, 1.0)

    hfield = 0.6 * bake - 0.55 * seam_groove + 0.18 * stripe_cocoa
    normal = height_to_normal(hfield[::2, ::2], strength=2.6)
    return (
        image_from_rgba("Wafer_Albedo", albedo, 'sRGB'),
        image_from_rgba("Wafer_Normal", normal, 'Non-Color'),
    )


def build_gold_crinkle_normal():
    """Generate 256x256 crinkled metallic 24K gold leaf normal map."""
    H, W = 256, 256
    n1 = fbm_2d(H, W, base_grid=10, octaves=4, seed=808)
    # Sharp fold creases using abs(noise - 0.5)
    crease = 1.0 - np.abs(n1 - 0.5) * 2.0
    normal = height_to_normal(crease, strength=4.5)
    return image_from_rgba("GoldLeaf_Normal", normal, 'Non-Color')


# ---------------------------------------------------------------------------
# ASSET 1: waffle_cone.glb
# Origin: (0, 0, 0) at TOP RIM CENTER (glTF Y-up: y=0 rim, y=-1.35 tip, r=0.46)
# ---------------------------------------------------------------------------
def build_waffle_cone_asset():
    clear_scene()
    col = ensure_collection("WaffleCone")

    w_alb, w_nrm, w_rgh = build_waffle_textures()
    mat_waffle = make_pbr_material(
        "Mat_WaffleCone",
        albedo_img=w_alb,
        normal_img=w_nrm,
        normal_strength=1.25,
        roughness_img=w_rgh,
        metallic=0.0,
    )

    s_alb, s_nrm = build_sleeve_textures()
    mat_sleeve = make_pbr_material(
        "Mat_PaperSleeve",
        albedo_img=s_alb,
        normal_img=s_nrm,
        normal_strength=0.65,
        roughness=0.78,
        metallic=0.0,
    )

    # ---- 1. Sculpted 3D Waffle Cone Body (outer wall + rolled spiral lip + inner cavity) ----
    # In Blender Z-up: z = 0.0 at top rim, z = -1.35 at tip.
    # Front (Three.js +Z) is Blender -Y (angle = -pi/2).
    rad_segs = 88
    v_segs = 44
    inner_v_segs = 18
    lip_segs = 6

    rim_r = 0.460
    tip_r = 0.036
    cone_h = 1.35
    wall_t = 0.032

    def spiral_lip_z(theta):
        """Authentic hand-rolled waffle cone top rim: subtle asymmetric spiral wave averaging 0.0."""
        # Seam at theta = +pi/2 (back, +Y in Blender) so front (-Y) is clean & picturesque
        t = ((theta - math.pi * 0.5) % (2.0 * math.pi)) / (2.0 * math.pi)
        # Smooth spiral rise toward overlap edge then gentle step down
        wave = 0.032 * math.sin(theta - 0.4) + 0.016 * math.cos(2.0 * theta + 0.7)
        overlap_lip = 0.028 * math.exp(-((t - 0.94) / 0.09) ** 2) - 0.018 * math.exp(-((t - 0.06) / 0.09) ** 2)
        return wave + overlap_lip

    def seam_radius_step(theta, v_norm):
        """Subtle hand-rolled sheet overlap ridge at the back (+Y)."""
        t = ((theta - math.pi * 0.5) % (2.0 * math.pi)) / (2.0 * math.pi)
        # Smooth ramp from 0 to +0.014 near overlap edge, dropping back across seam
        ramp = 0.014 * (t ** 3) * (1.0 - math.exp(-((1.0 - t) / 0.025) ** 2))
        return ramp * (0.25 + 0.75 * v_norm)

    def waffle_disp(u_norm, v_norm):
        """True 3D diamond-grid waffle embossing height."""
        d1 = (u_norm * 18.0 + v_norm * 14.0) % 1.0
        d2 = (u_norm * 18.0 - v_norm * 14.0) % 1.0
        r1 = abs(d1 - 0.5) * 2.0
        r2 = abs(d2 - 0.5) * 2.0
        ridge = max(r1, r2)
        h = max(0.0, min(1.0, (ridge - 0.58) / 0.34))
        h = h * h * (3.0 - 2.0 * h)
        # Taper relief softly at very bottom tip and right at rim bevel
        fade = min(1.0, v_norm / 0.14) * min(1.0, (1.0 - v_norm) / 0.06)
        return (h - 0.35) * 0.0115 * fade

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    rings = []
    ring_vs = []

    # Outer wall from tip (i=0) to top rim outer edge (i=v_segs)
    for i in range(v_segs + 1):
        v_norm = i / v_segs
        # Slight organic curvature so cone silhouette feels artisanal rather than razor-rigid
        r_base = tip_r + (rim_r - tip_r) * (v_norm ** 0.94)
        # Rounded crispy closed tip at bottom
        if i == 0:
            r_base = tip_r * 0.55
        ring = []
        for j in range(rad_segs):
            u_norm = j / rad_segs
            theta = 2.0 * math.pi * u_norm
            z_top = spiral_lip_z(theta)
            z = -cone_h + (cone_h + z_top) * v_norm
            if i == 0:
                z = -cone_h
            r = r_base + seam_radius_step(theta, v_norm) + waffle_disp(u_norm, v_norm)
            ring.append(bm.verts.new((r * math.cos(theta), r * math.sin(theta), z)))
        rings.append(ring)
        ring_vs.append(v_norm)

    # Rounded rolled top rim lip curving smoothly from outer wall into inner wall
    for k in range(1, lip_segs + 1):
        ang = math.pi * (k / lip_segs)  # 0 = outer edge, pi = inner edge
        ring = []
        for j in range(rad_segs):
            u_norm = j / rad_segs
            theta = 2.0 * math.pi * u_norm
            z_top = spiral_lip_z(theta)
            r_outer = rim_r + seam_radius_step(theta, 1.0)
            r_mid = r_outer - wall_t * 0.5
            r = r_mid + (wall_t * 0.5) * math.cos(ang)
            z = z_top + (wall_t * 0.55) * math.sin(ang)
            ring.append(bm.verts.new((r * math.cos(theta), r * math.sin(theta), z)))
        rings.append(ring)
        ring_vs.append(1.0 - 0.03 * (k / lip_segs))

    # Inner cavity wall extending down to z = -1.18
    for i in range(1, inner_v_segs + 1):
        t = i / inner_v_segs
        v_in = 1.0 - t * 0.88
        r_base = max(0.03, (tip_r + (rim_r - tip_r) * (v_in ** 0.94)) - wall_t)
        ring = []
        for j in range(rad_segs):
            u_norm = j / rad_segs
            theta = 2.0 * math.pi * u_norm
            z_top = spiral_lip_z(theta)
            z = -cone_h + (cone_h + z_top) * v_in
            ring.append(bm.verts.new((r_base * math.cos(theta), r_base * math.sin(theta), z)))
        rings.append(ring)
        ring_vs.append(max(0.05, v_in))

    # Build quad faces with continuous cylindrical UVs
    for i in range(len(rings) - 1):
        va = ring_vs[i]
        vb = ring_vs[i + 1]
        for j in range(rad_segs):
            jn = (j + 1) % rad_segs
            ua = j / rad_segs
            ub = (j + 1) / rad_segs
            f = bm.faces.new((rings[i][j], rings[i][jn], rings[i + 1][jn], rings[i + 1][j]))
            f.loops[0][uv_layer].uv = (ua, va)
            f.loops[1][uv_layer].uv = (ub, va)
            f.loops[2][uv_layer].uv = (ub, vb)
            f.loops[3][uv_layer].uv = (ua, vb)

    # Cap outer bottom tip cleanly
    tip_center = bm.verts.new((0.0, 0.0, -cone_h - 0.012))
    for j in range(rad_segs):
        jn = (j + 1) % rad_segs
        f = bm.faces.new((rings[0][jn], rings[0][j], tip_center))
        for lp in f.loops:
            lp[uv_layer].uv = (0.5, 0.02)

    # Cap inner cavity bottom
    in_center = bm.verts.new((0.0, 0.0, -cone_h * 0.89))
    for j in range(rad_segs):
        jn = (j + 1) % rad_segs
        f = bm.faces.new((rings[-1][j], rings[-1][jn], in_center))
        for lp in f.loops:
            lp[uv_layer].uv = (0.5, 0.15)

    cone_obj = mesh_from_bm("WaffleCone_Body", bm, col, mat=mat_waffle, smooth=True)

    # ---- 2. Folded Paper Napkin Sleeve wrapping lower half ----
    # Covers z from -1.365 up to ~ -0.54 with an authentic angled overlapped front-to-back collar
    s_rad = 64
    s_v = 18
    bm_s = bmesh.new()
    uv_s = bm_s.loops.layers.uv.verify()
    s_rings = []

    for i in range(s_v + 1):
        t = i / s_v  # 0 at bottom tip, 1 at upper sleeve collar
        ring = []
        for j in range(s_rad):
            u_norm = j / s_rad
            # Map u = 0.5 to theta = -pi/2 (Blender -Y = Three.js +Z front!)
            theta = -math.pi * 0.5 + (u_norm - 0.5) * 2.0 * math.pi
            # Slightly angled artisan folded paper collar (sweeps gracefully higher in back)
            z_top = -0.58 + 0.065 * math.sin(theta) + 0.025 * math.cos(2.0 * theta)
            z_bot = -1.365
            z = z_bot + (z_top - z_bot) * t
            # Match underlying cone radius + crisp paper clearance + subtle top flare
            v_cone = max(0.0, min(1.0, (z + cone_h) / cone_h))
            r_cone = tip_r + (rim_r - tip_r) * (v_cone ** 0.94)
            # Crisp paper overlap step at u=0/1 (back of cone)
            overlap = 0.008 * (u_norm ** 2) * (1.0 - math.exp(-((1.0 - u_norm) / 0.04) ** 2))
            flare = 0.012 * (t ** 3)
            r = r_cone + 0.015 + overlap + flare
            ring.append(bm_s.verts.new((r * math.cos(theta), r * math.sin(theta), z)))
        s_rings.append(ring)

    for i in range(s_v):
        va = i / s_v
        vb = (i + 1) / s_v
        for j in range(s_rad):
            jn = (j + 1) % s_rad
            ua = j / s_rad
            ub = (j + 1) / s_rad
            f = bm_s.faces.new((s_rings[i][j], s_rings[i][jn], s_rings[i + 1][jn], s_rings[i + 1][j]))
            f.loops[0][uv_s].uv = (ua, va)
            f.loops[1][uv_s].uv = (ub, va)
            f.loops[2][uv_s].uv = (ub, vb)
            f.loops[3][uv_s].uv = (ua, vb)

    sleeve_obj = mesh_from_bm("WaffleCone_Sleeve", bm_s, col, mat=mat_sleeve, smooth=True)
    # Give paper sleeve crisp real thickness via Solidify modifier
    sol = sleeve_obj.modifiers.new(name="Solidify", type='SOLIDIFY')
    sol.thickness = 0.0075
    sol.offset = 0.8
    bpy.context.view_layer.objects.active = sleeve_obj
    sleeve_obj.select_set(True)
    bpy.ops.object.modifier_apply(modifier=sol.name)
    sleeve_obj.select_set(False)
    set_smooth(sleeve_obj)

    out_path = os.path.join(ASSETS_DIR, "waffle_cone.glb")
    export_glb(out_path)
    return inspect_exported_scene("waffle_cone.glb", out_path)


# ---------------------------------------------------------------------------
# ASSET 2: soft_machine.glb
# Origin: (0, 0, 0) at 8-POINT STAR NOZZLE TIP CENTER (facing -Y in Blender -> +Z in glTF)
# Child node: "LeverPivot" pivoting around +X axis to pull lever down toward viewer
# ---------------------------------------------------------------------------
def build_soft_machine_asset():
    clear_scene()
    col = ensure_collection("SoftMachine")

    st_alb, st_rgh, st_nrm = build_brushed_steel_textures()
    mat_steel = make_pbr_material(
        "Mat_BrushedSteel",
        albedo_img=st_alb,
        roughness_img=st_rgh,
        normal_img=st_nrm,
        normal_strength=0.45,
        metallic=0.92,
    )
    mat_chrome = make_pbr_material(
        "Mat_Chrome",
        base_color=(0.94, 0.95, 0.97, 1.0),
        metallic=0.98,
        roughness=0.10,
    )
    mat_dark_metal = make_pbr_material(
        "Mat_DarkMetal",
        base_color=(0.11, 0.12, 0.14, 1.0),
        metallic=0.78,
        roughness=0.38,
    )
    mat_delrin_white = make_pbr_material(
        "Mat_FoodAcetal",
        base_color=(0.95, 0.94, 0.91, 1.0),
        metallic=0.0,
        roughness=0.22,
        coat_weight=0.35,
    )
    mat_sage_accent = make_pbr_material(
        "Mat_ArtisanSage",
        base_color=(0.55, 0.75, 0.67, 1.0),
        metallic=0.08,
        roughness=0.24,
        coat_weight=0.45,
    )
    mat_cherry_grip = make_pbr_material(
        "Mat_CherryGrip",
        base_color=(0.56, 0.025, 0.04, 1.0),
        metallic=0.0,
        roughness=0.12,
        coat_weight=0.85,
        coat_roughness=0.05,
    )
    mat_rubber = make_pbr_material(
        "Mat_Rubber",
        base_color=(0.08, 0.08, 0.09, 1.0),
        metallic=0.0,
        roughness=0.82,
    )
    p_alb, p_emi = build_machine_panel_textures()
    mat_panel = make_pbr_material(
        "Mat_FrontPanel",
        albedo_img=p_alb,
        emissive_img=p_emi,
        emissive_strength=2.4,
        metallic=0.35,
        roughness=0.28,
    )
    mat_badge_vanilla = make_pbr_material(
        "Mat_BadgeVanilla",
        base_color=(0.99, 0.94, 0.78, 1.0),
        emissive_color=(1.0, 0.94, 0.78, 1.0),
        emissive_strength=0.45,
        roughness=0.18,
    )
    mat_badge_matcha = make_pbr_material(
        "Mat_BadgeMatcha",
        base_color=(0.48, 0.74, 0.42, 1.0),
        emissive_color=(0.48, 0.76, 0.42, 1.0),
        emissive_strength=0.45,
        roughness=0.18,
    )
    mat_frosted_dome = make_pbr_material(
        "Mat_HopperDome",
        base_color=(0.92, 0.96, 0.98, 1.0),
        metallic=0.0,
        roughness=0.14,
        alpha=0.52,
    )

    body_parts = []

    # ---- 1. Detailed 8-Point Star Dispenser Nozzle RIGHT AT (0, 0, 0) ----
    # In Blender Z-up, nozzle tip plane is at z = 0.0, extending upward to z = +0.185
    bm_noz = bmesh.new()
    pts = 64  # 8 star points * 8 samples per point for razor-crisp star flutes
    z_levels = [
        (0.000, 0.150, 0.076),  # exact nozzle tip opening at z=0 with crisp deep 8-point star flutes
        (0.015, 0.156, 0.080),  # chamfered tip bevel
        (0.115, 0.164, 0.096),  # sculpted 8-ridge star flute barrel
        (0.165, 0.172, 0.158),  # smooth transition to circular collar
        (0.185, 0.172, 0.172),
    ]
    n_rings = []
    for z, r_out, r_in in z_levels:
        ring = []
        for k in range(pts):
            ang = 2.0 * math.pi * k / pts
            # Sharp 8-point star wave
            s = (0.5 + 0.5 * math.cos(8.0 * ang)) ** 1.35
            r = r_in + (r_out - r_in) * s
            ring.append(bm_noz.verts.new((r * math.cos(ang), r * math.sin(ang), z)))
        n_rings.append(ring)

    # Inner recessed throat wall (so looking up into nozzle shows real 8-point cavity!)
    inner_levels = [
        (0.000, 0.112, 0.056),
        (0.060, 0.100, 0.054),
        (0.120, 0.080, 0.052),
    ]
    in_rings = []
    for z, r_out, r_in in inner_levels:
        ring = []
        for k in range(pts):
            ang = 2.0 * math.pi * k / pts
            s = (0.5 + 0.5 * math.cos(8.0 * ang)) ** 1.35
            r = r_in + (r_out - r_in) * s
            ring.append(bm_noz.verts.new((r * math.cos(ang), r * math.sin(ang), z)))
        in_rings.append(ring)

    for i in range(len(n_rings) - 1):
        for k in range(pts):
            kn = (k + 1) % pts
            bm_noz.faces.new((n_rings[i][k], n_rings[i][kn], n_rings[i + 1][kn], n_rings[i + 1][k]))

    # Connect nozzle tip rim to inner throat
    for k in range(pts):
        kn = (k + 1) % pts
        bm_noz.faces.new((in_rings[0][k], in_rings[0][kn], n_rings[0][kn], n_rings[0][k]))

    for i in range(len(in_rings) - 1):
        for k in range(pts):
            kn = (k + 1) % pts
            bm_noz.faces.new((in_rings[i + 1][k], in_rings[i + 1][kn], in_rings[i][kn], in_rings[i][k]))

    # Cap deep inside throat
    c_in = bm_noz.verts.new((0.0, 0.0, 0.122))
    for k in range(pts):
        kn = (k + 1) % pts
        bm_noz.faces.new((in_rings[-1][k], in_rings[-1][kn], c_in))

    nozzle_obj = mesh_from_bm("Nozzle_StarTip", bm_noz, col, mat=mat_chrome, smooth=True)
    apply_box_uv(nozzle_obj, scale=4.0)

    # Knurled white food-grade acetal retaining nut right above the star tip (z = 0.165 .. 0.275)
    bm_nut = bmesh.new()
    nut_segs = 48
    nut_prof = [(0.168, 0.165), (0.198, 0.175), (0.200, 0.262), (0.180, 0.276)]
    nut_rings = []
    for r, z in nut_prof:
        ring = []
        for k in range(nut_segs):
            ang = 2.0 * math.pi * k / nut_segs
            knurl = 0.008 * math.sin(24.0 * ang) if 0.172 < z < 0.268 else 0.0
            rr = r + knurl
            ring.append(bm_nut.verts.new((rr * math.cos(ang), rr * math.sin(ang), z)))
        nut_rings.append(ring)
    for i in range(len(nut_rings) - 1):
        for k in range(nut_segs):
            kn = (k + 1) % nut_segs
            bm_nut.faces.new((nut_rings[i][k], nut_rings[i][kn], nut_rings[i + 1][kn], nut_rings[i + 1][k]))
    nut_obj = mesh_from_bm("Nozzle_Collar", bm_nut, col, mat=mat_delrin_white, smooth=True)
    apply_box_uv(nut_obj, scale=4.0)
    body_parts.append(nut_obj)

    # ---- 2. Dispensing Cooling Cylinder Head (z = 0.25..1.05, y = -0.20..+0.42) ----
    # Heavy machined front block
    head_block = create_beveled_box(
        "HeadBlock", (0.64, 0.56, 0.78), (0.0, 0.08, 0.64),
        bevel_w=0.045, col=col, mat=mat_delrin_white, segments=3, uv_scale=1.5
    )
    body_parts.append(head_block)

    # Brushed stainless steel front armor plate on head
    head_plate = create_beveled_box(
        "HeadPlate", (0.58, 0.06, 0.72), (0.0, -0.195, 0.64),
        bevel_w=0.015, col=col, mat=mat_steel, segments=2, uv_scale=1.5
    )
    body_parts.append(head_plate)

    # Vertical draw-valve plunger sleeve extending above nozzle (centered at x=0, y=0)
    valve_cyl = create_lathe_mesh(
        "ValveSleeve",
        [(0.175, 0.24), (0.185, 0.26), (0.185, 0.88), (0.155, 0.94), (0.125, 1.06), (0.095, 1.09)],
        36, col, mat=mat_chrome, cap_bottom=False, cap_top=True
    )
    body_parts.append(valve_cyl)

    # 4 Machined knurled stainless thumb-knobs locking the dispensing head to the body
    for sx in (-0.235, 0.235):
        for sz in (0.37, 0.90):
            knob = create_lathe_mesh(
                f"ThumbKnob_{sx}_{sz}",
                [(0.032, 0.0), (0.032, 0.055), (0.058, 0.065), (0.062, 0.115), (0.048, 0.132)],
                24, col, mat=mat_chrome, cap_bottom=False, cap_top=True
            )
            knob.rotation_euler = (math.pi * 0.5, 0.0, 0.0)
            knob.location = (sx, -0.21, sz)
            bpy.context.view_layer.objects.active = knob
            knob.select_set(True)
            bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
            knob.select_set(False)
            body_parts.append(knob)

    # ---- 3. Articulated Pull-Handle Lever under EXACT child node "LeverPivot" ----
    # Pivot located at Blender (0.0, -0.19, 0.72) -> glTF (0.0, 0.72, +0.19)
    # Pivots around +X axis: rotating +0.55 rad pulls the upright handle forward/down toward the player!
    lever_pivot = bpy.data.objects.new("LeverPivot", None)
    lever_pivot.empty_display_type = 'ARROWS'
    lever_pivot.empty_display_size = 0.2
    lever_pivot.location = (0.0, -0.19, 0.72)
    link_obj(lever_pivot, col)

    # Hinge pin barrel centered at LeverPivot local (0, 0, 0)
    hinge_pin = create_lathe_mesh(
        "Lever_HingePin",
        [(0.042, -0.11), (0.046, -0.10), (0.046, 0.10), (0.042, 0.11)],
        24, col, mat=mat_chrome
    )
    hinge_pin.rotation_euler = (0.0, math.pi * 0.5, 0.0)
    bpy.context.view_layer.objects.active = hinge_pin
    hinge_pin.select_set(True)
    bpy.ops.object.transform_apply(rotation=True)
    hinge_pin.select_set(False)
    hinge_pin.parent = lever_pivot

    # Sculpted S-curved chrome lever rod (sleek compact height so LED readout above stays 100% clear!)
    bm_rod = bmesh.new()
    rod_pts = [
        (0.0,  0.00, 0.00, 0.032),
        (0.0, -0.05, 0.07, 0.025),
        (0.0, -0.10, 0.16, 0.022),
        (0.0, -0.13, 0.26, 0.021),
        (0.0, -0.16, 0.34, 0.023),
    ]
    rod_rings = []
    segs = 18
    for idx, (px, py, pz, rad) in enumerate(rod_pts):
        if idx < len(rod_pts) - 1:
            nxt = Vector(rod_pts[idx + 1][:3])
            tang = (nxt - Vector((px, py, pz))).normalized()
        else:
            prv = Vector(rod_pts[idx - 1][:3])
            tang = (Vector((px, py, pz)) - prv).normalized()
        right = Vector((1.0, 0.0, 0.0))
        fwd = tang.cross(right).normalized()
        ring = []
        for k in range(segs):
            ang = 2.0 * math.pi * k / segs
            p = Vector((px, py, pz)) + (right * math.cos(ang) + fwd * math.sin(ang)) * rad
            ring.append(bm_rod.verts.new(p))
        rod_rings.append(ring)
    for i in range(len(rod_rings) - 1):
        for k in range(segs):
            kn = (k + 1) % segs
            bm_rod.faces.new((rod_rings[i][k], rod_rings[i][kn], rod_rings[i + 1][kn], rod_rings[i + 1][k]))
    lever_rod = mesh_from_bm("Lever_Rod", bm_rod, col, mat=mat_chrome, smooth=True)
    lever_rod.parent = lever_pivot

    # Ergonomic glossy deep-cherry lacquer teardrop handle grip atop the lever rod
    grip_prof = [
        (0.024, 0.00),
        (0.038, 0.025),
        (0.052, 0.075),
        (0.064, 0.14),
        (0.066, 0.20),
        (0.054, 0.25),
        (0.030, 0.28),
        (0.005, 0.292),
    ]
    lever_grip = create_lathe_mesh("Lever_Grip", grip_prof, 28, col, mat=mat_cherry_grip, cap_bottom=True, cap_top=True)
    lever_grip.location = (0.0, -0.16, 0.33)
    lever_grip.rotation_euler = (math.radians(16), 0.0, 0.0)
    lever_grip.parent = lever_pivot

    # Chrome collar ferrule between rod and grip
    ferrule = create_lathe_mesh(
        "Lever_Ferrule", [(0.028, 0.0), (0.036, 0.014), (0.036, 0.038), (0.030, 0.046)],
        24, col, mat=mat_chrome
    )
    ferrule.location = (0.0, -0.155, 0.315)
    ferrule.rotation_euler = (math.radians(16), 0.0, 0.0)
    ferrule.parent = lever_pivot

    # ---- 4. Main Brushed Stainless Steel Cabinet (behind playfield: y in [+0.36, +1.62]) ----
    # Main chassis box: x in [-0.82, +0.82], y in [+0.36, +1.62], z in [-1.62, +2.24]
    main_cab = create_beveled_box(
        "Machine_Chassis", (1.64, 1.26, 3.86), (0.0, 0.99, 0.31),
        bevel_w=0.055, col=col, mat=mat_steel, segments=3, uv_scale=0.65
    )
    body_parts.append(main_cab)

    # Upper cantilevered stainless hood overhanging the head block nicely
    upper_hood = create_beveled_box(
        "Machine_UpperHood", (1.66, 0.42, 0.96), (0.0, 0.32, 1.80),
        bevel_w=0.05, col=col, mat=mat_steel, segments=3, uv_scale=0.7
    )
    body_parts.append(upper_hood)

    # Retro-modern artisanal sage-mint wrap-around side & top accent trim bands
    for sx in (-0.825, 0.825):
        trim = create_beveled_box(
            f"SideTrim_{sx}", (0.03, 1.12, 0.32), (sx, 0.99, 1.66),
            bevel_w=0.01, col=col, mat=mat_sage_accent, segments=2
        )
        body_parts.append(trim)

    # Chrome horizontal waist belt molding across front & sides
    belt = create_beveled_box(
        "WaistMolding", (1.69, 1.30, 0.055), (0.0, 0.99, 1.24),
        bevel_w=0.015, col=col, mat=mat_chrome, segments=2
    )
    body_parts.append(belt)

    # Front Glowing LED Temperature Readout & Artisanal Nameplate (100% clear above resting lever!)
    panel_bezel = create_beveled_box(
        "Panel_Bezel", (1.22, 0.06, 0.56), (0.0, 0.115, 1.76),
        bevel_w=0.018, col=col, mat=mat_chrome, segments=2
    )
    body_parts.append(panel_bezel)

    # Textured quad facing -Y with exact UV (0,0)-(1,1)
    bm_p = bmesh.new()
    uv_p = bm_p.loops.layers.uv.verify()
    pw, ph = 0.57, 0.25
    py = 0.082
    pz = 1.76
    # Facing -Y: left (-X) is u=0, right (+X) is u=1; bottom is v=0, top is v=1
    v0 = bm_p.verts.new((-pw, py, pz - ph))
    v1 = bm_p.verts.new(( pw, py, pz - ph))
    v2 = bm_p.verts.new(( pw, py, pz + ph))
    v3 = bm_p.verts.new((-pw, py, pz + ph))
    f = bm_p.faces.new((v0, v1, v2, v3))
    f.loops[0][uv_p].uv = (0.0, 0.0)
    f.loops[1][uv_p].uv = (1.0, 0.0)
    f.loops[2][uv_p].uv = (1.0, 1.0)
    f.loops[3][uv_p].uv = (0.0, 1.0)
    panel_face = mesh_from_bm("Panel_DisplayFace", bm_p, col, mat=mat_panel, smooth=False)
    body_parts.append(panel_face)

    # Chrome rocker switches & stainless corner bolts on front panel flanks
    for sx in (-0.62, 0.62):
        sw_base = create_beveled_box(
            f"SwitchBase_{sx}", (0.11, 0.05, 0.16), (sx, 0.35, 0.72),
            bevel_w=0.01, col=col, mat=mat_dark_metal, segments=2
        )
        sw_tog = create_beveled_box(
            f"SwitchTog_{sx}", (0.06, 0.07, 0.09), (sx, 0.31, 0.74),
            bevel_w=0.01, col=col, mat=mat_chrome, segments=2
        )
        body_parts.extend([sw_base, sw_tog])

    # Recessed dark stainless panel seams & metallic hex screws along lower front face
    for sz in (-0.35, -1.15):
        seam = create_beveled_box(
            f"FrontSeam_{sz}", (1.52, 0.02, 0.018), (0.0, 0.362, sz),
            bevel_w=0.004, col=col, mat=mat_dark_metal, segments=1
        )
        body_parts.append(seam)
    for sx in (-0.72, 0.72):
        for sz in (-0.25, -0.95, -1.48, 0.95):
            bolt = create_lathe_mesh(
                f"Bolt_{sx}_{sz}", [(0.022, 0.0), (0.022, 0.018), (0.016, 0.024)],
                6, col, mat=mat_chrome
            )
            bolt.rotation_euler = (math.pi * 0.5, 0.0, 0.0)
            bolt.location = (sx, 0.36, sz)
            bpy.context.view_layer.objects.active = bolt
            bolt.select_set(True)
            bpy.ops.object.transform_apply(location=True, rotation=True)
            bolt.select_set(False)
            body_parts.append(bolt)

    # Side Louvered Cooling Vent Grilles (real 3D angled slats on both X sides!)
    for side in (-1, 1):
        vx = side * 0.822
        vent_back = create_beveled_box(
            f"VentBack_{side}", (0.03, 0.84, 1.30), (side * 0.808, 1.02, -0.45),
            bevel_w=0.005, col=col, mat=mat_dark_metal, segments=1
        )
        body_parts.append(vent_back)
        for k in range(11):
            lz = -1.00 + k * 0.11
            slat = create_beveled_box(
                f"VentSlat_{side}_{k}", (0.036, 0.78, 0.034), (vx, 1.02, lz),
                bevel_w=0.006, col=col, mat=mat_steel, segments=1
            )
            slat.rotation_euler = (0.0, side * math.radians(24), 0.0)
            bpy.context.view_layer.objects.active = slat
            slat.select_set(True)
            bpy.ops.object.transform_apply(location=True, rotation=True)
            slat.select_set(False)
            body_parts.append(slat)

    # ---- 5. Twin Flavor Hoppers & Glowing Flavor Badges on Top (z = 2.24..2.80) ----
    for idx, (hx, bmat) in enumerate([(-0.40, mat_badge_vanilla), (0.40, mat_badge_matcha)]):
        # Beveled stainless hopper collar
        hop = create_beveled_box(
            f"Hopper_{idx}", (0.68, 0.92, 0.22), (hx, 0.96, 2.35),
            bevel_w=0.03, col=col, mat=mat_steel, segments=2
        )
        # Frosted domed acrylic flavor lid
        dome = create_beveled_box(
            f"HopperDome_{idx}", (0.58, 0.80, 0.16), (hx, 0.96, 2.51),
            bevel_w=0.055, col=col, mat=mat_frosted_dome, segments=3
        )
        # Chrome lift handle on hopper lid
        h_bar = create_beveled_box(
            f"HopperHandle_{idx}", (0.24, 0.036, 0.036), (hx, 0.96, 2.65),
            bevel_w=0.01, col=col, mat=mat_chrome, segments=2
        )
        for px in (-0.09, 0.09):
            post = create_beveled_box(
                f"HopperPost_{idx}_{px}", (0.03, 0.03, 0.08), (hx + px, 0.96, 2.60),
                bevel_w=0.005, col=col, mat=mat_chrome, segments=1
            )
            body_parts.append(post)
        # Illuminated flavor badge pill on upper front corner
        badge_rim = create_beveled_box(
            f"BadgeRim_{idx}", (0.48, 0.07, 0.14), (hx, 0.125, 2.15),
            bevel_w=0.02, col=col, mat=mat_chrome, segments=2
        )
        badge_glow = create_beveled_box(
            f"BadgeGlow_{idx}", (0.42, 0.05, 0.09), (hx, 0.095, 2.15),
            bevel_w=0.018, col=col, mat=bmat, segments=2
        )
        body_parts.extend([hop, dome, h_bar, badge_rim, badge_glow])

    # ---- 6. Stainless Catch Tray, Slotted Grate & Chrome Drip Rail (z = -1.85 .. -1.62) ----
    # Positioned cleanly below cone playfield (top surface of drip grate at z = -1.64, feet rest on y = -1.85!)
    tray_basin = create_beveled_box(
        "DripTray_Basin", (1.60, 0.96, 0.16), (0.0, -0.06, -1.73),
        bevel_w=0.025, col=col, mat=mat_steel, segments=2, uv_scale=0.8
    )
    tray_dark = create_beveled_box(
        "DripTray_Recess", (1.46, 0.82, 0.03), (0.0, -0.08, -1.655),
        bevel_w=0.005, col=col, mat=mat_dark_metal, segments=1
    )
    body_parts.extend([tray_basin, tray_dark])

    # Real 3D slotted stainless drainage grate bars
    for k in range(13):
        gx = -0.66 + k * 0.11
        bar = create_beveled_box(
            f"GrateBar_{k}", (0.042, 0.78, 0.024), (gx, -0.08, -1.64),
            bevel_w=0.006, col=col, mat=mat_chrome, segments=1
        )
        body_parts.append(bar)

    # Curved tubular Chrome Drip Rail Guard wrapping front of catch tray
    rail_front = create_beveled_box(
        "DripRail_Front", (1.58, 0.038, 0.038), (0.0, -0.52, -1.56),
        bevel_w=0.014, col=col, mat=mat_chrome, segments=2
    )
    body_parts.append(rail_front)
    for sx in (-0.76, 0.76):
        rail_side = create_beveled_box(
            f"DripRail_Side_{sx}", (0.038, 0.88, 0.038), (sx, -0.08, -1.56),
            bevel_w=0.014, col=col, mat=mat_chrome, segments=2
        )
        rail_post = create_beveled_box(
            f"DripRail_Post_{sx}", (0.034, 0.034, 0.10), (sx, -0.49, -1.61),
            bevel_w=0.008, col=col, mat=mat_chrome, segments=1
        )
        body_parts.extend([rail_side, rail_post])

    # 4 Heavy-duty machined stainless & rubber leveling feet resting cleanly at z = -1.85
    for fx in (-0.68, 0.68):
        for fy in (0.48, 1.48):
            foot = create_lathe_mesh(
                f"Foot_{fx}_{fy}",
                [(0.095, -1.85), (0.095, -1.81), (0.068, -1.78), (0.058, -1.61)],
                20, col, mat=mat_rubber
            )
            foot.location = (fx, fy, 0.0)
            bpy.context.view_layer.objects.active = foot
            foot.select_set(True)
            bpy.ops.object.transform_apply(location=True)
            foot.select_set(False)
            body_parts.append(foot)

    # Join static body meshes cleanly (keeping Nozzle_StarTip and LeverPivot distinct and clean!)
    join_objects(body_parts, "Machine_Body", col)

    out_path = os.path.join(ASSETS_DIR, "soft_machine.glb")
    export_glb(out_path)
    return inspect_exported_scene("soft_machine.glb", out_path)


# ---------------------------------------------------------------------------
# ASSET 3: cafe_counter.glb
# Origin: (0, 0, 0) aligned with soft_machine.glb nozzle tip!
# Countertop surface at y = -1.85 (glTF Y-up) / z = -1.85 (Blender Z-up)
# Center playfield (x in [-1.15, +1.15], y > -1.85, z > -0.35 in glTF) is 100% unobstructed!
# ---------------------------------------------------------------------------
def build_mini_macaron(name, col, center, radius, mat_shell, mat_cream):
    """Build a crisp miniature French macaron for the glass display case."""
    parts = []
    # Bottom shell + ruffled pied
    for sign, z_off in [(-1, -radius * 0.28), (1, radius * 0.28)]:
        prof = [
            (radius * 0.92, 0.0),
            (radius * 1.03, sign * radius * 0.12),
            (radius * 0.98, sign * radius * 0.26),
            (radius * 0.78, sign * radius * 0.44),
            (radius * 0.35, sign * radius * 0.54),
            (0.004, sign * radius * 0.56),
        ]
        if sign < 0:
            prof = list(reversed(prof))
        sh = create_lathe_mesh(f"{name}_sh_{sign}", prof, 18, col, mat=mat_shell)
        sh.location = (center[0], center[1], center[2] + z_off)
        parts.append(sh)
    # Filling
    cr = create_lathe_mesh(
        f"{name}_cr",
        [(radius * 0.90, -radius * 0.24), (radius * 0.96, 0.0), (radius * 0.90, radius * 0.24)],
        18, col, mat=mat_cream, cap_bottom=False, cap_top=False
    )
    cr.location = center
    parts.append(cr)
    for o in parts:
        bpy.context.view_layer.objects.active = o
        o.select_set(True)
        bpy.ops.object.transform_apply(location=True)
        o.select_set(False)
    return parts


def build_cafe_counter_asset():
    clear_scene()
    col = ensure_collection("CafeCounter")

    oak_alb, oak_nrm = build_oak_wood_textures()
    mat_oak = make_pbr_material(
        "Mat_WarmOak",
        albedo_img=oak_alb,
        normal_img=oak_nrm,
        normal_strength=0.75,
        roughness=0.34,
        coat_weight=0.25,
    )
    mat_dark_oak = make_pbr_material(
        "Mat_DarkOak",
        base_color=(0.34, 0.21, 0.11, 1.0),
        normal_img=oak_nrm,
        normal_strength=0.65,
        roughness=0.40,
    )
    tile_alb, tile_nrm, tile_rgh = build_subway_tile_textures()
    mat_tile = make_pbr_material(
        "Mat_SubwayTile",
        albedo_img=tile_alb,
        normal_img=tile_nrm,
        normal_strength=0.95,
        roughness_img=tile_rgh,
    )
    chalk_alb = build_chalkboard_texture()
    mat_chalk = make_pbr_material(
        "Mat_Chalkboard",
        albedo_img=chalk_alb,
        roughness=0.88,
    )
    poster_alb = build_poster_texture()
    mat_poster = make_pbr_material(
        "Mat_Poster",
        albedo_img=poster_alb,
        roughness=0.42,
    )
    mat_brass = make_pbr_material(
        "Mat_WarmBrass",
        base_color=(0.86, 0.67, 0.30, 1.0),
        metallic=0.94,
        roughness=0.22,
    )
    mat_cream_wall = make_pbr_material(
        "Mat_CreamCabinet",
        base_color=(0.95, 0.92, 0.85, 1.0),
        roughness=0.45,
    )
    mat_marble = make_pbr_material(
        "Mat_WhiteMarble",
        base_color=(0.96, 0.95, 0.93, 1.0),
        roughness=0.14,
        coat_weight=0.4,
    )
    mat_glass = make_pbr_material(
        "Mat_DisplayGlass",
        base_color=(0.86, 0.96, 1.0, 1.0),
        metallic=0.05,
        roughness=0.03,
        alpha=0.11,
    )
    mat_bulb_glow = make_pbr_material(
        "Mat_WarmBulb",
        base_color=(1.0, 0.90, 0.68, 1.0),
        emissive_color=(1.0, 0.82, 0.45, 1.0),
        emissive_strength=5.5,
        roughness=0.1,
    )
    mat_cord = make_pbr_material("Mat_Cord", base_color=(0.14, 0.11, 0.09, 1.0), roughness=0.85)
    mat_leaf = make_pbr_material("Mat_HerbLeaf", base_color=(0.24, 0.52, 0.28, 1.0), roughness=0.42)
    mat_terracotta = make_pbr_material("Mat_CeramicPot", base_color=(0.84, 0.56, 0.42, 1.0), roughness=0.55)
    mat_mini_cone = make_pbr_material("Mat_MiniCone", base_color=(0.56, 0.29, 0.09, 1.0), roughness=0.62)
    mat_mini_trim = make_pbr_material("Mat_MiniSleeveTrim", base_color=(0.58, 0.79, 0.70, 1.0), roughness=0.65)
    mat_mac_pink = make_pbr_material("Mat_MacPink", base_color=(0.90, 0.30, 0.44, 1.0), roughness=0.30)
    mat_mac_pist = make_pbr_material("Mat_MacPistachio", base_color=(0.48, 0.74, 0.34, 1.0), roughness=0.30)
    mat_mac_lemon = make_pbr_material("Mat_MacLemon", base_color=(0.98, 0.78, 0.18, 1.0), roughness=0.30)
    mat_mac_lav = make_pbr_material("Mat_MacLavender", base_color=(0.64, 0.48, 0.86, 1.0), roughness=0.30)
    mat_choco_glaze = make_pbr_material("Mat_ChocoGlaze", base_color=(0.16, 0.06, 0.025, 1.0), roughness=0.12, coat_weight=0.7)
    mat_berry_glaze = make_pbr_material("Mat_BerryGlaze", base_color=(0.68, 0.04, 0.08, 1.0), roughness=0.12, coat_weight=0.8)
    mat_syrup_berry = make_pbr_material("Mat_SyrupBerry", base_color=(0.78, 0.16, 0.26, 1.0), roughness=0.12, alpha=0.82)
    mat_syrup_matcha = make_pbr_material("Mat_SyrupMatcha", base_color=(0.30, 0.56, 0.24, 1.0), roughness=0.12, alpha=0.82)
    mat_syrup_caramel = make_pbr_material("Mat_SyrupCaramel", base_color=(0.76, 0.42, 0.10, 1.0), roughness=0.12, alpha=0.82)

    static_parts = []
    glass_parts = []

    # ---- 1. Warm Oak Woodgrain Countertop & Fluted Cabinet (top surface at z = -1.85) ----
    # Note: in Blender, +Y is back (Three.js -Z), -Y is front (Three.js +Z)
    counter_slab = create_beveled_box(
        "Counter_OakSlab", (10.6, 3.10, 0.15), (0.0, 0.72, -1.925),
        bevel_w=0.032, col=col, mat=mat_oak, segments=3, uv_scale=0.36
    )
    static_parts.append(counter_slab)

    # Under-counter cream cabinet base + decorative fluted oak slats
    cab_base = create_beveled_box(
        "Counter_CabinetBase", (10.4, 2.75, 1.90), (0.0, 0.88, -2.95),
        bevel_w=0.02, col=col, mat=mat_cream_wall, segments=1
    )
    brass_kick = create_beveled_box(
        "Counter_BrassTrim", (10.44, 0.04, 0.08), (0.0, -0.50, -2.04),
        bevel_w=0.008, col=col, mat=mat_brass, segments=2
    )
    static_parts.extend([cab_base, brass_kick])

    for k in range(-18, 19):
        slat = create_beveled_box(
            f"CabinetSlat_{k}", (0.11, 0.05, 1.72), (k * 0.26, -0.505, -2.98),
            bevel_w=0.015, col=col, mat=mat_oak, segments=2, uv_scale=0.5
        )
        static_parts.append(slat)

    # ---- 2. Pastel Ceramic Subway-Tile Backsplash Wall (at Blender y = +2.28 -> Three.js z = -2.28) ----
    bm_wall = bmesh.new()
    uv_w = bm_wall.loops.layers.uv.verify()
    wx, wz0, wz1, wy = 5.4, -1.90, 4.30, 2.28
    v0 = bm_wall.verts.new((-wx, wy, wz0))
    v1 = bm_wall.verts.new(( wx, wy, wz0))
    v2 = bm_wall.verts.new(( wx, wy, wz1))
    v3 = bm_wall.verts.new((-wx, wy, wz1))
    fw = bm_wall.faces.new((v0, v1, v2, v3))
    fw.loops[0][uv_w].uv = (0.0, 0.0)
    fw.loops[1][uv_w].uv = (5.0, 0.0)
    fw.loops[2][uv_w].uv = (5.0, 3.0)
    fw.loops[3][uv_w].uv = (0.0, 3.0)
    wall_obj = mesh_from_bm("Backsplash_Tiles", bm_wall, col, mat=mat_tile, smooth=False)
    static_parts.append(wall_obj)

    # Warm oak chair-rail ledge along base of backsplash & upper oak crown beam
    base_rail = create_beveled_box(
        "Backsplash_BaseTrim", (10.8, 0.12, 0.14), (0.0, 2.23, -1.78),
        bevel_w=0.015, col=col, mat=mat_oak, segments=2, uv_scale=0.4
    )
    crown_beam = create_beveled_box(
        "Backsplash_Crown", (10.8, 0.24, 0.20), (0.0, 2.18, 4.18),
        bevel_w=0.02, col=col, mat=mat_dark_oak, segments=2
    )
    static_parts.extend([base_rail, crown_beam])

    # Floating Upper Oak Display Shelf (z = +2.25, y = +1.96) with Brass Brackets
    shelf = create_beveled_box(
        "UpperShelf", (7.4, 0.62, 0.09), (0.0, 1.98, 2.28),
        bevel_w=0.018, col=col, mat=mat_oak, segments=2, uv_scale=0.45
    )
    static_parts.append(shelf)
    for bx in (-3.1, -1.2, 1.2, 3.1):
        br_v = create_beveled_box(f"BrV_{bx}", (0.04, 0.04, 0.34), (bx, 2.24, 2.08), 0.006, col, mat_brass, 1)
        br_h = create_beveled_box(f"BrH_{bx}", (0.04, 0.50, 0.04), (bx, 2.01, 2.22), 0.006, col, mat_brass, 1)
        static_parts.extend([br_v, br_h])

    # Shelf Props: Artisanal Syrup Bottles (left), Ceramic Tea Canisters (right), Potted Herb (far left/right)
    bottle_specs = [
        (-2.85, mat_syrup_berry),
        (-2.52, mat_syrup_caramel),
        (-2.19, mat_syrup_matcha),
    ]
    for idx, (sx, bmat) in enumerate(bottle_specs):
        bot = create_lathe_mesh(
            f"SyrupBottle_{idx}",
            [(0.095, 0.0), (0.102, 0.02), (0.102, 0.34), (0.042, 0.45), (0.042, 0.54), (0.050, 0.56)],
            18, col, mat=bmat
        )
        bot.location = (sx, 1.96, 2.325)
        pump = create_lathe_mesh(
            f"SyrupPump_{idx}", [(0.028, 0.55), (0.028, 0.62), (0.016, 0.63), (0.016, 0.69)],
            12, col, mat=mat_brass
        )
        pump.location = (sx, 1.96, 2.325)
        for o in (bot, pump):
            bpy.context.view_layer.objects.active = o
            o.select_set(True)
            bpy.ops.object.transform_apply(location=True)
            o.select_set(False)
        glass_parts.append(bot)
        static_parts.append(pump)

    # Ceramic canisters on right shelf
    for idx, (cx, ch, cmat) in enumerate([(2.15, 0.36, mat_cream_wall), (2.56, 0.44, mat_mac_pist), (2.96, 0.32, mat_cream_wall)]):
        can = create_lathe_mesh(
            f"Canister_{idx}", [(0.125, 0.0), (0.135, 0.03), (0.135, ch), (0.120, ch + 0.02)],
            20, col, mat=cmat
        )
        lid = create_lathe_mesh(
            f"CanLid_{idx}", [(0.132, ch + 0.015), (0.132, ch + 0.055), (0.045, ch + 0.065), (0.045, ch + 0.10)],
            18, col, mat=mat_oak
        )
        for o in (can, lid):
            o.location = (cx, 1.96, 2.325)
            bpy.context.view_layer.objects.active = o
            o.select_set(True)
            bpy.ops.object.transform_apply(location=True)
            o.select_set(False)
            static_parts.append(o)

    # Potted eucalyptus/herb plant on far left shelf
    pot = create_lathe_mesh("HerbPot", [(0.11, 0.0), (0.16, 0.24), (0.17, 0.27), (0.145, 0.27)], 20, col, mat=mat_terracotta)
    pot.location = (-3.32, 1.95, 2.325)
    bpy.context.view_layer.objects.active = pot
    pot.select_set(True)
    bpy.ops.object.transform_apply(location=True)
    pot.select_set(False)
    static_parts.append(pot)
    for k in range(12):
        ang = k * 2.39996
        r_off = 0.04 + 0.09 * (k / 12.0)
        bm_lf = bmesh.new()
        bmesh.ops.create_icosphere(bm_lf, subdivisions=1, radius=0.075)
        for v in bm_lf.verts:
            v.co.x *= 0.65
            v.co.y *= 1.35
            v.co.z *= 0.35
        lf = mesh_from_bm(f"HerbLeaf_{k}", bm_lf, col, mat=mat_leaf)
        lf.location = (-3.32 + r_off * math.cos(ang), 1.95 + r_off * math.sin(ang), 2.60 + 0.08 * math.sin(k * 1.1))
        lf.rotation_euler = (math.radians(28 + (k % 3) * 14), math.radians(-18 + (k % 4) * 12), ang)
        bpy.context.view_layer.objects.active = lf
        lf.select_set(True)
        bpy.ops.object.transform_apply(location=True, rotation=True)
        lf.select_set(False)
        static_parts.append(lf)

    # ---- 3. Curved Glass Pastry & Macaron Display Case (LEFT side: x in [-3.15, -1.35], y in [+0.20, +1.55]) ----
    dc_x, dc_y, dc_z = -2.25, 0.88, -1.85
    dc_base = create_beveled_box("DC_MarbleBase", (1.76, 1.24, 0.14), (dc_x, dc_y, dc_z + 0.07), 0.02, col, mat_marble, 2)
    dc_trim = create_beveled_box("DC_BrassTrim", (1.80, 1.28, 0.04), (dc_x, dc_y, dc_z + 0.15), 0.01, col, mat_brass, 2)
    # 2 interior display shelves
    dc_shelf1 = create_beveled_box("DC_Shelf1", (1.58, 0.92, 0.035), (dc_x, dc_y + 0.04, dc_z + 0.22), 0.008, col, mat_oak, 1)
    dc_shelf2 = create_beveled_box("DC_Shelf2", (1.58, 0.68, 0.035), (dc_x, dc_y + 0.16, dc_z + 0.68), 0.008, col, mat_oak, 1)
    static_parts.extend([dc_base, dc_trim, dc_shelf1, dc_shelf2])

    # Brushed brass vertical corner mullions & top frame of glass display case
    for mx in (dc_x - 0.86, dc_x + 0.86):
        m_back = create_beveled_box(f"DCMullB_{mx}", (0.045, 0.045, 1.12), (mx, dc_y + 0.58, dc_z + 0.72), 0.008, col, mat_brass, 1)
        m_front = create_beveled_box(f"DCMullF_{mx}", (0.045, 0.045, 0.92), (mx, dc_y - 0.50, dc_z + 0.62), 0.008, col, mat_brass, 1)
        m_top = create_beveled_box(f"DCMullT_{mx}", (0.045, 1.06, 0.045), (mx, dc_y + 0.06, dc_z + 1.26), 0.008, col, mat_brass, 1)
        static_parts.extend([m_back, m_front, m_top])
    m_bar_f = create_beveled_box("DCMullTopF", (1.76, 0.045, 0.045), (dc_x, dc_y - 0.36, dc_z + 1.26), 0.008, col, mat_brass, 1)
    m_bar_b = create_beveled_box("DCMullTopB", (1.76, 0.045, 0.045), (dc_x, dc_y + 0.58, dc_z + 1.26), 0.008, col, mat_brass, 1)
    static_parts.extend([m_bar_f, m_bar_b])

    # Sleek translucent angled glass front + top + side panels
    g_front = create_beveled_box("DC_GlassFront", (1.70, 0.018, 1.08), (dc_x, dc_y - 0.44, dc_z + 0.71), 0.003, col, mat_glass, 1)
    g_front.rotation_euler = (math.radians(-12), 0.0, 0.0)
    g_top = create_beveled_box("DC_GlassTop", (1.70, 0.98, 0.018), (dc_x, dc_y + 0.11, dc_z + 1.26), 0.003, col, mat_glass, 1)
    for o in (g_front, g_top):
        bpy.context.view_layer.objects.active = o
        o.select_set(True)
        bpy.ops.object.transform_apply(location=True, rotation=True)
        o.select_set(False)
        glass_parts.append(o)
    for sx in (dc_x - 0.86, dc_x + 0.86):
        g_side = create_beveled_box(f"DC_GlassSide_{sx}", (0.018, 1.04, 1.08), (sx, dc_y + 0.04, dc_z + 0.70), 0.002, col, mat_glass, 1)
        glass_parts.append(g_side)

    # Miniature Artisanal Macarons & Pastries inside the Display Case!
    mac_mats = [mat_mac_pink, mat_mac_pist, mat_mac_lemon, mat_mac_lav]
    for row in range(2):
        for col_i in range(5):
            mx = dc_x - 0.56 + col_i * 0.28
            my = dc_y + 0.02 + row * 0.28
            mz = dc_z + 0.76
            static_parts.extend(
                build_mini_macaron(
                    f"CaseMac_{row}_{col_i}", col, (mx, my, mz),
                    radius=0.095, mat_shell=mac_mats[(col_i + row) % len(mac_mats)], mat_cream=mat_cream_wall
                )
            )
    # Lower shelf: glazed strawberry tartlets + chocolate eclairs
    for k in range(3):
        tx = dc_x - 0.52 + k * 0.34
        ty = dc_y - 0.08
        tz = dc_z + 0.24
        crust = create_lathe_mesh(f"TartCrust_{k}", [(0.11, 0.0), (0.13, 0.07), (0.115, 0.08)], 16, col, mat=mat_mini_cone)
        crust.location = (tx, ty, tz)
        berry = create_lathe_mesh(f"TartBerry_{k}", [(0.095, 0.07), (0.10, 0.13), (0.055, 0.18), (0.005, 0.195)], 14, col, mat=mat_berry_glaze)
        berry.location = (tx, ty, tz)
        for o in (crust, berry):
            bpy.context.view_layer.objects.active = o
            o.select_set(True)
            bpy.ops.object.transform_apply(location=True)
            o.select_set(False)
            static_parts.append(o)
    for k in range(2):
        ex = dc_x + 0.38 + k * 0.24
        eclair = create_beveled_box(f"Eclair_{k}", (0.14, 0.44, 0.11), (ex, dc_y - 0.04, dc_z + 0.295), 0.045, col, mat_mini_cone, 2)
        glaze = create_beveled_box(f"EclairGlaze_{k}", (0.125, 0.40, 0.04), (ex, dc_y - 0.04, dc_z + 0.345), 0.018, col, mat_choco_glaze, 2)
        static_parts.extend([eclair, glaze])

    # ---- 4. Standing Wooden Waffle-Cone Rack (RIGHT side: x in [+1.35, +2.05], y in [+0.20, +0.90]) ----
    rk_x, rk_y, rk_z = 1.68, 0.55, -1.85
    rk_base = create_beveled_box("ConeRack_Base", (0.72, 0.54, 0.06), (rk_x, rk_y, rk_z + 0.03), 0.015, col, mat_oak, 2)
    rk_top = create_beveled_box("ConeRack_Top", (0.66, 0.36, 0.05), (rk_x, rk_y, rk_z + 0.48), 0.015, col, mat_oak, 2)
    static_parts.extend([rk_base, rk_top])
    for px in (-0.28, 0.28):
        rod = create_lathe_mesh(f"RackRod_{px}", [(0.018, rk_z + 0.05), (0.018, rk_z + 0.48)], 12, col, mat=mat_brass)
        rod.location = (rk_x + px, rk_y, 0.0)
        bpy.context.view_layer.objects.active = rod
        rod.select_set(True)
        bpy.ops.object.transform_apply(location=True)
        rod.select_set(False)
        static_parts.append(rod)

    # 3 Standing Miniature Waffle Cones nestled in the rack (with toasted waffle tint & pastel sleeve band)
    for k, ox in enumerate((-0.20, 0.0, 0.20)):
        mc = create_lathe_mesh(
            f"RackCone_{k}",
            [(0.015, 0.0), (0.135, 0.54), (0.122, 0.545), (0.025, 0.08)],
            20, col, mat=mat_mini_cone, cap_bottom=True, cap_top=False
        )
        ms = create_lathe_mesh(
            f"RackSleeve_{k}",
            [(0.022, 0.0), (0.092, 0.31)],
            20, col, mat=mat_cream_wall, cap_bottom=False, cap_top=False
        )
        mt = create_lathe_mesh(
            f"RackSleeveTrim_{k}",
            [(0.084, 0.265), (0.095, 0.315)],
            20, col, mat=mat_mini_trim, cap_bottom=False, cap_top=False
        )
        for o in (mc, ms, mt):
            o.location = (rk_x + ox, rk_y, rk_z + 0.14)
            bpy.context.view_layer.objects.active = o
            o.select_set(True)
            bpy.ops.object.transform_apply(location=True)
            o.select_set(False)
            static_parts.append(o)

    # ---- 5. Framed Chalkboard Menu Sign (RIGHT back wall: x = +2.45, y = +2.18, z = +1.05) ----
    cb_x, cb_y, cb_z = 2.48, 2.18, 1.02
    cb_w, cb_h = 1.62, 1.62
    cb_frame = create_beveled_box("ChalkFrame", (cb_w + 0.14, 0.10, cb_h + 0.14), (cb_x, cb_y + 0.03, cb_z), 0.02, col, mat_dark_oak, 2)
    cb_ledge = create_beveled_box("ChalkLedge", (cb_w + 0.16, 0.16, 0.05), (cb_x, cb_y - 0.04, cb_z - cb_h * 0.5 - 0.04), 0.01, col, mat_oak, 2)
    static_parts.extend([cb_frame, cb_ledge])

    bm_cb = bmesh.new()
    uv_cb = bm_cb.loops.layers.uv.verify()
    hw, hh = cb_w * 0.5, cb_h * 0.5
    v0 = bm_cb.verts.new((cb_x - hw, cb_y - 0.025, cb_z - hh))
    v1 = bm_cb.verts.new((cb_x + hw, cb_y - 0.025, cb_z - hh))
    v2 = bm_cb.verts.new((cb_x + hw, cb_y - 0.025, cb_z + hh))
    v3 = bm_cb.verts.new((cb_x - hw, cb_y - 0.025, cb_z + hh))
    fcb = bm_cb.faces.new((v0, v1, v2, v3))
    fcb.loops[0][uv_cb].uv = (0.0, 0.0)
    fcb.loops[1][uv_cb].uv = (1.0, 0.0)
    fcb.loops[2][uv_cb].uv = (1.0, 1.0)
    fcb.loops[3][uv_cb].uv = (0.0, 1.0)
    cb_face = mesh_from_bm("Chalkboard_Face", bm_cb, col, mat=mat_chalk, smooth=False)
    static_parts.append(cb_face)

    # Framed Retro Gelato Poster on LEFT back wall (x = -2.55, y = +2.20, z = +1.05)
    ps_x, ps_y, ps_z = -2.55, 2.20, 1.02
    ps_w, ps_h = 1.04, 1.54
    ps_frame = create_beveled_box("PosterFrame", (ps_w + 0.12, 0.08, ps_h + 0.12), (ps_x, ps_y + 0.02, ps_z), 0.018, col, mat_oak, 2)
    static_parts.append(ps_frame)
    bm_ps = bmesh.new()
    uv_ps = bm_ps.loops.layers.uv.verify()
    v0 = bm_ps.verts.new((ps_x - ps_w * 0.5, ps_y - 0.025, ps_z - ps_h * 0.5))
    v1 = bm_ps.verts.new((ps_x + ps_w * 0.5, ps_y - 0.025, ps_z - ps_h * 0.5))
    v2 = bm_ps.verts.new((ps_x + ps_w * 0.5, ps_y - 0.025, ps_z + ps_h * 0.5))
    v3 = bm_ps.verts.new((ps_x - ps_w * 0.5, ps_y - 0.025, ps_z + ps_h * 0.5))
    fps = bm_ps.faces.new((v0, v1, v2, v3))
    fps.loops[0][uv_ps].uv = (0.0, 0.0)
    fps.loops[1][uv_ps].uv = (1.0, 0.0)
    fps.loops[2][uv_ps].uv = (1.0, 1.0)
    fps.loops[3][uv_ps].uv = (0.0, 1.0)
    ps_face = mesh_from_bm("Poster_Face", bm_ps, col, mat=mat_poster, smooth=False)
    static_parts.append(ps_face)

    # ---- 6. Warm Brass Pendant Lamps (x = -2.25, +2.25, z = +2.68, y = +0.55) ----
    for idx, lx in enumerate((-2.25, 2.25)):
        ly, lz = 0.55, 2.68
        cord = create_lathe_mesh(f"LampCord_{idx}", [(0.016, lz + 0.42), (0.016, lz + 1.55)], 10, col, mat=mat_cord)
        shade = create_lathe_mesh(
            f"LampShade_{idx}",
            [
                (0.42, lz),
                (0.43, lz + 0.02),
                (0.38, lz + 0.14),
                (0.26, lz + 0.28),
                (0.10, lz + 0.38),
                (0.055, lz + 0.44),
                (0.055, lz + 0.36),
                (0.24, lz + 0.25),
                (0.39, lz + 0.01),
            ],
            28, col, mat=mat_brass, cap_bottom=False, cap_top=True
        )
        bulb = create_lathe_mesh(
            f"LampBulb_{idx}",
            [(0.005, lz + 0.02), (0.075, lz + 0.07), (0.088, lz + 0.15), (0.050, lz + 0.24), (0.032, lz + 0.30)],
            16, col, mat=mat_bulb_glow
        )
        for o in (cord, shade, bulb):
            o.location = (lx, ly, 0.0)
            bpy.context.view_layer.objects.active = o
            o.select_set(True)
            bpy.ops.object.transform_apply(location=True)
            o.select_set(False)
            static_parts.append(o)

    # ---- 7. Warm Ambient Countertop Props (Service Bell, Napkin Dispenser, Glass Topping Jar) ----
    # Brass Service Bell (x = +1.18, y = -0.22, z = -1.85)
    bell = create_lathe_mesh(
        "ServiceBell",
        [(0.145, 0.0), (0.148, 0.02), (0.125, 0.035), (0.120, 0.085), (0.075, 0.125), (0.018, 0.138), (0.026, 0.155), (0.004, 0.162)],
        24, col, mat=mat_brass
    )
    bell.location = (1.18, -0.22, -1.85)
    bpy.context.view_layer.objects.active = bell
    bell.select_set(True)
    bpy.ops.object.transform_apply(location=True)
    bell.select_set(False)
    static_parts.append(bell)

    # Ceramic Napkin Dispenser (x = +2.38, y = -0.10, z = -1.85)
    nap_box = create_beveled_box("NapkinHolder", (0.28, 0.18, 0.32), (2.38, -0.10, -1.69), 0.02, col, mat_cream_wall, 2)
    nap_brass = create_beveled_box("NapkinAccent", (0.29, 0.03, 0.05), (2.38, -0.19, -1.69), 0.008, col, mat_brass, 1)
    static_parts.extend([nap_box, nap_brass])

    # Vintage Glass Sprinkle Jar with brass lid (x = +2.32, y = +0.58, z = -1.85)
    jar_fill = create_lathe_mesh("JarFill", [(0.11, 0.02), (0.12, 0.06), (0.12, 0.24), (0.10, 0.25)], 18, col, mat=mat_mac_pink)
    jar_lid = create_lathe_mesh("JarLid", [(0.115, 0.34), (0.118, 0.39), (0.04, 0.40), (0.04, 0.44), (0.004, 0.45)], 18, col, mat=mat_brass)
    jar_glass = create_lathe_mesh("JarGlass", [(0.125, 0.0), (0.138, 0.05), (0.138, 0.31), (0.108, 0.35)], 20, col, mat=mat_glass)
    for o, dst in [(jar_fill, static_parts), (jar_lid, static_parts), (jar_glass, glass_parts)]:
        o.location = (2.32, 0.58, -1.85)
        bpy.context.view_layer.objects.active = o
        o.select_set(True)
        bpy.ops.object.transform_apply(location=True)
        o.select_set(False)
        dst.append(o)

    join_objects(static_parts, "CafeCounter_Structure", col)
    join_objects(glass_parts, "CafeCounter_Glass", col)

    out_path = os.path.join(ASSETS_DIR, "cafe_counter.glb")
    export_glb(out_path)
    return inspect_exported_scene("cafe_counter.glb", out_path)


# ---------------------------------------------------------------------------
# ASSET 4: toppings.glb
# 5 Separate Named Root Objects centered at their attachment base (0, 0, 0):
#   - Topping_Strawberry
#   - Topping_Wafer
#   - Topping_ChocoStick
#   - Topping_Macaron
#   - Topping_GoldLeaf
# ---------------------------------------------------------------------------
def build_toppings_asset():
    clear_scene()
    col = ensure_collection("Toppings")

    # Materials (rich Pixar saturation calibrated for AgX & Three.js sRGB)
    mat_straw_body = make_pbr_material(
        "Mat_StrawberryBody",
        base_color=(0.64, 0.018, 0.032, 1.0),
        metallic=0.0,
        roughness=0.11,
        coat_weight=0.92,
        coat_roughness=0.04,
    )
    mat_straw_seed = make_pbr_material(
        "Mat_StrawberrySeed",
        base_color=(0.98, 0.80, 0.24, 1.0),
        metallic=0.0,
        roughness=0.32,
    )
    mat_straw_leaf = make_pbr_material(
        "Mat_StrawberryLeaf",
        base_color=(0.14, 0.48, 0.12, 1.0),
        metallic=0.0,
        roughness=0.35,
    )
    wf_alb, wf_nrm = build_wafer_textures()
    mat_wafer = make_pbr_material(
        "Mat_WaferSpiral",
        albedo_img=wf_alb,
        normal_img=wf_nrm,
        normal_strength=0.95,
        roughness=0.52,
    )
    mat_wafer_choco = make_pbr_material(
        "Mat_WaferChocoInside",
        base_color=(0.24, 0.11, 0.05, 1.0),
        roughness=0.32,
    )
    mat_biscuit = make_pbr_material(
        "Mat_BiscuitStick",
        base_color=(0.86, 0.64, 0.34, 1.0),
        roughness=0.68,
    )
    mat_choco_dip = make_pbr_material(
        "Mat_GlossyChoco",
        base_color=(0.18, 0.075, 0.038, 1.0),
        roughness=0.14,
        coat_weight=0.75,
        coat_roughness=0.06,
    )
    mat_almond_bit = make_pbr_material(
        "Mat_AlmondBit",
        base_color=(0.93, 0.76, 0.44, 1.0),
        roughness=0.45,
    )
    mat_mac_shell = make_pbr_material(
        "Mat_MacaronShell",
        base_color=(0.90, 0.28, 0.45, 1.0),
        roughness=0.25,
        coat_weight=0.30,
    )
    mat_mac_foot = make_pbr_material(
        "Mat_MacaronFoot",
        base_color=(0.86, 0.36, 0.50, 1.0),
        roughness=0.66,
    )
    mat_mac_cream = make_pbr_material(
        "Mat_MacaronCream",
        base_color=(0.99, 0.96, 0.88, 1.0),
        roughness=0.22,
        coat_weight=0.30,
    )
    gold_nrm = build_gold_crinkle_normal()
    mat_gold_leaf = make_pbr_material(
        "Mat_GoldLeaf24K",
        base_color=(1.0, 0.80, 0.24, 1.0),
        metallic=0.98,
        roughness=0.14,
        normal_img=gold_nrm,
        normal_strength=0.9,
    )

    # =========================================================================
    # 1. Topping_Strawberry — Glossy sculpted strawberry w/ indented seeds & green calyx
    # Attachment base (0, 0, 0), upright along +Z (height ~0.34, max r ~0.145)
    # =========================================================================
    bm_st = bmesh.new()
    s_u = 36
    s_v = 24
    st_h = 0.32
    # Fibonacci golden-angle seed locations on the berry surface for indented dimples + seeds
    seed_coords = []
    n_seeds = 44
    for idx in range(n_seeds):
        t = (idx + 0.5) / n_seeds
        # Place seeds between v = 0.14 and v = 0.88
        vs = 0.14 + 0.74 * t
        ang = idx * 2.3999632297
        seed_coords.append((vs, ang))

    def berry_radius(v_n):
        """Plump heart-conical strawberry profile (v=0 rounded bottom, v=1 plump shoulder/crown)."""
        # Plump near bottom-mid (v ~ 0.35), tapering slightly toward top tip!
        # Wait: strawberries perched on soft-serve sit on their broad base (calyx on bottom OR tip pointing up!)
        # Actually, iconic patisserie soft-serve strawberry sits broad calyx/base at y=0 OR cute berry sitting upright with leafy calyx at top (or bottom).
        # Having the plump base resting at z=0 and the leafy calyx crowning the top OR tip pointing up with green calyx at base:
        # Let's place the plump calyx collar at the bottom base (z=0.02..0.06) and the glossy tapered crimson tip pointing gracefully UP to z=0.34 — wait:
        # Look at classic Japanese parfait / soft-serve strawberry: the green leafy calyx sits right at the base (hugs the cream) and the glossy crimson point rises upward!
        # Wait — let's check both! With green leafy calyx fanning around the lower base (z=0.03) AND curling gracefully outward, from ANY front/3/4 camera angle you immediately see BOTH the vibrant green leaves AND the luscious glossy red strawberry body with golden seeds!
        r = 0.155 * math.sin(math.pi * (v_n ** 0.78))
        # Slightly wider shoulder near v = 0.25..0.45, tapered sweet tip at v = 1.0
        r *= (1.12 - 0.34 * v_n)
        return max(0.002, r)

    st_rings = []
    for i in range(1, s_v):
        vn = i / s_v
        z = vn * st_h
        r_base = berry_radius(vn)
        ring = []
        for j in range(s_u):
            ang = 2.0 * math.pi * j / s_u
            # Subtle organic 5-lobed berry fullness
            organic = 1.0 + 0.032 * math.cos(5.0 * ang + vn * 1.4)
            # Indented seed dimples right where seeds sit!
            dimple = 0.0
            for sv, sang in seed_coords:
                dv = (vn - sv) * 1.35
                da = math.atan2(math.sin(ang - sang), math.cos(ang - sang)) * 0.42
                d2 = dv * dv + da * da
                if d2 < 0.012:
                    dimple += 0.0095 * math.exp(-d2 / 0.0022)
            r = max(0.002, r_base * organic - dimple)
            ring.append(bm_st.verts.new((r * math.cos(ang), r * math.sin(ang), z)))
        st_rings.append(ring)

    v_bot = bm_st.verts.new((0.0, 0.0, 0.0))
    v_top = bm_st.verts.new((0.0, 0.0, st_h))
    for j in range(s_u):
        jn = (j + 1) % s_u
        bm_st.faces.new((st_rings[0][jn], st_rings[0][j], v_bot))
    for i in range(len(st_rings) - 1):
        for j in range(s_u):
            jn = (j + 1) % s_u
            bm_st.faces.new((st_rings[i][j], st_rings[i][jn], st_rings[i + 1][jn], st_rings[i + 1][j]))
    for j in range(s_u):
        jn = (j + 1) % s_u
        bm_st.faces.new((st_rings[-1][j], st_rings[-1][jn], v_top))

    straw_parts = [mesh_from_bm("Straw_Body", bm_st, col, mat=mat_straw_body, smooth=True)]

    # Embedded golden achenes (seeds) nestled inside each indented dimple
    bm_seeds = bmesh.new()
    for sv, sang in seed_coords:
        r_surf = berry_radius(sv) * (1.0 + 0.032 * math.cos(5.0 * sang + sv * 1.4)) - 0.003
        z_surf = sv * st_h
        pos = Vector((r_surf * math.cos(sang), r_surf * math.sin(sang), z_surf))
        res = bmesh.ops.create_icosphere(bm_seeds, subdivisions=1, radius=0.0072)
        for v in res['verts']:
            v.co.z *= 1.45
            v.co.x *= 0.72
            v.co.y *= 0.72
            v.co += pos
    straw_parts.append(mesh_from_bm("Straw_Seeds", bm_seeds, col, mat=mat_straw_seed, smooth=True))

    # Vibrant 7-leaf curved green calyx hugging the base + short curved stem
    bm_calyx = bmesh.new()
    n_leaves = 7
    for k in range(n_leaves):
        base_ang = (2.0 * math.pi * k / n_leaves) + 0.15
        # Curved diamond-shaped leaf curling outward and gently upward around the berry shoulder
        leaf_pts = [
            (0.025, 0.00, 0.015),
            (0.085, 0.040, 0.022),
            (0.145, 0.044, 0.042),
            (0.195, 0.022, 0.062),
            (0.225, 0.00, 0.072),
        ]
        c_ang, s_ang = math.cos(base_ang), math.sin(base_ang)
        perp = Vector((-s_ang, c_ang, 0.0))
        rad_dir = Vector((c_ang, s_ang, 0.0))
        up_dir = Vector((0.0, 0.0, 1.0))
        # Build top and bottom leaf faces with subtle curl
        l_rows = []
        for idx_p, (r_d, w_d, z_d) in enumerate(leaf_pts):
            center_p = rad_dir * r_d + up_dir * (z_d + (0.006 if k % 2 == 0 else -0.004))
            if w_d < 1e-4:
                l_rows.append([bm_calyx.verts.new(center_p)])
            else:
                v_l = bm_calyx.verts.new(center_p - perp * w_d + up_dir * 0.006)
                v_m = bm_calyx.verts.new(center_p)
                v_r = bm_calyx.verts.new(center_p + perp * w_d + up_dir * 0.006)
                l_rows.append([v_l, v_m, v_r])
        # Triangulate leaf strips cleanly
        bm_calyx.faces.new((l_rows[0][0], l_rows[1][0], l_rows[1][1]))
        bm_calyx.faces.new((l_rows[0][0], l_rows[1][1], l_rows[1][2]))
        for r_i in range(1, 3):
            bm_calyx.faces.new((l_rows[r_i][0], l_rows[r_i + 1][0], l_rows[r_i + 1][1], l_rows[r_i][1]))
            bm_calyx.faces.new((l_rows[r_i][1], l_rows[r_i + 1][1], l_rows[r_i + 1][2], l_rows[r_i][2]))
        bm_calyx.faces.new((l_rows[3][0], l_rows[4][0], l_rows[3][1]))
        bm_calyx.faces.new((l_rows[3][1], l_rows[4][0], l_rows[3][2]))

    calyx_obj = mesh_from_bm("Straw_Calyx", bm_calyx, col, mat=mat_straw_leaf, smooth=True)
    sol = calyx_obj.modifiers.new("Solidify", 'SOLIDIFY')
    sol.thickness = 0.008
    bpy.context.view_layer.objects.active = calyx_obj
    calyx_obj.select_set(True)
    bpy.ops.object.modifier_apply(modifier=sol.name)
    calyx_obj.select_set(False)
    straw_parts.append(calyx_obj)

    join_objects(straw_parts, "Topping_Strawberry", col)

    # =========================================================================
    # 2. Topping_Wafer — Hollow spiral striped rolled wafer stick (Picola style)
    # Attachment base (0, 0, 0), extends upward along +Z to z = 0.72, radius ~0.048
    # =========================================================================
    wf_r_out = 0.048
    wf_r_in = 0.032
    wf_h = 0.72
    wf_segs = 32
    wf_v = 28

    bm_wf = bmesh.new()
    uv_wf = bm_wf.loops.layers.uv.verify()
    wf_rings = []
    # Outer rolled cylinder with subtle spiral relief
    for i in range(wf_v + 1):
        vn = i / wf_v
        z = vn * wf_h
        ring = []
        for j in range(wf_segs):
            un = j / wf_segs
            ang = 2.0 * math.pi * un
            phase = (un * 2.0 + vn * 6.5) % 1.0
            ridge = 0.0024 * math.sin(phase * 2.0 * math.pi)
            r = wf_r_out + ridge
            ring.append(bm_wf.verts.new((r * math.cos(ang), r * math.sin(ang), z)))
        wf_rings.append(ring)

    for i in range(wf_v):
        va, vb = i / wf_v, (i + 1) / wf_v
        for j in range(wf_segs):
            jn = (j + 1) % wf_segs
            ua, ub = j / wf_segs, (j + 1) / wf_segs
            f = bm_wf.faces.new((wf_rings[i][j], wf_rings[i][jn], wf_rings[i + 1][jn], wf_rings[i + 1][j]))
            f.loops[0][uv_wf].uv = (ua, va)
            f.loops[1][uv_wf].uv = (ub, va)
            f.loops[2][uv_wf].uv = (ub, vb)
            f.loops[3][uv_wf].uv = (ua, vb)

    # Rounded wafer rim at top and bottom connecting to inner hollow wall
    wf_top_in = [bm_wf.verts.new((wf_r_in * math.cos(2.0 * math.pi * j / wf_segs), wf_r_in * math.sin(2.0 * math.pi * j / wf_segs), wf_h)) for j in range(wf_segs)]
    wf_bot_in = [bm_wf.verts.new((wf_r_in * math.cos(2.0 * math.pi * j / wf_segs), wf_r_in * math.sin(2.0 * math.pi * j / wf_segs), 0.0)) for j in range(wf_segs)]
    for j in range(wf_segs):
        jn = (j + 1) % wf_segs
        f1 = bm_wf.faces.new((wf_rings[-1][j], wf_rings[-1][jn], wf_top_in[jn], wf_top_in[j]))
        f2 = bm_wf.faces.new((wf_bot_in[j], wf_bot_in[jn], wf_rings[0][jn], wf_rings[0][j]))
        for f in (f1, f2):
            for lp in f.loops:
                lp[uv_wf].uv = (0.5, 0.5)

    wf_outer = mesh_from_bm("Wafer_Outer", bm_wf, col, mat=mat_wafer, smooth=True)

    # Rich chocolate cream lining inside the hollow wafer
    wf_inner = create_lathe_mesh(
        "Wafer_ChocoCore",
        [(wf_r_in - 0.001, 0.01), (wf_r_in - 0.001, wf_h - 0.01), (wf_r_in - 0.012, wf_h - 0.025)],
        24, col, mat=mat_wafer_choco, cap_bottom=True, cap_top=True
    )
    join_objects([wf_outer, wf_inner], "Topping_Wafer", col)

    # =========================================================================
    # 3. Topping_ChocoStick — Chocolate-dipped biscuit stick (Pocky style)
    # Attachment base (0, 0, 0), extends upward along +Z to z = 0.78, r ~0.028
    # =========================================================================
    biscuit = create_lathe_mesh(
        "ChocoStick_Biscuit",
        [(0.004, 0.0), (0.020, 0.015), (0.022, 0.28), (0.021, 0.74), (0.004, 0.76)],
        20, col, mat=mat_biscuit
    )

    # Thick glossy dark chocolate coating from z = 0.24 up to z = 0.785 with organic wavy dip collar!
    bm_dip = bmesh.new()
    d_u = 28
    d_v = 20
    dip_rings = []
    for i in range(d_v + 1):
        vn = i / d_v
        ring = []
        for j in range(d_u):
            ang = 2.0 * math.pi * j / d_u
            # Wavy natural chocolate dip line around z = 0.24
            z_start = 0.24 + 0.024 * math.sin(3.0 * ang + 0.5) + 0.012 * math.cos(5.0 * ang)
            z = z_start + (0.785 - z_start) * vn
            # Plump chocolate bead at collar & smooth rounded tip
            if vn < 0.08:
                r = 0.022 + 0.011 * math.sin(math.pi * vn / 0.08)
            elif vn > 0.92:
                t = (vn - 0.92) / 0.08
                r = 0.030 * math.cos(t * math.pi * 0.48)
            else:
                r = 0.0295 + 0.0018 * math.sin(vn * 18.0 + ang * 2.0)
            ring.append(bm_dip.verts.new((r * math.cos(ang), r * math.sin(ang), z)))
        dip_rings.append(ring)

    for i in range(d_v):
        for j in range(d_u):
            jn = (j + 1) % d_u
            bm_dip.faces.new((dip_rings[i][j], dip_rings[i][jn], dip_rings[i + 1][jn], dip_rings[i + 1][j]))
    v_tip = bm_dip.verts.new((0.0, 0.0, 0.79))
    for j in range(d_u):
        jn = (j + 1) % d_u
        bm_dip.faces.new((dip_rings[-1][j], dip_rings[-1][jn], v_tip))
    dip_obj = mesh_from_bm("ChocoStick_Dip", bm_dip, col, mat=mat_choco_dip, smooth=True)

    # Crushed toasted almond/crunch bits embedded in the chocolate coating
    bm_alm = bmesh.new()
    rng_a = random.Random(42)
    for k in range(28):
        za = 0.30 + (k / 28.0) * 0.44
        anga = k * 2.39996 + rng_a.uniform(-0.2, 0.2)
        ra = 0.030
        res = bmesh.ops.create_icosphere(bm_alm, subdivisions=1, radius=0.0075)
        for v in res['verts']:
            v.co.x *= rng_a.uniform(0.7, 1.2)
            v.co.y *= rng_a.uniform(0.7, 1.2)
            v.co.z *= rng_a.uniform(0.6, 1.1)
            v.co += Vector((ra * math.cos(anga), ra * math.sin(anga), za))
    alm_obj = mesh_from_bm("ChocoStick_Almonds", bm_alm, col, mat=mat_almond_bit, smooth=True)

    join_objects([biscuit, dip_obj, alm_obj], "Topping_ChocoStick", col)

    # =========================================================================
    # 4. Topping_Macaron — Detailed French Macaron with ruffled feet & piped cream
    # Attachment base (0, 0, 0), diameter ~0.34, height ~0.21
    # =========================================================================
    mac_r = 0.172
    mac_parts = []

    # Smooth domed upper and lower almond meringue shells
    # Bottom shell base sits at z = 0.0, top dome peaks at z = 0.21
    bot_shell_prof = [
        (0.004, 0.000),
        (mac_r * 0.55, 0.006),
        (mac_r * 0.85, 0.022),
        (mac_r * 0.99, 0.048),
        (mac_r * 0.96, 0.068),
        (mac_r * 0.88, 0.072),
    ]
    top_shell_prof = [
        (mac_r * 0.88, 0.138),
        (mac_r * 0.96, 0.142),
        (mac_r * 0.99, 0.162),
        (mac_r * 0.85, 0.188),
        (mac_r * 0.55, 0.204),
        (0.004, 0.210),
    ]
    mac_parts.append(create_lathe_mesh("Mac_BotShell", bot_shell_prof, 40, col, mat=mat_mac_shell))
    mac_parts.append(create_lathe_mesh("Mac_TopShell", top_shell_prof, 40, col, mat=mat_mac_shell))

    # Authentic ruffled bubbly French macaron "pied" (feet) skirts on BOTH shells!
    bm_feet = bmesh.new()
    f_u = 64
    f_v = 6
    for z_center in (0.072, 0.138):
        f_rings = []
        for i in range(f_v + 1):
            vn = i / f_v
            z = z_center + (vn - 0.5) * 0.028
            ring = []
            for j in range(f_u):
                ang = 2.0 * math.pi * j / f_u
                # Bubbly porous ruffle displacement
                ruffle = (
                    0.011 * math.sin(18.0 * ang + z_center * 30.0)
                    + 0.006 * math.cos(29.0 * ang + vn * 5.0)
                    + 0.004 * math.sin(41.0 * ang)
                ) * math.sin(math.pi * vn)
                r = mac_r * 0.965 + ruffle
                ring.append(bm_feet.verts.new((r * math.cos(ang), r * math.sin(ang), z)))
            f_rings.append(ring)
        for i in range(f_v):
            for j in range(f_u):
                jn = (j + 1) % f_u
                bm_feet.faces.new((f_rings[i][j], f_rings[i][jn], f_rings[i + 1][jn], f_rings[i + 1][j]))
    mac_parts.append(mesh_from_bm("Mac_Feet", bm_feet, col, mat=mat_mac_foot, smooth=True))

    # Velvet piped vanilla-buttercream filling sandwiched in the middle (z = 0.076 .. 0.134)
    bm_cr = bmesh.new()
    c_u = 48
    c_v = 8
    cr_rings = []
    for i in range(c_v + 1):
        vn = i / c_v
        z = 0.074 + vn * 0.062
        bulge = math.sin(math.pi * vn)
        ring = []
        for j in range(c_u):
            ang = 2.0 * math.pi * j / c_u
            scallop = 0.0065 * math.cos(12.0 * ang) * bulge
            r = mac_r * (0.86 + 0.10 * bulge) + scallop
            ring.append(bm_cr.verts.new((r * math.cos(ang), r * math.sin(ang), z)))
        cr_rings.append(ring)
    for i in range(c_v):
        for j in range(c_u):
            jn = (j + 1) % c_u
            bm_cr.faces.new((cr_rings[i][j], cr_rings[i][jn], cr_rings[i + 1][jn], cr_rings[i + 1][j]))
    mac_parts.append(mesh_from_bm("Mac_Cream", bm_cr, col, mat=mat_mac_cream, smooth=True))

    join_objects(mac_parts, "Topping_Macaron", col)

    # =========================================================================
    # 5. Topping_GoldLeaf — Delicate crinkled 24K metallic gold leaf accent
    # Attachment base (0, 0, 0), sculpted ribbon/flake cluster width ~0.24, height ~0.22
    # =========================================================================
    bm_g = bmesh.new()
    uv_g = bm_g.loops.layers.uv.verify()

    def add_crinkled_flake(bm_dst, uv_lyr, cx, cy, cz, w, h, rot_z, tilt_x, seed_offset):
        nx, nz = 14, 14
        grid = []
        rot_m = Euler((tilt_x, 0.0, rot_z), 'XYZ').to_matrix()
        for iz in range(nz + 1):
            vn = iz / nz
            row = []
            for ix in range(nx + 1):
                un = ix / nx
                # Irregular organic torn gold leaf silhouette
                edge_wave = 0.14 * math.sin(vn * 9.0 + seed_offset) + 0.10 * math.cos(un * 11.0 + seed_offset * 1.7)
                lx = (un - 0.5) * w * (0.78 + 0.35 * math.sin(vn * math.pi) + edge_wave)
                lz = vn * h * (0.88 + 0.18 * math.sin(un * math.pi * 2.0 + seed_offset))
                # Multi-frequency sculptural crinkle waves catching specular highlights from all angles
                ly = (
                    0.022 * math.sin(un * 7.5 + vn * 5.0 + seed_offset)
                    + 0.014 * math.cos(un * 14.0 - vn * 11.0 + seed_offset * 2.0)
                    + 0.008 * math.sin(un * 23.0 + vn * 19.0)
                    - 0.025 * ((un - 0.5) ** 2) * 4.0
                )
                p = rot_m @ Vector((lx, ly, lz)) + Vector((cx, cy, cz))
                row.append(bm_dst.verts.new(p))
            grid.append(row)
        for iz in range(nz):
            for ix in range(nx):
                f = bm_dst.faces.new((grid[iz][ix], grid[iz][ix + 1], grid[iz + 1][ix + 1], grid[iz + 1][ix]))
                f.loops[0][uv_lyr].uv = (ix / nx, iz / nz)
                f.loops[1][uv_lyr].uv = ((ix + 1) / nx, iz / nz)
                f.loops[2][uv_lyr].uv = ((ix + 1) / nx, (iz + 1) / nz)
                f.loops[3][uv_lyr].uv = (ix / nx, (iz + 1) / nz)

    # Main luxury Kanazawa gold leaf sheet + 2 delicate fluttering accent flakes
    add_crinkled_flake(bm_g, uv_g,  0.00,  0.00, 0.00, 0.22, 0.21,  0.00,  0.12, 1.0)
    add_crinkled_flake(bm_g, uv_g, -0.07, -0.02, 0.03, 0.11, 0.12,  0.65, -0.28, 3.7)
    add_crinkled_flake(bm_g, uv_g,  0.08,  0.02, 0.05, 0.10, 0.11, -0.75,  0.32, 6.2)

    gold_obj = mesh_from_bm("Topping_GoldLeaf", bm_g, col, mat=mat_gold_leaf, smooth=True)
    # Give gold leaf ultra-thin double-sided solid thickness so it never disappears from backface culling!
    sol_g = gold_obj.modifiers.new("Solidify", 'SOLIDIFY')
    sol_g.thickness = 0.0035
    bpy.context.view_layer.objects.active = gold_obj
    gold_obj.select_set(True)
    bpy.ops.object.modifier_apply(modifier=sol_g.name)
    gold_obj.select_set(False)
    set_smooth(gold_obj)

    out_path = os.path.join(ASSETS_DIR, "toppings.glb")
    export_glb(out_path)
    return inspect_exported_scene("toppings.glb", out_path)


# ---------------------------------------------------------------------------
# glTF 2.0 Export & Diagnostics
# ---------------------------------------------------------------------------
def export_glb(filepath):
    bpy.ops.export_scene.gltf(
        filepath=filepath,
        export_format='GLB',
        export_yup=True,
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials='EXPORT',
        export_image_format='JPEG',
        export_image_quality=90,
        export_draco_mesh_compression_enable=False,
        export_lights=False,
        export_cameras=False,
    )


def inspect_exported_scene(label, filepath):
    """Collect polycount, file size, object list, and glTF Y-up bounding box for verification."""
    tris = 0
    objs_info = []
    min_gl = Vector((1e9, 1e9, 1e9))
    max_gl = Vector((-1e9, -1e9, -1e9))

    for obj in bpy.data.objects:
        if obj.type == 'MESH':
            me = obj.data
            me.calc_loop_triangles()
            obj_tris = len(me.loop_triangles)
            tris += obj_tris
            # Convert world corners from Blender (X,Y,Z) to glTF Y-up (X, Z, -Y)
            o_min = Vector((1e9, 1e9, 1e9))
            o_max = Vector((-1e9, -1e9, -1e9))
            for corner in obj.bound_box:
                w = obj.matrix_world @ Vector(corner)
                gl = Vector((w.x, w.z, -w.y))
                for k in range(3):
                    o_min[k] = min(o_min[k], gl[k])
                    o_max[k] = max(o_max[k], gl[k])
                    min_gl[k] = min(min_gl[k], gl[k])
                    max_gl[k] = max(max_gl[k], gl[k])
            objs_info.append((obj.name, obj_tris, tuple(round(v, 3) for v in o_min), tuple(round(v, 3) for v in o_max)))
        elif obj.type == 'EMPTY':
            w = obj.matrix_world.translation
            gl = (round(w.x, 3), round(w.z, 3), round(-w.y, 3))
            objs_info.append((f"{obj.name} (EMPTY)", 0, gl, gl))

    size_kb = os.path.getsize(filepath) / 1024.0
    info = {
        "label": label,
        "path": filepath,
        "size_kb": round(size_kb, 1),
        "tris": tris,
        "bbox_min_gl": tuple(round(v, 3) for v in min_gl),
        "bbox_max_gl": tuple(round(v, 3) for v in max_gl),
        "objects": objs_info,
    }
    print(f"[EXPORT] {label}: {size_kb:.1f} KB | {tris} tris | glTF bbox min={info['bbox_min_gl']} max={info['bbox_max_gl']}")
    for oname, otris, omin, omax in objs_info:
        print(f"   - {oname}: {otris} tris | glTF {omin} -> {omax}")
    return info


# ---------------------------------------------------------------------------
# Studio EEVEE Next Preview Renders (Imports the ACTUAL exported GLBs!)
# ---------------------------------------------------------------------------
def build_preview_swirl_mesh(col):
    """Temporary studio-only 8-point star soft-serve swirl to showcase waffle_cone + toppings in hero shot."""
    # Glossy creamy vanilla-matcha swirl material
    mat = bpy.data.materials.new("Preview_SoftServe")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Roughness'].default_value = 0.22
    if 'Coat Weight' in bsdf.inputs:
        bsdf.inputs['Coat Weight'].default_value = 0.55
        bsdf.inputs['Coat Roughness'].default_value = 0.08
    if 'Subsurface Weight' in bsdf.inputs:
        bsdf.inputs['Subsurface Weight'].default_value = 0.25
        bsdf.inputs['Subsurface Scale'].default_value = 0.06
    # 2-tone creamy vanilla x uji matcha twist via Object/UV wave
    tc = nt.nodes.new('ShaderNodeTexCoord')
    sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    wave = nt.nodes.new('ShaderNodeMath')
    wave.operation = 'SINE'
    mul = nt.nodes.new('ShaderNodeMath')
    mul.operation = 'MULTIPLY'
    mul.inputs[1].default_value = 6.28318 * 2.0
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.44
    ramp.color_ramp.elements[0].color = (0.99, 0.96, 0.87, 1.0)  # rich Hokkaido vanilla
    ramp.color_ramp.elements[1].position = 0.56
    ramp.color_ramp.elements[1].color = (0.42, 0.66, 0.34, 1.0)  # Uji matcha green
    nt.links.new(tc.outputs['UV'], sep.inputs['Vector'])
    nt.links.new(sep.outputs['X'], mul.inputs[0])
    nt.links.new(mul.outputs['Value'], wave.inputs[0])
    # Map [-1,1] to [0,1]
    mr = nt.nodes.new('ShaderNodeMapRange')
    mr.inputs['From Min'].default_value = -1.0
    mr.inputs['From Max'].default_value = 1.0
    nt.links.new(wave.outputs['Value'], mr.inputs['Value'])
    nt.links.new(mr.outputs['Result'], ramp.inputs['Fac'])
    nt.links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])

    # Sweep 8-point star cross-section along a 4.5-turn tapering spiral peaking sharply at top!
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()
    steps = 200
    star_pts = 40
    turns = 4.25
    rings = []
    for i in range(steps + 1):
        t = i / steps
        ang = turns * 2.0 * math.pi * t
        # Centerline tapers smoothly to 0 at the graceful peak
        rad_path = 0.25 * ((1.0 - t) ** 0.85)
        z = -0.02 + 1.08 * t + 0.08 * (t ** 3)
        cx = rad_path * math.cos(ang)
        cy = rad_path * math.sin(ang)
        # Tube radius tapers sharply at the very top peak
        tube_r = 0.165 * (1.0 - 0.84 * (t ** 1.35))
        if t > 0.92:
            tube_r *= max(0.06, (1.0 - (t - 0.92) / 0.08) ** 0.7)
        # Tangent frame
        dt = 0.002
        t2 = min(1.0, t + dt)
        ang2 = turns * 2.0 * math.pi * t2
        rp2 = 0.25 * ((1.0 - t2) ** 0.85)
        z2 = -0.02 + 1.08 * t2 + 0.08 * (t2 ** 3)
        p0 = Vector((cx, cy, z))
        p1 = Vector((rp2 * math.cos(ang2), rp2 * math.sin(ang2), z2))
        tang = (p1 - p0).normalized() if (p1 - p0).length > 1e-6 else Vector((0.0, 0.0, 1.0))
        up_ref = Vector((0.0, 0.0, 1.0)) if abs(tang.z) < 0.95 else Vector((1.0, 0.0, 0.0))
        side = tang.cross(up_ref).normalized()
        up_n = side.cross(tang).normalized()
        ring = []
        for k in range(star_pts):
            ka = 2.0 * math.pi * k / star_pts
            flute = 0.76 + 0.24 * ((0.5 + 0.5 * math.cos(8.0 * ka)) ** 1.2)
            rr = tube_r * flute
            p = p0 + (side * math.cos(ka) + up_n * math.sin(ka)) * rr
            ring.append(bm.verts.new(p))
        rings.append(ring)

    for i in range(steps):
        for k in range(star_pts):
            kn = (k + 1) % star_pts
            f = bm.faces.new((rings[i][k], rings[i][kn], rings[i + 1][kn], rings[i + 1][k]))
            f.loops[0][uv_layer].uv = (k / star_pts, i / steps)
            f.loops[1][uv_layer].uv = ((k + 1) / star_pts, i / steps)
            f.loops[2][uv_layer].uv = ((k + 1) / star_pts, (i + 1) / steps)
            f.loops[3][uv_layer].uv = (k / star_pts, (i + 1) / steps)

    # Cap peak tip
    top_v = bm.verts.new((0.0, 0.0, 1.18))
    for k in range(star_pts):
        kn = (k + 1) % star_pts
        f = bm.faces.new((rings[-1][k], rings[-1][kn], top_v))
        for lp in f.loops:
            lp[uv_layer].uv = (0.5, 1.0)

    return mesh_from_bm("Preview_Swirl", bm, col, mat=mat, smooth=True)


def setup_studio_render(res_x=1280, res_y=960, samples=48):
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE_NEXT'
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.eevee.taa_render_samples = samples
    scene.eevee.use_raytracing = True
    scene.eevee.use_gtao = True
    scene.eevee.use_shadows = True

    scene.view_settings.view_transform = 'AgX'
    try:
        scene.view_settings.look = 'AgX - Punchy'
    except Exception:
        pass
    scene.view_settings.exposure = 0.15

    # Warm sunlit studio HDRI-like procedural world
    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputWorld')
    bg = nt.nodes.new('ShaderNodeBackground')
    bg.inputs['Color'].default_value = (0.98, 0.93, 0.85, 1.0)
    bg.inputs['Strength'].default_value = 0.75
    nt.links.new(bg.outputs['Background'], out.inputs['Surface'])


def add_area_light(name, loc, target, energy, color, size, col):
    ldata = bpy.data.lights.new(name, type='AREA')
    ldata.energy = energy
    ldata.color = color
    ldata.size = size
    lobj = bpy.data.objects.new(name, ldata)
    lobj.location = loc
    direction = Vector(target) - Vector(loc)
    lobj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    link_obj(lobj, col)
    return lobj


def add_camera(name, loc, target, lens, col, dof_dist=None, fstop=2.8):
    cdata = bpy.data.cameras.new(name)
    cdata.lens = lens
    if dof_dist is not None:
        cdata.dof.use_dof = True
        cdata.dof.focus_distance = dof_dist
        cdata.dof.aperture_fstop = fstop
    cobj = bpy.data.objects.new(name, cdata)
    cobj.location = loc
    direction = Vector(target) - Vector(loc)
    cobj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    link_obj(cobj, col)
    bpy.context.scene.camera = cobj
    return cobj


def import_glb_as_root(filepath, root_name, col):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=filepath)
    added = [o for o in bpy.data.objects if o not in before]
    root = bpy.data.objects.new(root_name, None)
    link_obj(root, col)
    for o in added:
        if o.parent is None:
            o.parent = root
    return root, added


def render_previews(preview_dir):
    os.makedirs(preview_dir, exist_ok=True)

    # -------------------------------------------------------------------------
    # PREVIEW 1: Hero Close-Up Turntable (waffle_cone + 5 toppings + star nozzle + preview swirl)
    # -------------------------------------------------------------------------
    clear_scene()
    setup_studio_render(res_x=1280, res_y=960, samples=48)
    col = ensure_collection("HeroPreview")

    # Warm pastel patisserie studio cyclorama floor
    mat_floor = make_pbr_material("StudioFloor", base_color=(0.94, 0.89, 0.82, 1.0), roughness=0.42)
    floor = create_beveled_box("StudioPedestal", (12.0, 12.0, 0.2), (0.0, 0.0, -1.52), 0.02, col, mat_floor, 1)

    # Ceramic presentation plate under the cone & showcase toppings
    mat_plate = make_pbr_material("HeroPlate", base_color=(0.97, 0.96, 0.94, 1.0), roughness=0.14, coat_weight=0.5)
    plate = create_lathe_mesh(
        "Plate", [(0.005, -1.42), (0.95, -1.42), (1.12, -1.36), (1.14, -1.34), (0.92, -1.38), (0.005, -1.39)],
        48, col, mat=mat_plate
    )

    # Import REAL exported waffle_cone.glb right at origin (0, 0, 0)
    cone_root, _ = import_glb_as_root(os.path.join(ASSETS_DIR, "waffle_cone.glb"), "HeroCone", col)
    cone_root.location = (0.0, 0.0, 0.0)

    # Add glossy 2-tone preview swirl inside the cone to showcase exact rim fit
    swirl = build_preview_swirl_mesh(col)
    swirl.location = (0.0, 0.0, 0.0)

    # Import REAL exported soft_machine.glb positioned cleanly so the 8-point star nozzle hovers
    # directly above the swirl peak while hiding only the lower drip tray in this pedestal turntable
    # (in the wide cafe shot, the entire machine + drip tray rests cleanly on the counter!)
    mach_root, mach_objs = import_glb_as_root(os.path.join(ASSETS_DIR, "soft_machine.glb"), "HeroMachine", col)
    mach_root.location = (0.0, 0.0, 1.24)
    for mo in mach_objs:
        # Keep the 8-point star nozzle hovering right above the hero swirl for close-up inspection
        if mo.name != "Nozzle_StarTip":
            mo.hide_render = True

    # Import REAL exported toppings.glb and arrange all 5 toppings artfully on the swirl!
    top_root, top_objs = import_glb_as_root(os.path.join(ASSETS_DIR, "toppings.glb"), "HeroToppings", col)
    by_name = {o.name: o for o in top_objs}

    if "Topping_Strawberry" in by_name:
        o = by_name["Topping_Strawberry"]
        o.location = (0.21, -0.25, 0.46)
        o.rotation_euler = (math.radians(22), math.radians(-18), math.radians(25))
    if "Topping_Wafer" in by_name:
        o = by_name["Topping_Wafer"]
        o.location = (-0.23, -0.05, 0.24)
        o.rotation_euler = (math.radians(10), math.radians(-28), math.radians(15))
    if "Topping_ChocoStick" in by_name:
        o = by_name["Topping_ChocoStick"]
        o.location = (0.24, 0.04, 0.24)
        o.rotation_euler = (math.radians(-8), math.radians(26), math.radians(-20))
    if "Topping_Macaron" in by_name:
        o = by_name["Topping_Macaron"]
        o.location = (-0.27, -0.27, 0.14)
        o.rotation_euler = (math.radians(62), math.radians(18), math.radians(-30))
    if "Topping_GoldLeaf" in by_name:
        o = by_name["Topping_GoldLeaf"]
        o.location = (0.01, -0.21, 0.72)
        o.rotation_euler = (math.radians(-10), math.radians(12), math.radians(8))

    # Also import a second copy of toppings.glb arranged cleanly in a foreground tasting lineup on the ceramic plate!
    top2_root, top2_objs = import_glb_as_root(os.path.join(ASSETS_DIR, "toppings.glb"), "HeroToppingsLineup", col)
    b2 = {o.name.split('.')[0]: o for o in top2_objs}
    lineup = {
        "Topping_Macaron":    (-0.74, -0.52, -1.39, (0.0, 0.0, 0.3)),
        "Topping_Strawberry": (-0.42, -0.72, -1.39, (0.0, 0.0, 0.2)),
        "Topping_GoldLeaf":   ( 0.42, -0.72, -1.38, (0.0, 0.0, -0.35)),
        "Topping_Wafer":      ( 0.66, -0.42, -1.33, (math.radians(85), 0.0, math.radians(-32))),
        "Topping_ChocoStick": ( 0.84, -0.28, -1.35, (math.radians(85), 0.0, math.radians(-20))),
    }
    for k, (lx, ly, lz, rot) in lineup.items():
        if k in b2:
            b2[k].location = (lx, ly, lz)
            b2[k].rotation_euler = rot

    # 3-Point Pixar Studio Lighting
    add_area_light("KeyLight",  (2.4, -2.8, 2.6), (0.0, 0.0, 0.0), energy=260, color=(1.0, 0.96, 0.90), size=2.4, col=col)
    add_area_light("FillLight", (-2.8, -1.8, 1.4), (0.0, 0.0, -0.2), energy=120, color=(0.88, 0.94, 1.0), size=2.8, col=col)
    add_area_light("RimLight",  (-1.6,  2.6, 2.4), (0.0, 0.0, 0.2), energy=240, color=(1.0, 0.88, 0.70), size=1.8, col=col)

    add_camera("HeroCam", loc=(0.72, -4.65, 0.34), target=(0.02, 0.0, 0.04), lens=44, col=col, dof_dist=4.7, fstop=5.0)

    hero_path = os.path.join(preview_dir, "preview_hero_closeup.png")
    bpy.context.scene.render.filepath = hero_path
    bpy.ops.render.render(write_still=True)
    print(f"[RENDER] Saved hero close-up: {hero_path}")

    # -------------------------------------------------------------------------
    # PREVIEW 2: Wide Sunlit Artisanal Cafe Shot (soft_machine + cafe_counter + waffle_cone)
    # -------------------------------------------------------------------------
    clear_scene()
    setup_studio_render(res_x=1280, res_y=960, samples=48)
    col = ensure_collection("CafePreview")

    # Import REAL cafe_counter.glb & soft_machine.glb BOTH at (0, 0, 0) to prove seamless alignment!
    import_glb_as_root(os.path.join(ASSETS_DIR, "cafe_counter.glb"), "CafeBackdrop", col)
    import_glb_as_root(os.path.join(ASSETS_DIR, "soft_machine.glb"), "DispenserMachine", col)

    # Import waffle_cone.glb poised naturally right under the star nozzle!
    cone_w, _ = import_glb_as_root(os.path.join(ASSETS_DIR, "waffle_cone.glb"), "ConeUnderNozzle", col)
    cone_w.location = (0.0, 0.0, -0.30)

    # Add a soft-serve swirl mid-extrusion from the nozzle into the cone!
    swirl_w = build_preview_swirl_mesh(col)
    swirl_w.scale = (0.72, 0.72, 0.36)
    swirl_w.location = (0.0, 0.0, -0.32)

    # Warm sunlit window key light + soft fill + pendant lamp warm point lights
    add_area_light("SunWindow", (-4.2, -3.6, 4.0), (0.0, 0.5, 0.2), energy=950, color=(1.0, 0.94, 0.84), size=3.5, col=col)
    add_area_light("CoolFill",  ( 4.0, -3.4, 2.2), (0.0, 0.6, 0.2), energy=320, color=(0.88, 0.94, 1.0), size=4.0, col=col)
    for idx, px in enumerate((-2.25, 2.25)):
        pl = bpy.data.lights.new(f"PendantGlow_{idx}", type='POINT')
        pl.energy = 160
        pl.color = (1.0, 0.82, 0.50)
        pl.shadow_soft_size = 0.25
        po = bpy.data.objects.new(f"PendantGlow_{idx}", pl)
        po.location = (px, 0.55, 2.60)
        link_obj(po, col)

    add_camera("WideCam", loc=(0.75, -6.35, 0.88), target=(0.0, 0.55, 0.52), lens=34, col=col, dof_dist=6.6, fstop=6.3)

    wide_path = os.path.join(preview_dir, "preview_cafe_wide.png")
    bpy.context.scene.render.filepath = wide_path
    bpy.ops.render.render(write_still=True)
    print(f"[RENDER] Saved wide cafe shot: {wide_path}")


# ---------------------------------------------------------------------------
# Main Entry
# ---------------------------------------------------------------------------
def main():
    preview_dir = parse_extra_args()
    print("=== Day 20 SWIRL MASTER 3D — Building PBR GLB Assets ===")
    reports = [
        build_waffle_cone_asset(),
        build_soft_machine_asset(),
        build_cafe_counter_asset(),
        build_toppings_asset(),
    ]
    total_kb = sum(r["size_kb"] for r in reports)
    total_tris = sum(r["tris"] for r in reports)
    print(f"=== TOTAL: {total_kb:.1f} KB ({total_kb / 1024.0:.2f} MB) | {total_tris} tris across 4 GLBs ===")

    if preview_dir:
        render_previews(preview_dir)


if __name__ == "__main__":
    main()
