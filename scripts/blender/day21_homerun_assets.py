"""
Day 21 "HOMERUN DERBY 3D" (一人称3D・165km/h魔球ぶっ飛ばしホームランダービー)
==========================================================================
High-Craft Blender 4.5 PBR Asset Pipeline
Runs headlessly via:
    "C:\\Program Files\\Blender Foundation\\Blender 4.5\\blender.exe" --background --python scripts/blender/day21_homerun_assets.py -- --preview-dir <dir>

Generates 3 mobile-optimized glTF 2.0 binary (.glb) assets in games/day21-homerun-derby-3d/assets/:
  1. baseball_gear.glb (~100-150 KB) — Pro_Bat (origin at grip knob, +Y to 1.05) + Pro_Baseball (r=0.11, 512x512 leather + raised 108-stitch red seams)
  2. pitcher.glb       (~100-150 KB) — Articulated anime-80% pro pitcher facing +Z, height ~1.85m, feet at y=0:
                                       Pitcher_Body, Pitcher_ArmR (-0.26, 1.42, 0), Pitcher_ArmL (+0.26, 1.42, 0),
                                       Pitcher_LegL (+0.12, 0.92, 0), Pitcher_LegR (-0.12, 0.92, 0)
  3. stadium.glb       (~220-340 KB) — Pro night-game ballpark origin at Home Plate (0,0,0), mound at z=-18.44 (y=0.28),
                                       curved navy outfield wall (z=-95, h=3.8m, yellow HR line, 100M/122M/100M),
                                       grandstand bowls, 4 floodlight pylons, Scoreboard_Target (z=-110, y=8..24, w=30),
                                       Billboard_Left (-32, z=-106), Billboard_Right (+32, z=-106), and neon Night Ferris Wheel (+48, z=-138).
"""

import math
import os
import sys
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix, Euler


# ---------------------------------------------------------------------------
# Paths & CLI arguments
# ---------------------------------------------------------------------------
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "..", ".."))
ASSETS_DIR = os.path.join(REPO_ROOT, "games", "day21-homerun-derby-3d", "assets")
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
# Coordinate Convention Helpers
# Blender (X, Y, Z) -> glTF / Three.js Y-up (X, Z, -Y)
# Therefore Three.js (tx, ty, tz) -> Blender (tx, -tz, ty)
# ---------------------------------------------------------------------------
def t2b(tx, ty, tz):
    return Vector((tx, -tz, ty))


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


def set_smooth(obj):
    if obj.type != 'MESH':
        return
    mesh = obj.data
    n = len(mesh.polygons)
    if n > 0:
        mesh.polygons.foreach_set("use_smooth", [True] * n)
    mesh.update()


def apply_box_uv(obj, scale=1.0):
    mesh = obj.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    uv_layer = bm.loops.layers.uv.verify()
    for face in bm.faces:
        n = face.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for lp in face.loops:
            co = lp.vert.co
            if az >= ax and az >= ay:
                u, v = co.x * scale, co.y * scale
            elif ax >= ay and ax >= az:
                u, v = co.y * scale, co.z * scale
            else:
                u, v = co.x * scale, co.z * scale
            lp[uv_layer].uv = (u, v)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()


def mesh_from_bm(name, bm, col, mat=None, smooth=True, recalc_normals=True):
    if recalc_normals:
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


def join_objects(objs, target_name, col, keep_location=None):
    """Join objects into one mesh. If keep_location is set, vertices are shifted so object origin stays at keep_location."""
    if not objs:
        return None
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    res = bpy.context.view_layer.objects.active
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    if keep_location is not None:
        loc = Vector(keep_location)
        for v in res.data.vertices:
            v.co -= loc
        res.data.update()
        res.location = loc
    res.name = target_name
    if res.data is not None:
        res.data.name = target_name
    res.select_set(False)
    link_obj(res, col)
    return res


def create_box(name, size_xyz, center_xyz, col, mat=None, bevel_w=0.0, segments=1, uv_scale=1.0, rot_euler=(0.0, 0.0, 0.0)):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    sx, sy, sz = size_xyz
    rot_m = Euler(rot_euler, 'XYZ').to_matrix()
    c = Vector(center_xyz)
    for v in bm.verts:
        p = Vector((v.co.x * sx, v.co.y * sy, v.co.z * sz))
        v.co = rot_m @ p + c
    if bevel_w > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel_w, segments=segments, affect='EDGES', clamp_overlap=True)
    obj = mesh_from_bm(name, bm, col, mat=mat, smooth=(bevel_w > 0))
    apply_box_uv(obj, scale=uv_scale)
    return obj


def create_lathe_mesh(name, profile_rz, radial_segs, col, mat=None, cap_bottom=True, cap_top=True, uv_v_scale=1.0, offset=(0.0, 0.0, 0.0)):
    ox, oy, oz = offset
    bm = bmesh.new()
    rings = []
    n_prof = len(profile_rz)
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
            ring.append(bm.verts.new((ox + r * math.cos(ang), oy + r * math.sin(ang), oz + z)))
        rings.append(ring)

    uv_layer = bm.loops.layers.uv.verify()
    for i in range(n_prof - 1):
        v0 = (arc[i] / total_arc) * uv_v_scale
        v1 = (arc[i + 1] / total_arc) * uv_v_scale
        for j in range(radial_segs):
            jn = (j + 1) % radial_segs
            try:
                f = bm.faces.new((rings[i][j], rings[i][jn], rings[i + 1][jn], rings[i + 1][j]))
                f.loops[0][uv_layer].uv = (j / radial_segs, v0)
                f.loops[1][uv_layer].uv = ((j + 1) / radial_segs, v0)
                f.loops[2][uv_layer].uv = ((j + 1) / radial_segs, v1)
                f.loops[3][uv_layer].uv = (j / radial_segs, v1)
            except ValueError:
                pass

    if cap_bottom and profile_rz[0][0] > 1e-5:
        c = bm.verts.new((ox, oy, oz + profile_rz[0][1]))
        for j in range(radial_segs):
            jn = (j + 1) % radial_segs
            try:
                f = bm.faces.new((rings[0][jn], rings[0][j], c))
                for lp in f.loops:
                    lp[uv_layer].uv = (0.5, 0.0)
            except ValueError:
                pass
    if cap_top and profile_rz[-1][0] > 1e-5:
        c = bm.verts.new((ox, oy, oz + profile_rz[-1][1]))
        for j in range(radial_segs):
            jn = (j + 1) % radial_segs
            try:
                f = bm.faces.new((rings[-1][j], rings[-1][jn], c))
                for lp in f.loops:
                    lp[uv_layer].uv = (0.5, 1.0)
            except ValueError:
                pass
    return mesh_from_bm(name, bm, col, mat=mat, smooth=True)


def create_tube(name, points, radii, radial_segs, col, mat=None, cap_start=True, cap_end=True, closed=False):
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()
    n = len(points)
    rings = []
    prev_up = None
    for i in range(n):
        p = Vector(points[i])
        if closed:
            p_prev = Vector(points[(i - 1) % n])
            p_next = Vector(points[(i + 1) % n])
            tang = (p_next - p_prev).normalized()
        elif i == 0:
            tang = (Vector(points[1]) - p).normalized()
        elif i == n - 1:
            tang = (p - Vector(points[i - 1])).normalized()
        else:
            tang = (Vector(points[i + 1]) - Vector(points[i - 1])).normalized()
        if tang.length < 1e-6:
            tang = Vector((0.0, 0.0, 1.0))
        if prev_up is None:
            ref = Vector((0.0, 0.0, 1.0)) if abs(tang.z) < 0.92 else Vector((1.0, 0.0, 0.0))
            side = tang.cross(ref).normalized()
            up_v = side.cross(tang).normalized()
        else:
            side = tang.cross(prev_up)
            if side.length < 1e-5:
                side = tang.cross(Vector((1.0, 0.0, 0.0)))
            side.normalize()
            up_v = side.cross(tang).normalized()
        prev_up = up_v

        r = radii[i] if isinstance(radii, (list, tuple)) else radii
        ring = []
        for j in range(radial_segs):
            ang = 2.0 * math.pi * j / radial_segs
            ring.append(bm.verts.new(p + (side * math.cos(ang) + up_v * math.sin(ang)) * r))
        rings.append(ring)

    seg_count = n if closed else (n - 1)
    for i in range(seg_count):
        inext = (i + 1) % n
        v0 = i / max(1, seg_count)
        v1 = (i + 1) / max(1, seg_count)
        for j in range(radial_segs):
            jn = (j + 1) % radial_segs
            f = bm.faces.new((rings[i][j], rings[i][jn], rings[inext][jn], rings[inext][j]))
            f.loops[0][uv_layer].uv = (j / radial_segs, v0)
            f.loops[1][uv_layer].uv = ((j + 1) / radial_segs, v0)
            f.loops[2][uv_layer].uv = ((j + 1) / radial_segs, v1)
            f.loops[3][uv_layer].uv = (j / radial_segs, v1)

    if not closed:
        if cap_start:
            c0 = bm.verts.new(Vector(points[0]))
            for j in range(radial_segs):
                jn = (j + 1) % radial_segs
                f = bm.faces.new((rings[0][jn], rings[0][j], c0))
                for lp in f.loops:
                    lp[uv_layer].uv = (0.5, 0.0)
        if cap_end:
            c1 = bm.verts.new(Vector(points[-1]))
            for j in range(radial_segs):
                jn = (j + 1) % radial_segs
                f = bm.faces.new((rings[-1][j], rings[-1][jn], c1))
                for lp in f.loops:
                    lp[uv_layer].uv = (0.5, 1.0)

    return mesh_from_bm(name, bm, col, mat=mat, smooth=True)


def create_ellipsoid(name, center_xyz, radii_xyz, u_segs, v_segs, col, mat=None, rot_euler=(0.0, 0.0, 0.0)):
    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.verify()
    rx, ry, rz = radii_xyz
    c = Vector(center_xyz)
    rot_m = Euler(rot_euler, 'XYZ').to_matrix()
    rings = []
    for iv in range(1, v_segs):
        theta = math.pi * iv / v_segs  # 0 top -> pi bottom
        st, ct = math.sin(theta), math.cos(theta)
        ring = []
        for iu in range(u_segs):
            phi = 2.0 * math.pi * iu / u_segs
            p = Vector((rx * st * math.cos(phi), ry * st * math.sin(phi), rz * ct))
            ring.append(bm.verts.new(rot_m @ p + c))
        rings.append(ring)

    top_v = bm.verts.new(rot_m @ Vector((0.0, 0.0, rz)) + c)
    bot_v = bm.verts.new(rot_m @ Vector((0.0, 0.0, -rz)) + c)

    for iu in range(u_segs):
        iun = (iu + 1) % u_segs
        f = bm.faces.new((rings[0][iu], rings[0][iun], top_v))
        for lp in f.loops:
            lp[uv_l].uv = (iu / u_segs, 1.0)
        f2 = bm.faces.new((rings[-1][iun], rings[-1][iu], bot_v))
        for lp in f2.loops:
            lp[uv_l].uv = (iu / u_segs, 0.0)

    for iv in range(len(rings) - 1):
        v0 = 1.0 - (iv + 1) / v_segs
        v1 = 1.0 - (iv + 2) / v_segs
        for iu in range(u_segs):
            iun = (iu + 1) % u_segs
            f = bm.faces.new((rings[iv][iu], rings[iv + 1][iu], rings[iv + 1][iun], rings[iv][iun]))
            f.loops[0][uv_l].uv = (iu / u_segs, v0)
            f.loops[1][uv_l].uv = (iu / u_segs, v1)
            f.loops[2][uv_l].uv = ((iu + 1) / u_segs, v1)
            f.loops[3][uv_l].uv = ((iu + 1) / u_segs, v0)

    return mesh_from_bm(name, bm, col, mat=mat, smooth=True)


# ---------------------------------------------------------------------------
# Procedural Image, Bitmap Font & PBR Material Helpers
# ---------------------------------------------------------------------------
def image_from_rgba(name, rgba_float, colorspace='sRGB'):
    h, w, _ = rgba_float.shape
    img = bpy.data.images.new(name, width=w, height=h, alpha=True, float_buffer=False)
    img.colorspace_settings.name = colorspace
    arr = np.clip(rgba_float, 0.0, 1.0).astype(np.float32)
    img.pixels.foreach_set(arr.ravel())
    img.pack()
    return img


def height_to_normal(height_2d, strength=3.0):
    dx = (np.roll(height_2d, -1, axis=1) - np.roll(height_2d, 1, axis=1)) * 0.5 * strength
    dy = (np.roll(height_2d, -1, axis=0) - np.roll(height_2d, 1, axis=0)) * 0.5 * strength
    nx, ny, nz = -dx, -dy, np.ones_like(height_2d)
    norm = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-8
    out = np.zeros((height_2d.shape[0], height_2d.shape[1], 4), dtype=np.float32)
    out[..., 0] = (nx / norm) * 0.5 + 0.5
    out[..., 1] = (ny / norm) * 0.5 + 0.5
    out[..., 2] = (nz / norm) * 0.5 + 0.5
    out[..., 3] = 1.0
    return out


def value_noise_2d(h, w, grid_y, grid_x, seed=42):
    rng = np.random.default_rng(seed)
    grid = rng.random((grid_y, grid_x), dtype=np.float32)
    ys = np.linspace(0, grid_y, h, endpoint=False)
    xs = np.linspace(0, grid_x, w, endpoint=False)
    yi = np.floor(ys).astype(np.int32)
    xi = np.floor(xs).astype(np.int32)
    yf = ys - yi
    xf = xs - xi
    yf = yf * yf * (3.0 - 2.0 * yf)
    xf = xf * xf * (3.0 - 2.0 * xf)
    y0, y1 = yi % grid_y, (yi + 1) % grid_y
    x0, x1 = xi % grid_x, (xi + 1) % grid_x
    v00 = grid[np.ix_(y0, x0)]
    v10 = grid[np.ix_(y0, x1)]
    v01 = grid[np.ix_(y1, x0)]
    v11 = grid[np.ix_(y1, x1)]
    vx0 = v00 * (1.0 - xf[None, :]) + v10 * xf[None, :]
    vx1 = v01 * (1.0 - xf[None, :]) + v11 * xf[None, :]
    return vx0 * (1.0 - yf[:, None]) + vx1 * yf[:, None]


def fbm_2d(h, w, base_grid=8, octaves=3, seed=42):
    acc = np.zeros((h, w), dtype=np.float32)
    amp, norm = 0.5, 0.0
    for k in range(octaves):
        g = base_grid * (2 ** k)
        acc += amp * value_noise_2d(h, w, g, g, seed=seed + k * 13)
        norm += amp
        amp *= 0.5
    return acc / max(norm, 1e-6)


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
    'K': ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    'L': ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    'M': ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    'N': ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    'O': ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    'P': ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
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
    '/': ["00001", "00010", "00100", "00100", "01000", "10000", "00000"],
    '!': ["00100", "00100", "00100", "00100", "00100", "00000", "00100"],
    '-': ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    ':': ["00000", "01100", "01100", "00000", "01100", "01100", "00000"],
    ' ': ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
}


def draw_text(img_rgba, text, cx, cy, scale, color_rgb, align='center', alpha=1.0):
    h, w, _ = img_rgba.shape
    char_w = 6 * scale
    total_w = len(text) * char_w - scale
    if align == 'center':
        x0 = int(cx - total_w * 0.5)
    elif align == 'right':
        x0 = int(cx - total_w)
    else:
        x0 = int(cx)
    y_top = int(cy + 3.5 * scale)
    c = np.array(color_rgb, dtype=np.float32)
    for idx, ch in enumerate(text.upper()):
        glyph = FONT_5X7.get(ch, FONT_5X7[' '])
        gx = x0 + idx * char_w
        for r_idx, row in enumerate(glyph):
            for c_idx, bit in enumerate(row):
                if bit == '1':
                    px0, px1 = gx + c_idx * scale, gx + (c_idx + 1) * scale
                    py1, py0 = y_top - r_idx * scale, y_top - (r_idx + 1) * scale
                    if px1 > 0 and px0 < w and py1 > 0 and py0 < h:
                        xa, xb = max(0, px0), min(w, px1)
                        ya, yb = max(0, py0), min(h, py1)
                        img_rgba[ya:yb, xa:xb, :3] = img_rgba[ya:yb, xa:xb, :3] * (1.0 - alpha) + c * alpha


def make_pbr_material(
    name,
    base_color=(0.8, 0.8, 0.8, 1.0),
    metallic=0.0,
    roughness=0.5,
    albedo_img=None,
    normal_img=None,
    normal_strength=1.0,
    emissive_img=None,
    emissive_color=None,
    emissive_strength=0.0,
    coat_weight=0.0,
    coat_roughness=0.1,
    double_sided=False,
):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    mat.use_backface_culling = not double_sided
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
    if coat_weight > 0.0 and 'Coat Weight' in bsdf.inputs:
        bsdf.inputs['Coat Weight'].default_value = coat_weight
        bsdf.inputs['Coat Roughness'].default_value = coat_roughness

    if albedo_img is not None:
        tex = nt.nodes.new('ShaderNodeTexImage')
        tex.image = albedo_img
        tex.location = (-350, 240)
        nt.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])

    if normal_img is not None:
        ntex = nt.nodes.new('ShaderNodeTexImage')
        ntex.image = normal_img
        ntex.location = (-550, -280)
        nmap = nt.nodes.new('ShaderNodeNormalMap')
        nmap.inputs['Strength'].default_value = normal_strength
        nmap.location = (-250, -280)
        nt.links.new(ntex.outputs['Color'], nmap.inputs['Color'])
        nt.links.new(nmap.outputs['Normal'], bsdf.inputs['Normal'])

    if emissive_img is not None:
        etex = nt.nodes.new('ShaderNodeTexImage')
        etex.image = emissive_img
        etex.location = (-350, -520)
        nt.links.new(etex.outputs['Color'], bsdf.inputs['Emission Color'])
        bsdf.inputs['Emission Strength'].default_value = emissive_strength
    elif emissive_color is not None and emissive_strength > 0.0:
        bsdf.inputs['Emission Color'].default_value = emissive_color
        bsdf.inputs['Emission Strength'].default_value = emissive_strength

    return mat


# ===========================================================================
# 1. BASEBALL GEAR ASSET (baseball_gear.glb): Pro_Bat & Pro_Baseball
# ===========================================================================
def baseball_seam_point(t):
    """Exact unit-sphere figure-8 baseball seam curve (p=0.70, q=0.30 -> |P(t)| == 1 identically!)."""
    p, q = 0.70, 0.30
    k = 2.0 * math.sqrt(p * q)
    x = p * math.cos(t) + q * math.cos(3.0 * t)
    y = p * math.sin(t) - q * math.sin(3.0 * t)
    z = k * math.sin(2.0 * t)
    return Vector((x, y, z))


def build_baseball_textures():
    """512x512 crisp white pebble-grain leather albedo + 128x128 normal with exact 108-stitch red seams."""
    W, H = 512, 512
    u = np.linspace(0.0, 1.0, W, endpoint=False)[None, :]
    v = np.linspace(0.0, 1.0, H, endpoint=False)[:, None]

    # Map equirectangular (u, v) -> 3D unit sphere point (matching Blender sphere UV!)
    phi = u * 2.0 * math.pi
    theta = (1.0 - v) * math.pi  # v=1 top (+Z), v=0 bottom (-Z)
    sx = np.sin(theta) * np.cos(phi)
    sy = np.sin(theta) * np.sin(phi)
    sz = np.cos(theta)

    # Fine pebbled cowhide leather grain
    pebble = value_noise_2d(H, W, 128, 128, seed=101)
    grain = fbm_2d(H, W, base_grid=16, octaves=3, seed=102)

    # Compute exact distance on sphere to the 3D baseball figure-8 seam + tangent phase for 108 V-stitches!
    n_curve = 324  # 3x108 samples for silky smooth distance & exact 108 chevron stitches
    ts = np.linspace(0.0, 2.0 * math.pi, n_curve, endpoint=False)
    p_c, q_c = 0.70, 0.30
    k_c = 2.0 * math.sqrt(p_c * q_c)
    cx = (p_c * np.cos(ts) + q_c * np.cos(3.0 * ts)).astype(np.float32)
    cy = (p_c * np.sin(ts) - q_c * np.sin(3.0 * ts)).astype(np.float32)
    cz = (k_c * np.sin(2.0 * ts)).astype(np.float32)

    # Chunked vectorized closest-point search (fast in numpy!)
    min_d2 = np.full((H, W), 10.0, dtype=np.float32)
    best_idx = np.zeros((H, W), dtype=np.int32)
    for idx in range(n_curve):
        d2 = (sx - cx[idx]) ** 2 + (sy - cy[idx]) ** 2 + (sz - cz[idx]) ** 2
        m = d2 < min_d2
        min_d2 = np.where(m, d2, min_d2)
        best_idx = np.where(m, idx, best_idx)

    dist = np.sqrt(min_d2)
    # Center seam groove + raised leather welt + 108 alternating crimson V-chevron stitches!
    seam_groove = np.exp(-((dist / 0.016) ** 2.2))
    seam_welt = np.exp(-(((dist - 0.022) / 0.016) ** 2.0))

    # Signed side & 108-stitch phase along curve
    t_best = (best_idx.astype(np.float32) / n_curve) * 108.0
    # Compute local chevron slant: stitches flare outward from the center groove
    stitch_phase = np.abs(((t_best + dist * 16.0) % 1.0) - 0.5) * 2.0
    stitch_mask = (dist < 0.046) & (dist > 0.008) & (stitch_phase < 0.44)
    # Central crimson thread line + V-stitch ribs
    red_stitch = np.clip(stitch_mask.astype(np.float32) * np.clip(1.0 - (dist / 0.048) ** 3, 0.0, 1.0) + 0.55 * seam_groove, 0.0, 1.0)

    c_leather = np.array([0.96, 0.94, 0.90], dtype=np.float32)
    c_shade   = np.array([0.85, 0.82, 0.77], dtype=np.float32)
    c_red     = np.array([0.82, 0.08, 0.09], dtype=np.float32)

    col = c_shade * (1.0 - 0.65 * grain[..., None]) + c_leather * (0.65 * grain[..., None])
    col *= (0.95 + 0.07 * pebble[..., None])
    # Subtle groove AO shadow along seam
    col *= (1.0 - 0.25 * seam_groove[..., None])
    col = col * (1.0 - red_stitch[..., None]) + c_red * red_stitch[..., None]

    albedo = np.ones((H, W, 4), dtype=np.float32)
    albedo[..., :3] = np.clip(col, 0.0, 1.0)

    hfield = (pebble * 0.22 + seam_welt * 0.55 + red_stitch * 0.85 - seam_groove * 0.45)[::4, ::4]
    normal = height_to_normal(hfield, strength=3.4)
    return (
        image_from_rgba("Baseball_Leather_Albedo", albedo, 'sRGB'),
        image_from_rgba("Baseball_Leather_Normal", normal, 'Non-Color'),
    )


def build_bat_grip_textures():
    """256x256 matte black quilted diamond-tape bat grip albedo + 128x128 normal."""
    W, H = 256, 256
    u = np.linspace(0.0, 1.0, W, endpoint=False)[None, :]
    v = np.linspace(0.0, 1.0, H, endpoint=False)[:, None]

    d1 = np.abs(((u * 12.0 + v * 16.0) % 1.0) - 0.5) * 2.0
    d2 = np.abs(((u * 12.0 - v * 16.0) % 1.0) - 0.5) * 2.0
    diamond = np.clip(1.0 - np.maximum(d1, d2) ** 1.6, 0.0, 1.0)
    # Spiral wrap overlap seam
    wrap = np.abs(((u * 2.0 + v * 10.0) % 1.0) - 0.5) * 2.0
    groove = np.clip((wrap - 0.85) / 0.15, 0.0, 1.0)

    lum = 0.07 + 0.07 * diamond - 0.04 * groove
    albedo = np.ones((H, W, 4), dtype=np.float32)
    albedo[..., 0] = np.clip(lum, 0.02, 0.20)
    albedo[..., 1] = np.clip(lum * 1.02, 0.02, 0.20)
    albedo[..., 2] = np.clip(lum * 1.08, 0.02, 0.22)

    normal = height_to_normal((diamond * 0.8 - groove * 0.9)[::2, ::2], strength=3.0)
    return (
        image_from_rgba("BatGrip_Albedo", albedo, 'sRGB'),
        image_from_rgba("BatGrip_Normal", normal, 'Non-Color'),
    )


def build_baseball_gear_asset():
    """
    Export baseball_gear.glb with 2 cleanly named top-level objects at (0,0,0):
      - Pro_Bat: origin at bottom grip knob (0,0,0), extends along Three.js +Y (Blender +Z) to 1.05, max r=0.042
      - Pro_Baseball: centered at (0,0,0), radius 0.11, 512x512 pebbled leather + real raised 3D crimson seams
    """
    clear_scene()
    col = ensure_collection("BaseballGear")

    grip_alb, grip_nrm = build_bat_grip_textures()
    ball_alb, ball_nrm = build_baseball_textures()

    mat_grip = make_pbr_material("Bat_DiamondGrip", albedo_img=grip_alb, normal_img=grip_nrm, normal_strength=0.9, roughness=0.78)
    mat_carbon = make_pbr_material("Bat_CarbonAsh", base_color=(0.11, 0.13, 0.18, 1.0), metallic=0.68, roughness=0.22, coat_weight=0.75, coat_roughness=0.08)
    mat_gold = make_pbr_material("Bat_GoldSweetSpot", base_color=(0.98, 0.78, 0.22, 1.0), metallic=0.94, roughness=0.16)
    mat_cyan = make_pbr_material("Bat_ElectricAccent", base_color=(0.06, 0.85, 0.98, 1.0), metallic=0.72, roughness=0.20, emissive_color=(0.06, 0.85, 0.98, 1.0), emissive_strength=0.45)

    # --- Pro_Bat (Blender +Z = Three.js +Y, length 0.00 -> 1.05, max barrel r = 0.042) ---
    bat_parts = []
    # 1) Gold knob medallion + sculpted ergonomic knob + taped grip (z = 0.00 .. 0.34)
    knob_cap = create_lathe_mesh("Bat_KnobCap", [(0.002, 0.000), (0.022, 0.000), (0.026, 0.007)], 20, col, mat=mat_gold, cap_bottom=True, cap_top=False)
    grip_prof = [
        (0.026, 0.007),
        (0.028, 0.018),
        (0.024, 0.028),
        (0.0155, 0.040),
        (0.0148, 0.140),
        (0.0155, 0.260),
        (0.0168, 0.340),
    ]
    bat_grip = create_lathe_mesh("Bat_Grip", grip_prof, 20, col, mat=mat_grip, cap_bottom=False, cap_top=False, uv_v_scale=2.2)

    # 2) Sleek electric cyan collar ring at top of grip tape (z = 0.340 .. 0.362)
    collar_prof = [(0.0170, 0.340), (0.0178, 0.345), (0.0182, 0.357), (0.0175, 0.362)]
    bat_collar = create_lathe_mesh("Bat_Collar", collar_prof, 20, col, mat=mat_cyan, cap_bottom=False, cap_top=False)

    # 3) Tapered metallic carbon-ash throat + main barrel + cupped pro end (z = 0.362 .. 1.050)
    barrel_prof = [
        (0.0175, 0.362),
        (0.0195, 0.440),
        (0.0245, 0.530),
        (0.0320, 0.620),
        (0.0385, 0.700),
        (0.0412, 0.780),
        (0.0420, 0.860),
        (0.0420, 0.950),
        (0.0412, 1.015),
        (0.0375, 1.042),
        (0.0320, 1.050),  # outer pro rim
        (0.0220, 1.036),  # authentic pro cupped end!
        (0.0020, 1.030),
    ]
    bat_barrel = create_lathe_mesh("Bat_Barrel", barrel_prof, 24, col, mat=mat_carbon, cap_bottom=False, cap_top=True)

    # 4) Gleaming Gold Sweet-Spot Rings & Pro Barrel Accent Stripes (slightly proud by +0.0007 so zero z-fighting)
    for idx, (z0, z1, r0, r1, m_ring) in enumerate([
        (0.715, 0.732, 0.0397, 0.0404, mat_gold),
        (0.742, 0.750, 0.0407, 0.0410, mat_cyan),
        (0.785, 0.895, 0.0425, 0.0428, mat_gold),  # Bold hero Gold Sweet-Spot Zone!
        (0.905, 0.914, 0.0427, 0.0427, mat_cyan),
        (0.924, 0.942, 0.0427, 0.0426, mat_gold),
    ]):
        ring_p = [(r0, z0), (r0 + 0.0008, z0 + 0.002), (r1 + 0.0008, z1 - 0.002), (r1, z1)]
        bat_parts.append(create_lathe_mesh(f"Bat_Ring_{idx}", ring_p, 24, col, mat=m_ring, cap_bottom=False, cap_top=False))

    # Crisp gold accent diamond bands along the barrel
    join_objects([knob_cap, bat_grip, bat_collar, bat_barrel] + bat_parts, "Pro_Bat", col)

    # --- Pro_Baseball (centered (0,0,0), radius 0.11, 512x512 pebbled leather + sculpted 3D red seam!) ---
    mat_leather = make_pbr_material(
        "Baseball_Leather",
        albedo_img=ball_alb,
        normal_img=ball_nrm,
        normal_strength=1.0,
        roughness=0.42,
        coat_weight=0.18,
    )
    mat_seam = make_pbr_material("Baseball_RedSeam", base_color=(0.82, 0.06, 0.08, 1.0), roughness=0.52)

    R_ball = 0.11
    ball_core = create_ellipsoid("Ball_Core", (0.0, 0.0, 0.0), (R_ball, R_ball, R_ball), 24, 16, col, mat=mat_leather)

    # Sculpted 3D raised figure-8 crimson seam cord right on surface (r = 0.1108) for unmistakable spin silhouette!
    n_seam_pts = 96
    seam_pts = [baseball_seam_point(2.0 * math.pi * k / n_seam_pts) * (R_ball + 0.0008) for k in range(n_seam_pts)]
    seam_rads = [0.0026 + 0.0008 * (k % 2) for k in range(n_seam_pts)]
    ball_seam = create_tube("Ball_SeamCord", seam_pts, seam_rads, 4, col, mat=mat_seam, closed=True)

    join_objects([ball_core, ball_seam], "Pro_Baseball", col)

    out_path = os.path.join(ASSETS_DIR, "baseball_gear.glb")
    export_glb(out_path)
    return inspect_exported_scene("baseball_gear.glb", out_path)


# ===========================================================================
# 2. ARTICULATED PRO PITCHER ASSET (pitcher.glb)
# ===========================================================================
def build_pitcher_jersey_texture():
    """256x256 pro white/navy pinstripe jersey texture with crimson collar & gold 'ACE 18' chest mark."""
    W, H = 256, 256
    u = np.linspace(0.0, 1.0, W, endpoint=False)[None, :]
    v = np.linspace(0.0, 1.0, H, endpoint=False)[:, None]

    # Crisp baseball white fabric + vertical navy pinstripes
    weave = value_noise_2d(H, W, 64, 64, seed=201)
    c_white = np.array([0.95, 0.96, 0.98], dtype=np.float32)
    c_navy  = np.array([0.07, 0.13, 0.28], dtype=np.float32)
    c_red   = np.array([0.84, 0.11, 0.16], dtype=np.float32)
    c_gold  = np.array([0.96, 0.78, 0.22], dtype=np.float32)

    pinstripe = ((u * 28.0) % 1.0 < 0.12).astype(np.float32)
    col = c_white * (1.0 - 0.85 * pinstripe[..., None]) + c_navy * (0.85 * pinstripe[..., None])
    col = col * (0.96 + 0.06 * weave[..., None])

    # Bold crimson athletic chest stripe & collar trim
    chest_band = ((v > 0.56) & (v < 0.70)).astype(np.float32)
    col = col * (1.0 - 0.92 * chest_band[..., None]) + c_navy * (0.92 * chest_band[..., None])
    trim = ((np.abs(v - 0.56) < 0.015) | (np.abs(v - 0.70) < 0.015) | (v > 0.90)).astype(np.float32)
    col = col * (1.0 - trim[..., None]) + c_red * trim[..., None]

    img = np.ones((H, W, 4), dtype=np.float32)
    img[..., :3] = np.clip(col, 0.0, 1.0)
    # Draw crisp chest jersey number on front (-Y corresponds to u=0.75 in standard lathe)
    draw_text(img, "ACE 18", cx=W * 0.75, cy=H * 0.63, scale=2, color_rgb=c_gold)
    draw_text(img, "18", cx=W * 0.25, cy=H * 0.63, scale=3, color_rgb=c_gold)
    return image_from_rgba("PitcherJersey_Albedo", img, 'sRGB')


def build_pitcher_asset():
    """
    Export pitcher.glb:
    - Anime-80% stylized articulated pro baseball pitcher (height ~1.85m, feet at y=0, facing Three.js +Z = Blender -Y!)
    - Exact named articulated objects & Three.js pivot coordinates:
      * Pitcher_Body  at (0, 0, 0)
      * Pitcher_ArmR  pivoted at Three.js (-0.26, 1.42, 0) -> Blender (-0.26, 0.0, 1.42)
      * Pitcher_ArmL  pivoted at Three.js (+0.26, 1.42, 0) -> Blender (+0.26, 0.0, 1.42) + sculpted leather glove!
      * Pitcher_LegL  pivoted at Three.js (+0.12, 0.92, 0) -> Blender (+0.12, 0.0, 0.92)
      * Pitcher_LegR  pivoted at Three.js (-0.12, 0.92, 0) -> Blender (-0.12, 0.0, 0.92)
    """
    clear_scene()
    col = ensure_collection("Pitcher")

    jersey_alb = build_pitcher_jersey_texture()

    mat_jersey = make_pbr_material("Pitcher_Jersey", albedo_img=jersey_alb, roughness=0.58)
    mat_pants  = make_pbr_material("Pitcher_Pants", base_color=(0.94, 0.95, 0.97, 1.0), roughness=0.60)
    mat_navy   = make_pbr_material("Pitcher_Navy", base_color=(0.06, 0.12, 0.26, 1.0), roughness=0.45)
    mat_crimson = make_pbr_material("Pitcher_Crimson", base_color=(0.82, 0.10, 0.15, 1.0), roughness=0.42)
    mat_gold   = make_pbr_material("Pitcher_Gold", base_color=(0.95, 0.76, 0.22, 1.0), metallic=0.88, roughness=0.22)
    mat_skin   = make_pbr_material("Pitcher_Skin", base_color=(0.93, 0.76, 0.62, 1.0), roughness=0.52)
    mat_visor  = make_pbr_material("Pitcher_VisorGlass", base_color=(0.04, 0.08, 0.14, 1.0), metallic=0.85, roughness=0.10, coat_weight=0.9, emissive_color=(0.05, 0.65, 0.95, 1.0), emissive_strength=0.25)
    mat_glove  = make_pbr_material("Pitcher_LeatherGlove", base_color=(0.64, 0.30, 0.11, 1.0), roughness=0.48, coat_weight=0.15)
    mat_cleat  = make_pbr_material("Pitcher_Cleat", base_color=(0.08, 0.09, 0.12, 1.0), roughness=0.36, coat_weight=0.25)

    # =========================================================================
    # 1. Pitcher_Body (Origin 0,0,0 -> torso, athletic hips, crimson belt, head, cap, visor)
    # =========================================================================
    body_parts = []
    # Athletic tapered torso (Blender z = 0.92 waist -> 1.50 broad pro shoulders)
    torso_prof = [
        (0.01, 0.88),
        (0.18, 0.90),  # hips
        (0.165, 1.02), # waist
        (0.185, 1.18), # ribcage
        (0.235, 1.38), # athletic chest
        (0.240, 1.46), # shoulders
        (0.155, 1.51), # collarbone
        (0.075, 1.53), # collar
    ]
    torso = create_lathe_mesh("P_Torso", torso_prof, 14, col, mat=mat_jersey)
    # Flatten torso slightly front-to-back (Y axis) for authentic human athletic silhouette!
    for v in torso.data.vertices:
        v.co.y *= 0.68
    torso.data.update()
    body_parts.append(torso)

    # Crimson athletic belt + silver/gold buckle at waist (z = 0.96 .. 1.02)
    belt_prof = [(0.172, 0.96), (0.178, 0.965), (0.178, 1.015), (0.172, 1.02)]
    belt = create_lathe_mesh("P_Belt", belt_prof, 14, col, mat=mat_crimson, cap_bottom=False, cap_top=False)
    for v in belt.data.vertices:
        v.co.y *= 0.70
    belt.data.update()
    body_parts.append(belt)
    body_parts.append(create_box("P_Buckle", (0.075, 0.022, 0.062), (0.0, -0.125, 0.99), col, mat=mat_gold))

    # Pelvis / baseball pants hip block (z = 0.85 .. 0.97)
    body_parts.append(create_ellipsoid("P_Pelvis", (0.0, 0.0, 0.92), (0.185, 0.125, 0.105), 12, 8, col, mat=mat_pants))

    # Crimson undershirt collar + athletic neck
    body_parts.append(create_lathe_mesh("P_Collar", [(0.078, 1.49), (0.082, 1.54), (0.064, 1.56)], 10, col, mat=mat_crimson))
    body_parts.append(create_lathe_mesh("P_Neck", [(0.060, 1.53), (0.056, 1.62)], 10, col, mat=mat_skin))

    # Sculpted anime-80% athletic head (z = 1.60 .. 1.84, facing -Y!)
    body_parts.append(create_ellipsoid("P_Head", (0.0, -0.008, 1.71), (0.105, 0.118, 0.125), 12, 10, col, mat=mat_skin))
    body_parts.append(create_ellipsoid("P_Chin", (0.0, -0.055, 1.625), (0.058, 0.068, 0.048), 8, 6, col, mat=mat_skin))
    body_parts.append(create_ellipsoid("P_Nose", (0.0, -0.122, 1.695), (0.014, 0.022, 0.024), 6, 5, col, mat=mat_skin))
    for sx in (-1.0, 1.0):
        body_parts.append(create_ellipsoid(f"P_Ear_{sx}", (sx * 0.105, 0.005, 1.70), (0.018, 0.024, 0.036), 6, 5, col, mat=mat_skin))

    # Sleek wrap-around Pro Sports Sunglasses / Visor (facing -Y!)
    bm_vis = bmesh.new()
    n_va = 8
    vis_rings = []
    for z_v in (1.700, 1.744):
        ring = []
        for k in range(n_va + 1):
            ang = math.radians(-155 + k * (130.0 / n_va))
            r_v = 0.118 if z_v > 1.72 else 0.122
            ring.append(bm_vis.verts.new((r_v * math.cos(ang), r_v * math.sin(ang) - 0.008, z_v)))
        vis_rings.append(ring)
    for k in range(n_va):
        bm_vis.faces.new((vis_rings[0][k], vis_rings[0][k + 1], vis_rings[1][k + 1], vis_rings[1][k]))
    vis_obj = mesh_from_bm("P_Visor", bm_vis, col, mat=mat_visor, smooth=True)
    sol_v = vis_obj.modifiers.new("Solidify", 'SOLIDIFY')
    sol_v.thickness = 0.012
    bpy.context.view_layer.objects.active = vis_obj
    vis_obj.select_set(True)
    bpy.ops.object.modifier_apply(modifier=sol_v.name)
    vis_obj.select_set(False)
    set_smooth(vis_obj)
    body_parts.append(vis_obj)

    # Peaked Pro Baseball Cap (navy crown + gold front emblem + curved crimson-edged brim pointing -Y!)
    cap_prof = [
        (0.114, 1.742),
        (0.118, 1.768),
        (0.110, 1.812),
        (0.078, 1.842),
        (0.028, 1.854),
        (0.004, 1.856),
    ]
    cap_crown = create_lathe_mesh("P_CapCrown", cap_prof, 12, col, mat=mat_navy)
    for v in cap_crown.data.vertices:
        v.co.y = (v.co.y * 1.08) - 0.005
    cap_crown.data.update()
    body_parts.append(cap_crown)
    body_parts.append(create_ellipsoid("P_CapBtn", (0.0, -0.005, 1.858), (0.016, 0.016, 0.010), 6, 5, col, mat=mat_crimson))
    body_parts.append(create_box("P_CapLogo", (0.042, 0.012, 0.042), (0.0, -0.125, 1.792), col, mat=mat_gold))

    # Curved Peaked Baseball Cap Brim extending forward along -Y (Three.js +Z)!
    bm_brim = bmesh.new()
    n_bx, n_by = 6, 3
    b_grid = []
    for iy in range(n_by + 1):
        t = iy / n_by  # 0 at forehead -> 1 at front tip of brim
        row = []
        for ix in range(n_bx + 1):
            s = (ix / n_bx) * 2.0 - 1.0  # -1..+1 left-right
            w_b = 0.112 * (1.0 - 0.34 * (t ** 1.8))
            bx = s * w_b
            by = -0.105 - t * 0.125 * (1.0 - 0.25 * s * s)
            # Authentic curved sports cap visor arch!
            bz = 1.748 - 0.022 * t - 0.020 * (s * s) * (0.4 + 0.6 * t)
            row.append(bm_brim.verts.new((bx, by, bz)))
        b_grid.append(row)
    for iy in range(n_by):
        for ix in range(n_bx):
            bm_brim.faces.new((b_grid[iy][ix], b_grid[iy][ix + 1], b_grid[iy + 1][ix + 1], b_grid[iy + 1][ix]))
    brim_obj = mesh_from_bm("P_CapBrim", bm_brim, col, mat=mat_crimson, smooth=True)
    sol_b = brim_obj.modifiers.new("Solidify", 'SOLIDIFY')
    sol_b.thickness = 0.011
    bpy.context.view_layer.objects.active = brim_obj
    brim_obj.select_set(True)
    bpy.ops.object.modifier_apply(modifier=sol_b.name)
    brim_obj.select_set(False)
    set_smooth(brim_obj)
    body_parts.append(brim_obj)

    join_objects(body_parts, "Pitcher_Body", col, keep_location=(0.0, 0.0, 0.0))

    # =========================================================================
    # 2. Pitcher_ArmR — Right Throwing Arm pivoted at Three.js (-0.26, 1.42, 0) = Blender (-0.26, 0.0, 1.42)
    # =========================================================================
    piv_r = t2b(-0.26, 1.42, 0.0)
    arm_r_parts = [
        create_ellipsoid("ArmR_Shld", piv_r, (0.074, 0.072, 0.078), 10, 8, col, mat=mat_jersey),
        create_tube("ArmR_Sleeve", [piv_r, piv_r + Vector((-0.03, -0.02, -0.22))], [0.068, 0.056], 9, col, mat=mat_jersey),
        create_tube(
            "ArmR_Forearm",
            [piv_r + Vector((-0.03, -0.02, -0.21)), piv_r + Vector((-0.04, -0.05, -0.34)), piv_r + Vector((-0.02, -0.10, -0.54))],
            [0.048, 0.045, 0.034],
            8, col, mat=mat_crimson
        ),
        create_ellipsoid("ArmR_Hand", piv_r + Vector((-0.015, -0.115, -0.59)), (0.038, 0.046, 0.055), 8, 6, col, mat=mat_skin),
    ]
    join_objects(arm_r_parts, "Pitcher_ArmR", col, keep_location=piv_r)

    piv_l = t2b(0.26, 1.42, 0.0)
    glove_c = piv_l + Vector((0.02, -0.14, -0.60))
    arm_l_parts = [
        create_ellipsoid("ArmL_Shld", piv_l, (0.074, 0.072, 0.078), 10, 8, col, mat=mat_jersey),
        create_tube("ArmL_Sleeve", [piv_l, piv_l + Vector((0.03, -0.02, -0.22))], [0.068, 0.056], 9, col, mat=mat_jersey),
        create_tube(
            "ArmL_Forearm",
            [piv_l + Vector((0.03, -0.02, -0.21)), piv_l + Vector((0.04, -0.06, -0.35)), piv_l + Vector((0.02, -0.11, -0.53))],
            [0.048, 0.045, 0.036],
            8, col, mat=mat_crimson
        ),
        create_ellipsoid("Glove_Palm", glove_c, (0.085, 0.062, 0.095), 10, 8, col, mat=mat_glove, rot_euler=(0.25, 0.0, -0.35)),
        create_ellipsoid("Glove_Thumb", glove_c + Vector((-0.075, -0.035, -0.02)), (0.036, 0.032, 0.078), 8, 6, col, mat=mat_glove, rot_euler=(0.35, -0.35, 0.0)),
        create_ellipsoid("Glove_Fingers", glove_c + Vector((0.028, -0.038, -0.075)), (0.074, 0.036, 0.075), 10, 6, col, mat=mat_glove, rot_euler=(0.40, 0.15, -0.2)),
        create_box("Glove_Web", (0.055, 0.022, 0.065), glove_c + Vector((-0.025, -0.052, -0.065)), col, mat=mat_crimson),
    ]
    join_objects(arm_l_parts, "Pitcher_ArmL", col, keep_location=piv_l)

    def build_leg(leg_name, hip_tx):
        piv = t2b(hip_tx, 0.92, 0.0)
        parts = [
            create_ellipsoid(f"{leg_name}_Hip", piv, (0.088, 0.088, 0.088), 10, 8, col, mat=mat_pants),
            create_tube(
                f"{leg_name}_Thigh",
                [piv, piv + Vector((0.0, -0.015, -0.24)), piv + Vector((0.0, -0.01, -0.46))],
                [0.086, 0.076, 0.064],
                9, col, mat=mat_pants
            ),
            create_tube(
                f"{leg_name}_Sock",
                [piv + Vector((0.0, -0.01, -0.45)), piv + Vector((0.0, 0.01, -0.64)), piv + Vector((0.0, 0.0, -0.82))],
                [0.062, 0.058, 0.044],
                9, col, mat=mat_navy
            ),
            create_tube(
                f"{leg_name}_Stripe",
                [piv + Vector((0.0, -0.002, -0.50)), piv + Vector((0.0, 0.006, -0.56))],
                [0.064, 0.062],
                9, col, mat=mat_crimson
            ),
            create_ellipsoid(f"{leg_name}_Shoe", piv + Vector((0.0, -0.045, -0.865)), (0.056, 0.125, 0.055), 10, 6, col, mat=mat_cleat),
            create_box(f"{leg_name}_Sole", (0.105, 0.235, 0.022), piv + Vector((0.0, -0.045, -0.909)), col, mat=mat_crimson),
        ]
        join_objects(parts, leg_name, col, keep_location=piv)

    build_leg("Pitcher_LegL", +0.12)
    build_leg("Pitcher_LegR", -0.12)

    out_path = os.path.join(ASSETS_DIR, "pitcher.glb")
    export_glb(out_path)
    return inspect_exported_scene("pitcher.glb", out_path)


# ===========================================================================
# 3. PRO NIGHT-GAME STADIUM ASSET (stadium.glb)
# ===========================================================================
def build_field_grass_texture():
    """512x512 lush mowed-stripe emerald baseball field grass albedo."""
    W, H = 512, 512
    u = np.linspace(0.0, 1.0, W, endpoint=False)[None, :]
    v = np.linspace(0.0, 1.0, H, endpoint=False)[:, None]

    # Authentic pro ballpark alternating mowed turf bands + subtle checkerboard cross-cut
    s1 = (np.sin(u * 2.0 * math.pi * 12.0) > 0.0).astype(np.float32)
    s2 = (np.sin(v * 2.0 * math.pi * 12.0) > 0.0).astype(np.float32)
    stripe = 0.65 * s1 + 0.35 * (s1 * s2 + (1.0 - s1) * (1.0 - s2))

    grain = fbm_2d(H, W, base_grid=16, octaves=3, seed=301)

    c_dark   = np.array([0.08, 0.34, 0.13], dtype=np.float32)  # deep lush night-game emerald
    c_bright = np.array([0.16, 0.50, 0.18], dtype=np.float32)  # crisp sunlit/floodlit turf stripe

    col = c_dark * (1.0 - stripe[..., None]) + c_bright * stripe[..., None]
    col *= (0.90 + 0.18 * grain[..., None])

    img = np.ones((H, W, 4), dtype=np.float32)
    img[..., :3] = np.clip(col, 0.0, 1.0)
    return image_from_rgba("FieldGrass_Albedo", img, 'sRGB')


def build_outfield_wall_texture():
    """256x128 repeating navy padded outfield wall texture with yellow HR line."""
    W, H = 256, 128
    u = np.linspace(0.0, 1.0, W, endpoint=False)[None, :]
    v = np.linspace(0.0, 1.0, H, endpoint=False)[:, None]

    c_navy  = np.array([0.05, 0.13, 0.30], dtype=np.float32)
    c_seam  = np.array([0.02, 0.06, 0.16], dtype=np.float32)
    c_yel   = np.array([0.99, 0.86, 0.08], dtype=np.float32)
    c_cyan  = np.array([0.08, 0.72, 0.92], dtype=np.float32)

    img = np.ones((H, W, 4), dtype=np.float32)
    img[..., :3] = c_navy

    seam = ((u * 8.0) % 1.0 < 0.06).astype(np.float32)
    img[..., :3] = img[..., :3] * (1.0 - 0.65 * seam[..., None]) + c_seam * (0.65 * seam[..., None])
    band = ((v > 0.20) & (v < 0.28)).astype(np.float32)
    img[..., :3] = img[..., :3] * (1.0 - 0.50 * band[..., None]) + c_cyan * (0.50 * band[..., None])
    hr_line = (v > 0.86).astype(np.float32)
    img[..., :3] = img[..., :3] * (1.0 - hr_line[..., None]) + c_yel * hr_line[..., None]
    return image_from_rgba("OutfieldWall_Albedo", img, 'sRGB')


def build_distance_marker_texture():
    """256x64 crisp non-stretched 100M | 122M | 100M painted outfield distance plaques atlas."""
    W, H = 256, 64
    img = np.ones((H, W, 4), dtype=np.float32)
    img[..., :3] = (0.05, 0.13, 0.30)
    # Left half: "100M", Right half: "122M"
    draw_text(img, "100M", cx=W * 0.25, cy=H * 0.50, scale=4, color_rgb=(1.0, 0.90, 0.14))
    draw_text(img, "122M", cx=W * 0.75, cy=H * 0.50, scale=4, color_rgb=(1.0, 0.90, 0.14))
    return image_from_rgba("WallMarkers_Albedo", img, 'sRGB')


def build_crowd_stands_texture():
    """512x256 colorful night-game stadium grandstand seating bowl texture."""
    W, H = 512, 256
    u = np.linspace(0.0, 1.0, W, endpoint=False)[None, :]
    v = np.linspace(0.0, 1.0, H, endpoint=False)[:, None]

    # 16 tiered seating rows + crisp concrete walkway aisles
    rows = 16
    row_i = np.floor(v * rows).astype(np.int32)
    fv = (v * rows) % 1.0
    col_i = np.floor(u * 96).astype(np.int32)

    rng = np.random.default_rng(321)
    palette = np.array([
        [0.10, 0.18, 0.38],  # dark navy seat/jersey
        [0.88, 0.18, 0.22],  # crimson fan jersey
        [0.95, 0.82, 0.20],  # gold cheer towel
        [0.92, 0.94, 0.98],  # white home jersey
        [0.14, 0.65, 0.92],  # electric cyan jersey
        [0.18, 0.24, 0.36],  # slate jacket
    ], dtype=np.float32)
    seat_pick = rng.integers(0, len(palette), size=(rows, 96))
    crowd_col = palette[seat_pick[row_i, col_i]]

    # Darken step shadow between rows
    step_shade = 0.45 + 0.55 * np.clip(fv / 0.32, 0.0, 1.0)
    col = crowd_col * step_shade[..., None]

    # Concrete stair aisles every 1/8 width
    aisle = (((u * 8.0) % 1.0) < 0.055).astype(np.float32)
    c_aisle = np.array([0.24, 0.27, 0.34], dtype=np.float32)
    col = col * (1.0 - aisle[..., None]) + c_aisle * aisle[..., None]

    # Bright smartphone / camera flashes scattered in the night crowd!
    flashes = (rng.random((rows, 96)) > 0.965).astype(np.float32)[row_i, col_i] * (fv > 0.45)
    col = np.clip(col + flashes[..., None] * 0.75, 0.0, 1.0)

    img = np.ones((H, W, 4), dtype=np.float32)
    img[..., :3] = col
    return image_from_rgba("StadiumCrowd_Albedo", img, 'sRGB')


def build_scoreboard_led_texture():
    """512x256 glowing pro night-game Giant Center-Field LED Scoreboard texture."""
    W, H = 512, 256
    img = np.ones((H, W, 4), dtype=np.float32)

    # Deep midnight LED matrix backdrop
    img[..., 0] = 0.03
    img[..., 1] = 0.05
    img[..., 2] = 0.12

    # Subtle scanline LED grid
    img[::4, :, :3] *= 0.72

    cyan = np.array([0.08, 0.92, 1.00], dtype=np.float32)
    gold = np.array([1.00, 0.80, 0.12], dtype=np.float32)
    red  = np.array([1.00, 0.18, 0.26], dtype=np.float32)
    white = np.array([0.96, 0.98, 1.00], dtype=np.float32)

    # Electric cyan/gold outer LED bezel border
    img[6:14, 6:W - 6, :3] = cyan
    img[H - 14:H - 6, 6:W - 6, :3] = cyan
    img[6:H - 6, 6:14, :3] = cyan
    img[6:H - 6, W - 14:W - 6, :3] = cyan

    # Top glowing crimson header bar
    img[H - 72:H - 18, 18:W - 18, :3] = (0.48, 0.06, 0.12)
    img[H - 74:H - 70, 18:W - 18, :3] = gold
    draw_text(img, "HOMERUN DERBY 3D", cx=W * 0.5, cy=H - 45, scale=4, color_rgb=gold)

    # Center bullseye target graphic & massive LED readout
    draw_text(img, "TARGET 122M", cx=W * 0.5, cy=136, scale=5, color_rgb=cyan)
    draw_text(img, "SMASH THE BOARD!!", cx=W * 0.5, cy=86, scale=3, color_rgb=white)

    # Bottom glowing stadium telemetry LED strips (R / H / HR / MAX)
    img[22:60, 24:W - 24, :3] = (0.06, 0.12, 0.24)
    img[58:62, 24:W - 24, :3] = red
    draw_text(img, "SPEED 165   HR 99   MAX 210M", cx=W * 0.5, cy=41, scale=2, color_rgb=gold)

    return image_from_rgba("ScoreboardLED_Albedo", img, 'sRGB')


def build_billboard_texture(name, bg_rgb, accent_rgb, line1, line2):
    """256x128 vibrant glowing outfield sponsor billboard texture."""
    W, H = 256, 128
    img = np.ones((H, W, 4), dtype=np.float32)
    img[..., :3] = np.array(bg_rgb, dtype=np.float32)
    acc = np.array(accent_rgb, dtype=np.float32)
    # Diagonal dynamic sports stripe
    yy, xx = np.mgrid[0:H, 0:W]
    diag = ((xx + yy * 1.4) % 90) < 18
    img[diag, :3] = img[diag, :3] * 0.65 + acc * 0.35
    # Bright neon frame border
    img[4:10, 4:W - 4, :3] = acc
    img[H - 10:H - 4, 4:W - 4, :3] = acc
    img[4:H - 4, 4:10, :3] = acc
    img[4:H - 4, W - 10:W - 4, :3] = acc
    draw_text(img, line1, cx=W * 0.5, cy=H * 0.65, scale=4, color_rgb=(1.0, 0.98, 0.92))
    draw_text(img, line2, cx=W * 0.5, cy=H * 0.28, scale=2, color_rgb=accent_rgb)
    return image_from_rgba(name, img, 'sRGB')


def build_curved_wall_band(name, r_in, r_out, y_bot, y_top, ang_start_deg, ang_end_deg, segs, col, mat, z_center=0.0, u_rep=1.0):
    """Build a curved arc wall/stand band centered at Three.js (0, 0, z_center) sweeping toward -Z."""
    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.verify()
    pts_in_b, pts_in_t = [], []
    pts_out_b, pts_out_t = [], []
    for i in range(segs + 1):
        t = i / segs
        ang = math.radians(ang_start_deg + (ang_end_deg - ang_start_deg) * t)
        sa, ca = math.sin(ang), math.cos(ang)
        pts_in_b.append(bm.verts.new(t2b(r_in * sa, y_bot, z_center - r_in * ca)))
        pts_in_t.append(bm.verts.new(t2b(r_in * sa, y_top, z_center - r_in * ca)))
        pts_out_b.append(bm.verts.new(t2b(r_out * sa, y_bot, z_center - r_out * ca)))
        pts_out_t.append(bm.verts.new(t2b(r_out * sa, y_top, z_center - r_out * ca)))

    for i in range(segs):
        u0, u1 = (i / segs) * u_rep, ((i + 1) / segs) * u_rep
        f_in = bm.faces.new((pts_in_b[i], pts_in_b[i + 1], pts_in_t[i + 1], pts_in_t[i]))
        f_in.loops[0][uv_l].uv = (u0, 0.0)
        f_in.loops[1][uv_l].uv = (u1, 0.0)
        f_in.loops[2][uv_l].uv = (u1, 1.0)
        f_in.loops[3][uv_l].uv = (u0, 1.0)
        f_top = bm.faces.new((pts_in_t[i], pts_in_t[i + 1], pts_out_t[i + 1], pts_out_t[i]))
        for lp in f_top.loops:
            lp[uv_l].uv = (u0, 0.95)
        f_out = bm.faces.new((pts_out_b[i + 1], pts_out_b[i], pts_out_t[i], pts_out_t[i + 1]))
        for lp in f_out.loops:
            lp[uv_l].uv = (u0, 0.5)

    return mesh_from_bm(name, bm, col, mat=mat, smooth=True)


def build_stadium_asset():
    """
    Build stadium.glb:
    - Origin (0,0,0) = Home Plate center (y=0 ground, -Z toward center field)
    - Home plate, chalk batter's boxes, clay dirt home circle (r=3.2), basepaths & bases
    - Pitcher's mound at z=-18.44, top height y=0.28 + white pitching rubber
    - Mowed-stripe emerald baseball field (z=+8 to -96, width ~110m)
    - Curved navy padded outfield wall (z=-95, h=3.8m) + yellow HR top rail + 100M/122M/100M markers + yellow foul poles
    - Curved multi-tier grandstand seating bowls + glowing deck ribbon LEDs
    - 4 towering floodlight pylons with glowing emissive lamp banks
    - Massive center-field LED scoreboard (`Scoreboard_Target` at z=-110, x=0, y=8..24, w=30)
    - 2 giant glowing sponsor billboards (`Billboard_Left` at x=-32, z=-106; `Billboard_Right` at x=+32, z=-106)
    - Lit neon Night Ferris Wheel behind right-center (x=+48, z=-138)
    """
    clear_scene()
    col = ensure_collection("Stadium")

    grass_alb = build_field_grass_texture()
    wall_alb  = build_outfield_wall_texture()
    mark_alb  = build_distance_marker_texture()
    crowd_alb = build_crowd_stands_texture()
    sb_alb    = build_scoreboard_led_texture()
    bbl_alb   = build_billboard_texture("BillboardL_Alb", (0.04, 0.14, 0.34), (0.08, 0.92, 1.00), "TURBO MAX", "190KM/H NITRO")
    bbr_alb   = build_billboard_texture("BillboardR_Alb", (0.34, 0.05, 0.10), (1.00, 0.78, 0.14), "BLAZE BAT", "GOD BARREL")

    mat_grass     = make_pbr_material("Std_Grass", albedo_img=grass_alb, roughness=0.82)
    mat_dirt      = make_pbr_material("Std_ClayDirt", base_color=(0.56, 0.36, 0.22, 1.0), roughness=0.90)
    mat_chalk     = make_pbr_material("Std_ChalkWhite", base_color=(0.98, 0.98, 0.98, 1.0), roughness=0.70, emissive_color=(0.95, 0.96, 1.0, 1.0), emissive_strength=0.15)
    mat_wall      = make_pbr_material("Std_OutfieldWall", albedo_img=wall_alb, roughness=0.52)
    mat_marker    = make_pbr_material("Std_WallMarkers", albedo_img=mark_alb, emissive_img=mark_alb, emissive_strength=0.55, roughness=0.40)
    mat_beye      = make_pbr_material("Std_BattersEye", base_color=(0.03, 0.11, 0.08, 1.0), roughness=0.85)
    mat_hr_yellow = make_pbr_material("Std_HRYellow", base_color=(1.0, 0.86, 0.06, 1.0), roughness=0.32, emissive_color=(1.0, 0.86, 0.06, 1.0), emissive_strength=0.45)
    mat_crowd     = make_pbr_material("Std_Crowd", albedo_img=crowd_alb, roughness=0.78, emissive_img=crowd_alb, emissive_strength=0.22)
    mat_concrete  = make_pbr_material("Std_Concrete", base_color=(0.16, 0.19, 0.26, 1.0), roughness=0.72)
    mat_steel     = make_pbr_material("Std_DarkSteel", base_color=(0.09, 0.11, 0.16, 1.0), metallic=0.75, roughness=0.38)
    mat_led_cyan  = make_pbr_material("Std_CyanGlow", base_color=(0.10, 0.92, 1.0, 1.0), emissive_color=(0.10, 0.92, 1.0, 1.0), emissive_strength=2.2, roughness=0.2)
    mat_led_gold  = make_pbr_material("Std_GoldGlow", base_color=(1.0, 0.80, 0.15, 1.0), emissive_color=(1.0, 0.80, 0.15, 1.0), emissive_strength=2.2, roughness=0.2)
    mat_led_pink  = make_pbr_material("Std_PinkGlow", base_color=(1.0, 0.18, 0.56, 1.0), emissive_color=(1.0, 0.18, 0.56, 1.0), emissive_strength=2.4, roughness=0.2)
    mat_flood     = make_pbr_material("Std_FloodLamp", base_color=(1.0, 0.98, 0.92, 1.0), emissive_color=(1.0, 0.97, 0.90, 1.0), emissive_strength=4.5, roughness=0.1)
    mat_sb_face   = make_pbr_material("Std_ScoreboardLED", albedo_img=sb_alb, emissive_img=sb_alb, emissive_strength=1.55, roughness=0.22)
    mat_bbl_face  = make_pbr_material("Std_BillboardL", albedo_img=bbl_alb, emissive_img=bbl_alb, emissive_strength=1.35, roughness=0.25)
    mat_bbr_face  = make_pbr_material("Std_BillboardR", albedo_img=bbr_alb, emissive_img=bbr_alb, emissive_strength=1.35, roughness=0.25)

    field_parts = []

    # -------------------------------------------------------------------------
    # 1. Lush Mowed-Stripe Emerald Field Plane (Three.js z = +10 .. -97, x = -72 .. +72)
    # -------------------------------------------------------------------------
    bm_g = bmesh.new()
    uv_g = bm_g.loops.layers.uv.verify()
    # Ground disk/fan spanning whole stadium footprint cleanly
    v0 = bm_g.verts.new(t2b(-76.0, 0.0,  14.0))
    v1 = bm_g.verts.new(t2b( 76.0, 0.0,  14.0))
    v2 = bm_g.verts.new(t2b( 76.0, 0.0, -102.0))
    v3 = bm_g.verts.new(t2b(-76.0, 0.0, -102.0))
    fg = bm_g.faces.new((v0, v1, v2, v3))
    fg.loops[0][uv_g].uv = (0.0, 0.0)
    fg.loops[1][uv_g].uv = (2.8, 0.0)
    fg.loops[2][uv_g].uv = (2.8, 2.2)
    fg.loops[3][uv_g].uv = (0.0, 2.2)
    field_parts.append(mesh_from_bm("Field_Turf", bm_g, col, mat=mat_grass, smooth=False, recalc_normals=False))

    # Warning track clay dirt arc inside outfield wall (r = 90..96.5)
    bm_wt = bmesh.new()
    uv_wt = bm_wt.loops.layers.uv.verify()
    n_wt = 28
    wt_in, wt_out = [], []
    for i in range(n_wt + 1):
        ang = math.radians(-52.0 + 104.0 * (i / n_wt))
        sa, ca = math.sin(ang), math.cos(ang)
        wt_in.append(bm_wt.verts.new(t2b(89.5 * sa, 0.015, -89.5 * ca)))
        wt_out.append(bm_wt.verts.new(t2b(96.5 * sa, 0.015, -96.5 * ca)))
    for i in range(n_wt):
        f = bm_wt.faces.new((wt_in[i], wt_in[i + 1], wt_out[i + 1], wt_out[i]))
        for lp in f.loops:
            lp[uv_wt].uv = (i / n_wt, 0.5)
    field_parts.append(mesh_from_bm("Field_WarningTrack", bm_wt, col, mat=mat_dirt, smooth=False, recalc_normals=False))

    # Infield clay dirt diamond arc + home dirt circle (r=3.2) + raised pitcher's mound (z=-18.44, y=0.28)
    # Home plate dirt circle (r = 3.2m at y = 0.012)
    field_parts.append(create_lathe_mesh("Dirt_HomeCircle", [(0.01, 0.012), (3.20, 0.012), (3.25, 0.000)], 24, col, mat=mat_dirt))

    # Infield curved dirt cutout arc behind 1B/2B/3B (centered around mound z=-18.44, r=26.5..31.5)
    bm_id = bmesh.new()
    n_id = 20
    id_in, id_out = [], []
    for i in range(n_id + 1):
        ang = math.radians(-50.0 + 100.0 * (i / n_id))
        sa, ca = math.sin(ang), math.cos(ang)
        id_in.append(bm_id.verts.new(t2b(24.0 * sa, 0.014, -18.44 - 24.0 * ca)))
        id_out.append(bm_id.verts.new(t2b(30.5 * sa, 0.014, -18.44 - 30.5 * ca)))
    for i in range(n_id):
        bm_id.faces.new((id_in[i], id_in[i + 1], id_out[i + 1], id_out[i]))
    field_parts.append(mesh_from_bm("Dirt_InfieldArc", bm_id, col, mat=mat_dirt, smooth=False, recalc_normals=False))

    # Dirt basepath strips from Home -> 1B (+19.4, -19.4) and Home -> 3B (-19.4, -19.4) + pitcher's lane
    field_parts.append(create_box("Dirt_Path1B", (1.7, 27.0, 0.014), t2b(9.7, 0.006, -9.7), col, mat=mat_dirt, rot_euler=(0.0, 0.0, math.radians(-45))))
    field_parts.append(create_box("Dirt_Path3B", (1.7, 27.0, 0.014), t2b(-9.7, 0.006, -9.7), col, mat=mat_dirt, rot_euler=(0.0, 0.0, math.radians(45))))

    # Raised Pitcher's Mound at Three.js (0, 0, -18.44) with flat plateau at EXACT y = 0.28!
    mound_pos = t2b(0.0, 0.0, -18.44)
    mound_prof = [
        (3.10, 0.000),
        (2.40, 0.095),
        (1.65, 0.210),
        (1.05, 0.275),
        (0.75, 0.280),
        (0.02, 0.280),
    ]
    field_parts.append(create_lathe_mesh("Pitchers_Mound", mound_prof, 24, col, mat=mat_dirt, cap_bottom=False, cap_top=True, offset=mound_pos))
    # White pitching rubber slab on top of mound (y = 0.286)
    field_parts.append(create_box("Pitching_Rubber", (0.62, 0.16, 0.024), t2b(0.0, 0.288, -18.44), col, mat=mat_chalk, bevel_w=0.004))

    # Sculpted White Pentagonal Home Plate at (0, 0.018, 0) (point toward +Z catcher, flat front toward -Z pitcher)
    bm_hp = bmesh.new()
    hp_pts = [
        t2b(-0.215, 0.024, -0.215),
        t2b( 0.215, 0.024, -0.215),
        t2b( 0.215, 0.024,  0.000),
        t2b( 0.000, 0.024,  0.215),
        t2b(-0.215, 0.024,  0.000),
    ]
    hp_top = [bm_hp.verts.new(p) for p in hp_pts]
    bm_hp.faces.new(hp_top)
    field_parts.append(mesh_from_bm("Home_Plate", bm_hp, col, mat=mat_chalk, smooth=False, recalc_normals=False))

    # Batter's box chalk lines (left & right of home plate) + long foul lines!
    for sx in (-1.0, 1.0):
        bx_in, bx_out = sx * 0.42, sx * 1.64
        bx_mid = 0.5 * (bx_in + bx_out)
        field_parts.append(create_box(f"Chalk_BoxF_{sx}", (1.28, 0.08, 0.012), t2b(bx_mid, 0.018, -0.92), col, mat=mat_chalk))
        field_parts.append(create_box(f"Chalk_BoxB_{sx}", (1.28, 0.08, 0.012), t2b(bx_mid, 0.018,  0.92), col, mat=mat_chalk))
        field_parts.append(create_box(f"Chalk_BoxI_{sx}", (0.08, 1.90, 0.012), t2b(bx_in,  0.018,  0.00), col, mat=mat_chalk))
        field_parts.append(create_box(f"Chalk_BoxO_{sx}", (0.08, 1.90, 0.012), t2b(bx_out, 0.018,  0.00), col, mat=mat_chalk))
        # Crisp white foul lines from home plate to left/right outfield wall corners!
        field_parts.append(create_box(f"Chalk_Foul_{sx}", (0.14, 94.0, 0.016), t2b(sx * 33.2, 0.018, -33.2), col, mat=mat_chalk, rot_euler=(0.0, 0.0, math.radians(-sx * 45))))

    # 1st, 2nd, 3rd white bases
    for bname, (bx, bz) in (("Base_1B", (19.4, -19.4)), ("Base_2B", (0.0, -38.8)), ("Base_3B", (-19.4, -19.4))):
        field_parts.append(create_box(bname, (0.46, 0.46, 0.08), t2b(bx, 0.04, bz), col, mat=mat_chalk, bevel_w=0.01, rot_euler=(0.0, 0.0, math.radians(45))))

    join_objects(field_parts, "Stadium_Field", col)

    # -------------------------------------------------------------------------
    # 2. Curved Navy Padded Outfield Wall (z=-95, h=3.8m) + Yellow HR Line + Foul Poles
    # -------------------------------------------------------------------------
    wall_parts = []
    wall_parts.append(build_curved_wall_band("Wall_Main", 95.0, 96.6, 0.0, 3.8, -50.0, 50.0, 32, col, mat_wall, u_rep=8.0))
    wall_parts.append(build_curved_wall_band("Wall_HRYellowRail", 94.85, 96.75, 3.72, 4.02, -50.0, 50.0, 32, col, mat_hr_yellow))

    # Crisp non-stretched painted 100M / 122M / 100M distance plaques flush on outfield wall!
    for m_name, ang_deg, u0, u1 in (("Mark_LF", -39.0, 0.0, 0.5), ("Mark_CF", 0.0, 0.5, 1.0), ("Mark_RF", 39.0, 0.0, 0.5)):
        ang = math.radians(ang_deg)
        r_m = 94.65
        mx, mz = r_m * math.sin(ang), -r_m * math.cos(ang)
        rot_m = Euler((0.0, 0.0, -ang), 'XYZ').to_matrix()
        bm_m = bmesh.new()
        uv_m = bm_m.loops.layers.uv.verify()
        pw, ph = 5.6, 2.2
        c_m = t2b(mx, 2.15, mz)
        vs = [
            bm_m.verts.new(rot_m @ Vector((-pw * 0.5, 0.0, -ph * 0.5)) + c_m),
            bm_m.verts.new(rot_m @ Vector(( pw * 0.5, 0.0, -ph * 0.5)) + c_m),
            bm_m.verts.new(rot_m @ Vector(( pw * 0.5, 0.0,  ph * 0.5)) + c_m),
            bm_m.verts.new(rot_m @ Vector((-pw * 0.5, 0.0,  ph * 0.5)) + c_m),
        ]
        fm = bm_m.faces.new(vs)
        fm.loops[0][uv_m].uv = (u0, 0.0)
        fm.loops[1][uv_m].uv = (u1, 0.0)
        fm.loops[2][uv_m].uv = (u1, 1.0)
        fm.loops[3][uv_m].uv = (u0, 1.0)
        wall_parts.append(mesh_from_bm(m_name, bm_m, col, mat=mat_marker, smooth=False, recalc_normals=False))

    # Authentic Pro Dark-Emerald Center-Field Batter's Eye right below Scoreboard_Target (y = 3.8..7.6)
    wall_parts.append(build_curved_wall_band("Wall_BattersEye", 97.2, 108.5, 3.8, 7.6, -10.5, 10.5, 8, col, mat_beye))

    # Left & Right towering bright-yellow Foul Poles (at ±45 deg, r=94.5m -> x=±66.8, z=-66.8)
    for sx in (-1.0, 1.0):
        px, pz = sx * 66.8, -66.8
        wall_parts.append(create_tube(f"FoulPole_{sx}", [t2b(px, 0.0, pz), t2b(px, 22.0, pz)], [0.28, 0.22], 8, col, mat=mat_hr_yellow))
        # Fair-side yellow mesh wing
        wall_parts.append(create_box(f"FoulWing_{sx}", (0.12, 1.4, 14.0), t2b(px - sx * 0.65, 13.5, pz - 0.65), col, mat=mat_hr_yellow, rot_euler=(0.0, 0.0, math.radians(-sx * 45))))

    join_objects(wall_parts, "Stadium_OutfieldWall", col)

    # -------------------------------------------------------------------------
    # 3. Curved Multi-Tier Grandstand Seating Bowls + Glowing Ribbon LEDs
    # -------------------------------------------------------------------------
    stand_parts = []
    # Lower deck seating slope (r = 97 -> 114, y = 3.8 -> 12.5, sweeping -68..+68 deg)
    bm_st = bmesh.new()
    uv_st = bm_st.loops.layers.uv.verify()
    n_s = 32

    def add_sloped_deck(bm_dst, uv_lyr, r0, y0, r1, y1, ang0, ang1, segs, u_rep=6.0, v_rep=1.0):
        row0, row1 = [], []
        for i in range(segs + 1):
            ang = math.radians(ang0 + (ang1 - ang0) * (i / segs))
            sa, ca = math.sin(ang), math.cos(ang)
            row0.append(bm_dst.verts.new(t2b(r0 * sa, y0, -r0 * ca)))
            row1.append(bm_dst.verts.new(t2b(r1 * sa, y1, -r1 * ca)))
        for i in range(segs):
            f = bm_dst.faces.new((row0[i], row0[i + 1], row1[i + 1], row1[i]))
            u0, u1 = (i / segs) * u_rep, ((i + 1) / segs) * u_rep
            f.loops[0][uv_lyr].uv = (u0, 0.0)
            f.loops[1][uv_lyr].uv = (u1, 0.0)
            f.loops[2][uv_lyr].uv = (u1, v_rep)
            f.loops[3][uv_lyr].uv = (u0, v_rep)

    # Lower seating bowl split cleanly around the Center-Field Batter's Eye & Scoreboard_Target!
    add_sloped_deck(bm_st, uv_st, 96.8, 3.9, 113.0, 12.2, -72.0, -10.5, 14, u_rep=3.4, v_rep=1.0)
    add_sloped_deck(bm_st, uv_st, 96.8, 3.9, 113.0, 12.2,  10.5,  72.0, 14, u_rep=3.4, v_rep=1.0)
    # Upper deck seating bowl on Left & Right wings (framing the massive center-field scoreboard!)
    add_sloped_deck(bm_st, uv_st, 108.0, 14.5, 125.0, 24.5, -72.0, -14.0, 14, u_rep=3.2, v_rep=1.0)
    add_sloped_deck(bm_st, uv_st, 108.0, 14.5, 125.0, 24.5,  14.0,  72.0, 14, u_rep=3.2, v_rep=1.0)
    stand_parts.append(mesh_from_bm("Stands_CrowdSeating", bm_st, col, mat=mat_crowd, smooth=True, recalc_normals=False))

    # Architectural fascia concrete balcony rims & glowing electric cyan ribbon boards!
    stand_parts.append(build_curved_wall_band("Stands_UpperFasciaL", 107.6, 108.8, 12.6, 14.8, -72.0, -14.0, 14, col, mat_concrete))
    stand_parts.append(build_curved_wall_band("Stands_UpperFasciaR", 107.6, 108.8, 12.6, 14.8,  14.0,  72.0, 14, col, mat_concrete))
    stand_parts.append(build_curved_wall_band("Stands_RibbonLEDL",   107.3, 107.7, 13.3, 14.1, -72.0, -14.0, 14, col, mat_led_cyan))
    stand_parts.append(build_curved_wall_band("Stands_RibbonLEDR",   107.3, 107.7, 13.3, 14.1,  14.0,  72.0, 14, col, mat_led_cyan))
    # Outer stadium upper silhouette concrete back wall
    stand_parts.append(build_curved_wall_band("Stands_BackWallL", 125.0, 126.5, 12.0, 26.0, -72.0, -14.0, 14, col, mat_concrete))
    stand_parts.append(build_curved_wall_band("Stands_BackWallR", 125.0, 126.5, 12.0, 26.0,  14.0,  72.0, 14, col, mat_concrete))

    # Side dugout/foul-territory walls framing batter's box peripheral view
    for sx in (-1.0, 1.0):
        stand_parts.append(create_box(f"SideWall_{sx}", (1.8, 56.0, 2.6), t2b(sx * 36.0, 1.3, -18.0), col, mat=mat_concrete, rot_euler=(0.0, 0.0, math.radians(-sx * 34))))

    join_objects(stand_parts, "Stadium_Grandstands", col)

    # -------------------------------------------------------------------------
    # 4. 4 Towering Night-Game Floodlight Pylons with Emissive Lamp Banks
    # -------------------------------------------------------------------------
    # 4 Towering Night-Game Floodlight Pylons positioned cleanly OUTSIDE Billboards (-32/+32) so zero occlusion!
    pylon_parts = []
    pylon_coords = [
        (-62.0, -84.0,  32.0),
        (-45.5, -108.0, 18.0),
        ( 45.5, -108.0, -18.0),
        ( 62.0, -84.0,  -32.0),
    ]
    for idx, (px, pz, yaw_deg) in enumerate(pylon_coords):
        # Twin tapered steel mast columns rising from stands to y = 39m
        yaw_r = math.radians(yaw_deg)
        pylon_parts.append(create_tube(f"PylonMastA_{idx}", [t2b(px - 1.2, 12.0, pz), t2b(px - 0.8, 38.0, pz)], [0.65, 0.42], 6, col, mat=mat_steel))
        pylon_parts.append(create_tube(f"PylonMastB_{idx}", [t2b(px + 1.2, 12.0, pz), t2b(px + 0.8, 38.0, pz)], [0.65, 0.42], 6, col, mat=mat_steel))
        # Floodlight head housing tilted down toward field
        head_c = t2b(px, 38.5, pz + 0.8)
        pylon_parts.append(create_box(f"PylonHead_{idx}", (11.5, 1.2, 6.2), head_c, col, mat=mat_steel, rot_euler=(math.radians(-16), 0.0, yaw_r)))
        # Glowing emissive stadium floodlight lamp bank face!
        lamp_c = t2b(px, 38.3, pz + 1.55)
        pylon_parts.append(create_box(f"PylonLamps_{idx}", (10.4, 0.25, 5.2), lamp_c, col, mat=mat_flood, rot_euler=(math.radians(-16), 0.0, yaw_r)))

    join_objects(pylon_parts, "Stadium_Floodlights", col)

    # -------------------------------------------------------------------------
    # 5. Massive Center-Field Giant LED Scoreboard (z=-110, x=0, y=8..24, w=30)
    #    EXACT NAMED MESH: `Scoreboard_Target` for main glowing LED face!
    # -------------------------------------------------------------------------
    sb_frame_parts = [
        # Heavy dark steel structural chassis behind LED screen (z = -110.8)
        create_box("SB_Chassis", (32.4, 2.2, 18.0), t2b(0.0, 16.0, -111.2), col, mat=mat_steel, bevel_w=0.25),
        # Twin massive structural legs descending behind center-field wall
        create_box("SB_LegL", (2.8, 2.6, 12.0), t2b(-10.5, 4.0, -111.4), col, mat=mat_steel),
        create_box("SB_LegR", (2.8, 2.6, 12.0), t2b( 10.5, 4.0, -111.4), col, mat=mat_steel),
        # Glowing cyan & gold crown header accent above jumbotron
        create_box("SB_CrownBar", (24.0, 0.6, 1.1), t2b(0.0, 25.6, -110.4), col, mat=mat_led_gold),
        create_box("SB_SideGlowL", (0.55, 0.6, 16.4), t2b(-15.7, 16.0, -110.1), col, mat=mat_led_cyan),
        create_box("SB_SideGlowR", (0.55, 0.6, 16.4), t2b( 15.7, 16.0, -110.1), col, mat=mat_led_cyan),
    ]
    join_objects(sb_frame_parts, "Scoreboard_Frame", col)

    # EXACT NAMED `Scoreboard_Target` mesh: glowing 30m x 16m LED face at z = -110.0, y = 8.0 .. 24.0!
    bm_sb = bmesh.new()
    uv_sb = bm_sb.loops.layers.uv.verify()
    sv0 = bm_sb.verts.new(t2b(-15.0,  8.0, -110.0))
    sv1 = bm_sb.verts.new(t2b( 15.0,  8.0, -110.0))
    sv2 = bm_sb.verts.new(t2b( 15.0, 24.0, -110.0))
    sv3 = bm_sb.verts.new(t2b(-15.0, 24.0, -110.0))
    # Faces -Y (Three.js +Z toward home plate!)
    fsb = bm_sb.faces.new((sv0, sv1, sv2, sv3))
    fsb.loops[0][uv_sb].uv = (0.0, 0.0)
    fsb.loops[1][uv_sb].uv = (1.0, 0.0)
    fsb.loops[2][uv_sb].uv = (1.0, 1.0)
    fsb.loops[3][uv_sb].uv = (0.0, 1.0)
    mesh_from_bm("Scoreboard_Target", bm_sb, col, mat=mat_sb_face, smooth=False, recalc_normals=False)

    # -------------------------------------------------------------------------
    # 6. 2 Giant Glowing Outfield Sponsor Billboards (`Billboard_Left`, `Billboard_Right`)
    # -------------------------------------------------------------------------
    def build_billboard(name, cx, cy, cz, yaw_deg, mat_face, mat_glow):
        w_b, h_b = 18.0, 7.6
        yaw_r = math.radians(yaw_deg)
        rot_m = Euler((0.0, 0.0, yaw_r), 'XYZ').to_matrix()
        center_b = t2b(cx, cy, cz)

        parts = [
            # Steel backing box & support struts
            create_box(f"{name}_Back", (w_b + 0.9, 1.0, h_b + 0.9), center_b + rot_m @ Vector((0.0, 0.55, 0.0)), col, mat=mat_steel, rot_euler=(0.0, 0.0, yaw_r)),
            create_box(f"{name}_GlowTop", (w_b + 0.8, 0.35, 0.35), center_b + rot_m @ Vector((0.0, 0.05, h_b * 0.5 + 0.45)), col, mat=mat_glow, rot_euler=(0.0, 0.0, yaw_r)),
            create_box(f"{name}_PostL", (0.7, 0.7, 7.0), center_b + rot_m @ Vector((-5.5, 0.6, -h_b * 0.5 - 3.2)), col, mat=mat_steel),
            create_box(f"{name}_PostR", (0.7, 0.7, 7.0), center_b + rot_m @ Vector(( 5.5, 0.6, -h_b * 0.5 - 3.2)), col, mat=mat_steel),
        ]

        # Crisp UV-mapped glowing front panel facing home plate!
        bm_f = bmesh.new()
        uv_f = bm_f.loops.layers.uv.verify()
        corners = [
            Vector((-w_b * 0.5, 0.0, -h_b * 0.5)),
            Vector(( w_b * 0.5, 0.0, -h_b * 0.5)),
            Vector(( w_b * 0.5, 0.0,  h_b * 0.5)),
            Vector((-w_b * 0.5, 0.0,  h_b * 0.5)),
        ]
        vs = [bm_f.verts.new(rot_m @ p + center_b) for p in corners]
        ff = bm_f.faces.new(vs)
        ff.loops[0][uv_f].uv = (0.0, 0.0)
        ff.loops[1][uv_f].uv = (1.0, 0.0)
        ff.loops[2][uv_f].uv = (1.0, 1.0)
        ff.loops[3][uv_f].uv = (0.0, 1.0)
        parts.append(mesh_from_bm(f"{name}_Face", bm_f, col, mat=mat_face, smooth=False, recalc_normals=False))
        join_objects(parts, name, col)

    build_billboard("Billboard_Left",  -32.0, 18.5, -106.0,  16.0, mat_bbl_face, mat_led_cyan)
    build_billboard("Billboard_Right",  32.0, 18.5, -106.0, -16.0, mat_bbr_face, mat_led_gold)

    # -------------------------------------------------------------------------
    # 7. Lit Neon Night Ferris Wheel behind Right-Center (x=+48, z=-138)
    # -------------------------------------------------------------------------
    fw_parts = []
    fw_x, fw_y, fw_z = 48.0, 34.0, -138.0
    fw_r = 21.0
    fw_yaw = math.radians(-18.0)
    fw_rot = Euler((0.0, 0.0, fw_yaw), 'XYZ').to_matrix()
    fw_c = t2b(fw_x, fw_y, fw_z)

    # A-frame structural base legs grounding behind stadium
    for sx in (-1.0, 1.0):
        leg_bot = fw_c + fw_rot @ Vector((sx * 14.0, 0.0, -34.0))
        fw_parts.append(create_tube(f"FW_Leg_{sx}", [leg_bot, fw_c], [0.95, 0.65], 6, col, mat=mat_steel))

    # Glowing Neon Outer Rim (cyan) + Inner Rim (magenta/pink) + Hub (gold)
    n_fw = 24
    rim_out_pts = [fw_c + fw_rot @ Vector((fw_r * math.cos(2 * math.pi * k / n_fw), 0.0, fw_r * math.sin(2 * math.pi * k / n_fw))) for k in range(n_fw)]
    rim_in_pts  = [fw_c + fw_rot @ Vector(((fw_r * 0.72) * math.cos(2 * math.pi * k / n_fw), 0.0, (fw_r * 0.72) * math.sin(2 * math.pi * k / n_fw))) for k in range(n_fw)]
    fw_parts.append(create_tube("FW_OuterRim", rim_out_pts, 0.55, 5, col, mat=mat_led_cyan, closed=True))
    fw_parts.append(create_tube("FW_InnerRim", rim_in_pts,  0.42, 5, col, mat=mat_led_pink, closed=True))
    fw_parts.append(create_ellipsoid("FW_Hub", fw_c, (2.6, 1.6, 2.6), 10, 8, col, mat=mat_led_gold))

    # 12 radial neon spokes + 12 glowing passenger gondolas!
    n_gond = 12
    for k in range(n_gond):
        ang = 2.0 * math.pi * k / n_gond
        pt = fw_c + fw_rot @ Vector((fw_r * math.cos(ang), 0.0, fw_r * math.sin(ang)))
        fw_parts.append(create_tube(f"FW_Spoke_{k}", [fw_c, pt], [0.22, 0.18], 4, col, mat=mat_led_gold if k % 2 == 0 else mat_led_cyan))
        g_mat = mat_led_gold if k % 3 == 0 else (mat_led_pink if k % 3 == 1 else mat_led_cyan)
        fw_parts.append(create_box(f"FW_Gondola_{k}", (2.4, 2.0, 2.8), pt + Vector((0.0, 0.0, -1.6)), col, mat=g_mat, bevel_w=0.25))

    join_objects(fw_parts, "Stadium_FerrisWheel", col)

    out_path = os.path.join(ASSETS_DIR, "stadium.glb")
    export_glb(out_path)
    return inspect_exported_scene("stadium.glb", out_path)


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
        export_image_quality=82,
        export_draco_mesh_compression_enable=False,
        export_lights=False,
        export_cameras=False,
    )


def inspect_exported_scene(label, filepath):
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
            piv = obj.matrix_world.translation
            piv_gl = (round(piv.x, 3), round(piv.z, 3), round(-piv.y, 3))
            objs_info.append((obj.name, obj_tris, piv_gl, tuple(round(v, 3) for v in o_min), tuple(round(v, 3) for v in o_max)))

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
    for oname, otris, piv_gl, omin, omax in objs_info:
        print(f"   - {oname}: {otris} tris | pivot_gl={piv_gl} | glTF {omin} -> {omax}")
    return info


# ---------------------------------------------------------------------------
# Studio EEVEE Next Hero Preview Render (Batter's Box Night-Game POV!)
# ---------------------------------------------------------------------------
def setup_night_stadium_render(res_x=1280, res_y=960, samples=48):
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
    scene.view_settings.exposure = 0.25

    # Dramatic twilight-indigo night-game ballpark sky!
    world = bpy.data.worlds.new("NightStadiumWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputWorld')
    bg = nt.nodes.new('ShaderNodeBackground')
    tc = nt.nodes.new('ShaderNodeTexCoord')
    sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.00
    ramp.color_ramp.elements[0].color = (0.10, 0.14, 0.30, 1.0)  # warm stadium horizon glow
    e_mid = ramp.color_ramp.elements.new(0.18)
    e_mid.color = (0.04, 0.06, 0.18, 1.0)                        # deep twilight indigo
    ramp.color_ramp.elements[2].position = 0.55
    ramp.color_ramp.elements[2].color = (0.01, 0.02, 0.06, 1.0)  # night zenith
    nt.links.new(tc.outputs['Generated'], sep.inputs['Vector'])
    nt.links.new(sep.outputs['Z'], ramp.inputs['Fac'])
    nt.links.new(ramp.outputs['Color'], bg.inputs['Color'])
    bg.inputs['Strength'].default_value = 0.85
    nt.links.new(bg.outputs['Background'], out.inputs['Surface'])


def add_light(name, ltype, loc, target, energy, color, size, col):
    ldata = bpy.data.lights.new(name, type=ltype)
    ldata.energy = energy
    ldata.color = color
    if ltype == 'AREA':
        ldata.size = size
    elif ltype == 'SUN':
        ldata.angle = math.radians(size)
    lobj = bpy.data.objects.new(name, ldata)
    lobj.location = loc
    direction = Vector(target) - Vector(loc)
    lobj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    link_obj(lobj, col)
    return lobj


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


def render_homerun_hero_preview(preview_dir):
    os.makedirs(preview_dir, exist_ok=True)
    clear_scene()
    setup_night_stadium_render(res_x=1280, res_y=960, samples=48)
    col = ensure_collection("HomerunHeroPreview")

    # 1. Import REAL stadium.glb at (0,0,0)
    import_glb_as_root(os.path.join(ASSETS_DIR, "stadium.glb"), "StadiumRoot", col)

    # 2. Import REAL pitcher.glb standing on the Pitcher's Mound at Three.js (0, 0.28, -18.44)!
    pitcher_root, p_objs = import_glb_as_root(os.path.join(ASSETS_DIR, "pitcher.glb"), "PitcherRoot", col)
    pitcher_root.location = t2b(0.0, 0.28, -18.44)
    # Give pitcher a dynamic mid-windup athletic leg-kick & arm-cock pose (switch glTF quaternion mode -> XYZ!)
    p_by = {o.name: o for o in p_objs}
    for pname, rot_deg in (
        ("Pitcher_LegL", (46, 0, -8)),
        ("Pitcher_ArmR", (-115, -24, 0)),
        ("Pitcher_ArmL", (52, 16, 0)),
    ):
        if pname in p_by:
            p_by[pname].rotation_mode = 'XYZ'
            p_by[pname].rotation_euler = tuple(math.radians(a) for a in rot_deg)

    # 3. Import REAL baseball_gear.glb:
    #    - Pro_Bat poised ready in the right-handed batter's box foreground!
    #    - Pro_Baseball blazing close-up approaching the strike zone so the 108 red stitches pop!
    _, gear_objs = import_glb_as_root(os.path.join(ASSETS_DIR, "baseball_gear.glb"), "GearRoot", col)
    g_by = {o.name: o for o in gear_objs}
    if "Pro_Bat" in g_by:
        bat = g_by["Pro_Bat"]
        bat.rotation_mode = 'XYZ'
        bat.location = t2b(0.46, 0.88, -0.15)
        bat.rotation_euler = (math.radians(-18), math.radians(24), math.radians(14))
    if "Pro_Baseball" in g_by:
        ball = g_by["Pro_Baseball"]
        ball.rotation_mode = 'XYZ'
        ball.location = t2b(-0.22, 1.34, -0.78)
        ball.rotation_euler = (math.radians(28), math.radians(-35), math.radians(18))

    # 4. Crisp Night-Game Stadium Floodlight + Batter's Box Rim Lighting
    add_light("StadiumSunKey", 'SUN', t2b(-35.0, 50.0, 20.0), t2b(0.0, 0.0, -30.0), energy=2.8, color=(0.94, 0.97, 1.0), size=4.0, col=col)
    add_light("StadiumSunFill", 'SUN', t2b(40.0, 42.0, -15.0), t2b(0.0, 0.0, -25.0), energy=1.3, color=(0.82, 0.90, 1.0), size=8.0, col=col)
    add_light("BatterKey", 'AREA', t2b(1.5, 3.0, 1.8), t2b(0.0, 1.2, -0.5), energy=180, color=(1.0, 0.96, 0.88), size=2.2, col=col)
    add_light("BatterRim", 'AREA', t2b(-1.8, 2.2, -1.6), t2b(0.1, 1.2, -0.4), energy=140, color=(0.45, 0.85, 1.0), size=1.8, col=col)
    add_light("MoundSpot", 'AREA', t2b(4.0, 7.0, -15.0), t2b(0.0, 1.2, -18.44), energy=900, color=(1.0, 0.98, 0.92), size=4.0, col=col)

    # First-Person Batter's Box POV camera matching @game-dev's exact gameplay camera!
    cdata = bpy.data.cameras.new("BatterPOV")
    cdata.lens = 28.0
    cdata.clip_end = 500.0
    cobj = bpy.data.objects.new("BatterPOV", cdata)
    cobj.location = t2b(0.0, 1.55, 1.15)
    direction = t2b(0.0, 4.2, -45.0) - cobj.location
    cobj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    link_obj(cobj, col)
    bpy.context.scene.camera = cobj

    out_png = os.path.join(preview_dir, "preview_homerun_hero.png")
    bpy.context.scene.render.filepath = out_png
    bpy.ops.render.render(write_still=True)
    print(f"[RENDER] Saved batter POV hero preview: {out_png}")


# ---------------------------------------------------------------------------
# Main Entry
# ---------------------------------------------------------------------------
def main():
    preview_dir = parse_extra_args()
    print("=== Day 21 HOMERUN DERBY 3D — Building Blender 4.5 PBR GLB Assets ===")
    reports = [
        build_baseball_gear_asset(),
        build_pitcher_asset(),
        build_stadium_asset(),
    ]
    total_kb = sum(r["size_kb"] for r in reports)
    total_tris = sum(r["tris"] for r in reports)
    print(f"=== TOTAL: {total_kb:.1f} KB ({total_kb / 1024.0:.2f} MB) | {total_tris} tris across 3 GLBs ===")

    if preview_dir:
        render_homerun_hero_preview(preview_dir)


if __name__ == "__main__":
    main()
