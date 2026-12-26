"""
Day 41 "限界スキージャンプ 3D (SKY JUMP BREAK 3D)"
==========================================================================
High-Craft Blender 4.5 PBR Asset Pipeline
Runs headlessly via:
    "C:\\Program Files\\Blender Foundation\\Blender 4.5\\blender.exe" --background --python scripts/blender/day36_skijump_assets.py -- --preview-dir <dir>

Generates 3 mobile-optimized glTF 2.0 binary (.glb) assets in games/day36-ski-jump-3d/assets/:
  1. stadium.glb     — Jump_Inrun_Track (elevated steel truss inrun, snow walls, LED guide rails,
                       dual ice tracks, start gate arch, 0.00m takeoff red/gold laser gate) +
                       Landing_Hill_Main (exact parametric landingY(s) slope, procedural groomed snow
                       with K-120 red line, HS-145 blue line & distance markers 60/90/120/145/180/210m,
                       blue wind-screen nets & poles, 6 stadium floodlight towers, spectator grandstands,
                       panoramic snowy mountain backdrop ring).
  2. skier_gear.glb  — Ski_Left, Ski_Right (curved rocker tips, carving waist, metallic edges,
                       procedural racing livery texture, 3D binding & boot toe box; origin at boot center) +
                       Giant_Snowball (bumpy packed-snow boulder with broken skis & goggle helmet stuck in it;
                       origin at center, normalized radius 1.0m).
  3. props.glb       — Broadcast_Booth (2-story steel/glass commentary booth, interior desk & 8K camera,
                       glowing red ON AIR sign), Jumbotron_Board (giant 4K stadium scoreboard truss & LED face),
                       Sponsor_Wall (padded alpine barrier & sponsor banner), Aerial_Ring (beveled golden
                       boost ring), Glass_Shard & Snow_Chunk (destructible debris meshes).
"""

import math
import os
import sys
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Euler


# ---------------------------------------------------------------------------
# Paths & CLI arguments
# ---------------------------------------------------------------------------
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "..", ".."))
ASSETS_DIR = os.path.join(REPO_ROOT, "games", "day41-ski-jump-3d", "assets")
os.makedirs(ASSETS_DIR, exist_ok=True)


def parse_extra_args():
    preview_dir = None
    ogp_path = None
    argv = sys.argv
    if "--" in argv:
        extra = argv[argv.index("--") + 1:]
        i = 0
        while i < len(extra):
            if extra[i] == "--preview-dir" and i + 1 < len(extra):
                preview_dir = extra[i + 1]
                i += 2
            elif extra[i] == "--ogp" and i + 1 < len(extra):
                ogp_path = extra[i + 1]
                i += 2
            else:
                i += 1
    return preview_dir, ogp_path


# ---------------------------------------------------------------------------
# Coordinate Convention & EXACT Shared Course Geometry (matches Three.js!)
# Three.js Y-up, forward = -Z (distance s = -z, s=0 at takeoff lip).
# Blender (X, Y, Z) -> glTF / Three.js Y-up (X, Z, -Y)
# Therefore Three.js (tx, ty, tz) -> Blender (tx, -tz, ty)
# ---------------------------------------------------------------------------
def t2b(tx, ty, tz):
    return Vector((tx, -tz, ty))


def clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def inrun_y(s):
    """s in [-80, 0]. Takeoff lip at s=0 is y=0."""
    neg = max(0.0, -s)
    t = neg / 80.0
    return 0.16 * neg + 26.0 * (t ** 1.85)


def inrun_slope(s):
    neg = max(0.0, -s)
    t = neg / 80.0
    return -0.16 - (26.0 * 1.85 / 80.0) * (t ** 0.85)


def landing_y(s):
    """s >= 0. Smoothly drops from y=-3.2 to flat outrun y=-99.2 at s=220..265."""
    u = clamp(s / 220.0, 0.0, 1.0)
    return -3.2 - 96.0 * (3.0 * u * u - 2.0 * u * u * u) - 6.0 * u * (1.0 - u) * (1.0 - u)


def landing_slope(s):
    if s >= 220.0:
        return 0.0
    u = clamp(s / 220.0, 0.0, 1.0)
    dy_du = -96.0 * (6.0 * u - 6.0 * u * u) - 6.0 * ((1.0 - u) * (1.0 - u) - 2.0 * u * (1.0 - u))
    return dy_du / 220.0


def landing_half_width(s):
    """s=0 -> 5.5m, s=110 -> 14.0m, s>=220 -> 19.5m (smooth lerp)."""
    if s <= 110.0:
        u = clamp(s / 110.0, 0.0, 1.0)
        return 5.5 + (14.0 - 5.5) * u
    u = clamp((s - 110.0) / 110.0, 0.0, 1.0)
    return 14.0 + (19.5 - 14.0) * u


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


def set_flat(obj):
    if obj.type != 'MESH':
        return
    mesh = obj.data
    n = len(mesh.polygons)
    if n > 0:
        mesh.polygons.foreach_set("use_smooth", [False] * n)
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
    else:
        set_flat(obj)
    return obj


def join_objects(objs, target_name, col, keep_location=None):
    objs = [o for o in objs if o is not None]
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


def create_cylinder_between(name, p0_bl, p1_bl, r0, r1, segs, col, mat=None, cap=True):
    p0 = Vector(p0_bl)
    p1 = Vector(p1_bl)
    diff = p1 - p0
    length = diff.length
    if length < 1e-5:
        return None
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=cap, cap_tris=False, segments=segs, radius1=r0, radius2=r1, depth=length)
    quat = diff.normalized().to_track_quat('Z', 'X')
    rot_m = quat.to_matrix()
    mid = (p0 + p1) * 0.5
    for v in bm.verts:
        v.co = rot_m @ v.co + mid
    obj = mesh_from_bm(name, bm, col, mat=mat, smooth=True)
    apply_box_uv(obj, scale=1.5)
    return obj


def create_quad_plane(name, corners_bl, col, mat=None, uvs=((0, 0), (1, 0), (1, 1), (0, 1)), recalc=False):
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()
    verts = [bm.verts.new(Vector(p)) for p in corners_bl]
    f = bm.faces.new(verts)
    for lp, uv in zip(f.loops, uvs):
        lp[uv_layer].uv = uv
    return mesh_from_bm(name, bm, col, mat=mat, smooth=False, recalc_normals=recalc)


def create_torus_xz(name, center_bl, major_r, minor_r, maj_segs, min_segs, col, mat=None):
    """Creates a vertical ring in Blender XZ plane (facing along Y = Three.js -Z flight path)."""
    cx, cy, cz = center_bl
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()
    rings = []
    for i in range(maj_segs):
        phi = 2.0 * math.pi * i / maj_segs
        c_phi, s_phi = math.cos(phi), math.sin(phi)
        ring = []
        for j in range(min_segs):
            th = 2.0 * math.pi * j / min_segs
            rr = major_r + minor_r * math.cos(th)
            yy = minor_r * math.sin(th)
            ring.append(bm.verts.new((cx + rr * c_phi, cy + yy, cz + rr * s_phi)))
        rings.append(ring)
    for i in range(maj_segs):
        inext = (i + 1) % maj_segs
        for j in range(min_segs):
            jnext = (j + 1) % min_segs
            f = bm.faces.new((rings[i][j], rings[inext][j], rings[inext][jnext], rings[i][jnext]))
            f.loops[0][uv_layer].uv = (i / maj_segs, j / min_segs)
            f.loops[1][uv_layer].uv = ((i + 1) / maj_segs, j / min_segs)
            f.loops[2][uv_layer].uv = ((i + 1) / maj_segs, (j + 1) / min_segs)
            f.loops[3][uv_layer].uv = (i / maj_segs, (j + 1) / min_segs)
    return mesh_from_bm(name, bm, col, mat=mat, smooth=True)


# ---------------------------------------------------------------------------
# Procedural Texture & PBR Helpers
# ---------------------------------------------------------------------------
FONT_5X7 = {
    'A': ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    'B': ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    'C': ["01111", "10000", "10000", "10000", "10000", "10000", "01111"],
    'D': ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    'E': ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    'F': ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    'G': ["01111", "10000", "10000", "10111", "10001", "10001", "01111"],
    'H': ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    'I': ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    'J': ["00111", "00010", "00010", "00010", "10010", "10010", "01100"],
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
    '5': ["11111", "10000", "10000", "11110", "00001", "00001", "11110"],
    '6': ["01110", "10000", "10000", "11110", "10001", "10001", "01110"],
    '7': ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    '8': ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    '9': ["01110", "10001", "10001", "01111", "00001", "00001", "01110"],
    '-': ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    '.': ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    ' ': ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
    '!': ["00100", "00100", "00100", "00100", "00100", "00000", "00100"],
    '/': ["00001", "00010", "00010", "00100", "01000", "01000", "10000"],
}


def draw_text(img, text, x0, y0, scale, color_rgba):
    h, w, _ = img.shape
    cx = x0
    col = np.array(color_rgba, dtype=np.float32)
    for ch in text.upper():
        pat = FONT_5X7.get(ch, FONT_5X7[' '])
        for ry, row in enumerate(pat):
            for rx, bit in enumerate(row):
                if bit == '1':
                    y1 = y0 + ry * scale
                    y2 = y1 + scale
                    x1 = cx + rx * scale
                    x2 = x1 + scale
                    if x2 > 0 and x1 < w and y2 > 0 and y1 < h:
                        img[max(0, y1):min(h, y2), max(0, x1):min(w, x2)] = col
        cx += 6 * scale


def pack_numpy_rgba(name, arr_rgba, colorspace='sRGB'):
    h, w, _ = arr_rgba.shape
    img = bpy.data.images.new(name=name, width=w, height=h, alpha=True, float_buffer=False)
    try:
        img.colorspace_settings.name = colorspace
    except Exception:
        pass
    flipped = np.ascontiguousarray(np.flipud(np.clip(arr_rgba, 0.0, 1.0)), dtype=np.float32)
    img.pixels.foreach_set(flipped.ravel())
    img.update()
    img.pack()
    mean_rgb = flipped[:, :, :3].mean(axis=(0, 1))
    print(f"[TEX] {name} ({w}x{h}) meanRGB=({mean_rgb[0]:.2f}, {mean_rgb[1]:.2f}, {mean_rgb[2]:.2f})")
    return img


def make_pbr_mat(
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
    alpha_blend=False,
    alpha_val=1.0,
    double_sided=False,
):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    mat.use_backface_culling = not double_sided
    if alpha_blend:
        try:
            mat.surface_render_method = 'BLENDED'
        except Exception:
            pass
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
    if 'Alpha' in bsdf.inputs:
        bsdf.inputs['Alpha'].default_value = alpha_val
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


def export_glb(filepath):
    bpy.ops.export_scene.gltf(
        filepath=filepath,
        export_format='GLB',
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials='EXPORT',
        export_image_format='JPEG',
        export_image_quality=84,
        export_draco_mesh_compression_enable=False,
        export_lights=False,
        export_cameras=False,
    )


def inspect_exported_scene(label, filepath):
    tris = 0
    objs_info = []
    for obj in bpy.data.objects:
        if obj.type == 'MESH':
            me = obj.data
            me.calc_loop_triangles()
            obj_tris = len(me.loop_triangles)
            tris += obj_tris
            piv = obj.matrix_world.translation
            piv_gl = (round(piv.x, 3), round(piv.z, 3), round(-piv.y, 3))
            objs_info.append((obj.name, obj_tris, piv_gl))
    size_kb = os.path.getsize(filepath) / 1024.0
    print(f"[EXPORT] {label}: {size_kb:.1f} KB | {tris} tris")
    for oname, otris, piv_gl in objs_info:
        print(f"    - {oname}: {otris} tris | pivot_threejs={piv_gl}")
    return {"label": label, "size_kb": size_kb, "tris": tris}


# ---------------------------------------------------------------------------
# Procedural Textures
# ---------------------------------------------------------------------------
def build_landing_snow_texture():
    """High-contrast groomed Olympic ski-jump landing hill with K-120 red, HS-145 blue & distance lines."""
    w, h = 512, 1024  # u across width (0..1), v along s=0..265 (0=top lip, 1=outrun end)
    img = np.zeros((h, w, 4), dtype=np.float32)

    rng = np.random.default_rng(36)
    xs = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    ys = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]

    # Groomed corduroy stripes + subtle crystalline snow sparkle
    corduroy = 0.025 * np.sin(xs * 2.0 * math.pi * 64.0)
    fine = (rng.random((h, w), dtype=np.float32) - 0.5) * 0.045
    edge_shade = -0.10 * (np.abs(xs - 0.5) * 2.0) ** 3.2

    r = 0.87 + corduroy + fine + edge_shade
    g = 0.92 + corduroy + fine + edge_shade * 0.7
    b = 0.98 + corduroy * 0.7 + fine + edge_shade * 0.4
    img[:, :, 0] = r
    img[:, :, 1] = g
    img[:, :, 2] = b
    img[:, :, 3] = 1.0

    # Side pine-green / navy painted guide borders
    border_w = 24
    img[:, :border_w, :3] = np.array([0.07, 0.25, 0.55], dtype=np.float32)
    img[:, w - border_w:, :3] = np.array([0.07, 0.25, 0.55], dtype=np.float32)
    # Dashed blue lane guides inside
    for yy in range(0, h, 36):
        img[yy:yy + 20, border_w + 18:border_w + 26, :3] = np.array([0.16, 0.52, 0.92], dtype=np.float32)
        img[yy:yy + 20, w - border_w - 26:w - border_w - 18, :3] = np.array([0.16, 0.52, 0.92], dtype=np.float32)

    def s_to_row(s_val):
        return int(clamp(s_val / 265.0, 0.0, 1.0) * (h - 1))

    # Subtle 10m tick marks
    for sm in range(30, 220, 10):
        ry = s_to_row(sm)
        if ry + 3 < h:
            img[ry:ry + 3, 28:92, :3] = np.array([0.22, 0.58, 0.92], dtype=np.float32)
            img[ry:ry + 3, w - 92:w - 28, :3] = np.array([0.22, 0.58, 0.92], dtype=np.float32)

    # Draw crisp distance text oriented upright when looking downhill (s increasing away from camera)
    # In our mesh, row 0 (s=0) is near camera and row h-1 (s=265) is far from camera,
    # so top-of-text must be at LARGER s (larger row index -> flip text vertically? No:
    # row h-1 is UP on screen, row 0 is DOWN on screen). Draw flipped-Y so it reads upright!
    markers = [
        (60,  (0.14, 0.45, 0.85, 1.0), "60M"),
        (90,  (0.12, 0.58, 0.88, 1.0), "90M"),
        (120, (0.94, 0.14, 0.18, 1.0), "K-120"),
        (145, (0.08, 0.36, 0.96, 1.0), "HS-145"),
        (180, (0.96, 0.68, 0.06, 1.0), "180M"),
        (210, (0.95, 0.18, 0.58, 1.0), "210M"),
    ]
    for sm, col, label in markers:
        ry = s_to_row(sm)
        thick = 12 if sm in (120, 145) else 7
        y1 = max(0, ry - thick // 2)
        y2 = min(h, ry + thick // 2 + 1)
        img[y1:y2, border_w:w - border_w, :3] = np.array(col[:3], dtype=np.float32)
        txt_sc = 4 if sm in (120, 145) else 3
        tw = len(label) * 6 * txt_sc
        th = 7 * txt_sc
        patch = np.zeros((th + 4, tw + 4, 4), dtype=np.float32)
        draw_text(patch, label, 2, 2, txt_sc, (0.05, 0.08, 0.16, 1.0))
        draw_text(patch, label, 0, 0, txt_sc, col)
        patch = np.flipud(patch)
        tx = (w - tw - 4) // 2
        ty = min(h - patch.shape[0] - 2, y2 + 4)
        mask = patch[:, :, 3:4] > 0.5
        region = img[ty:ty + patch.shape[0], tx:tx + patch.shape[1]]
        region[:] = np.where(mask, patch, region)

    # Landing zone side red/blue transition stripes between K-120 and HS-145
    r120 = s_to_row(120)
    r145 = s_to_row(145)
    img[r120:r145, border_w:border_w + 14, :3] = np.array([0.92, 0.16, 0.20], dtype=np.float32)
    img[r120:r145, w - border_w - 14:w - border_w, :3] = np.array([0.92, 0.16, 0.20], dtype=np.float32)

    # Finish outrun red stop line at s=220m
    r220 = s_to_row(220)
    img[r220:min(h, r220 + 10), border_w:w - border_w, :3] = np.array([0.95, 0.18, 0.18], dtype=np.float32)
    opatch = np.zeros((7 * 4 + 4, 6 * 6 * 4 + 4, 4), dtype=np.float32)
    draw_text(opatch, "OUTRUN", 2, 2, 4, (0.06, 0.08, 0.14, 1.0))
    draw_text(opatch, "OUTRUN", 0, 0, 4, (0.95, 0.18, 0.18, 1.0))
    opatch = np.flipud(opatch)
    ox = (w - opatch.shape[1]) // 2
    oy = max(0, r220 - opatch.shape[0] - 8)
    oreg = img[oy:oy + opatch.shape[0], ox:ox + opatch.shape[1]]
    oreg[:] = np.where(opatch[:, :, 3:4] > 0.5, opatch, oreg)

    # Note: pack_numpy_rgba applies np.flipud(), so leaving img upright puts s=0 at v=1
    # and we mirror row-index inside draw_text/s_to_row? Instead flip vertically AND set v_coord=1-s/265!
    return pack_numpy_rgba("Tex_LandingSnow", img, 'sRGB')


def build_ski_livery_texture():
    """Vibrant Olympic carbon-cyan-gold-red racing ski top-sheet."""
    w, h = 256, 512
    img = np.zeros((h, w, 4), dtype=np.float32)
    xs = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    ys = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]

    # Deep midnight navy base with subtle diagonal carbon weave
    weave = 0.025 * np.sin((xs * 40 + ys * 80) * math.pi) * np.sin((xs * 40 - ys * 80) * math.pi)
    img[:, :, 0] = 0.06 + weave
    img[:, :, 1] = 0.10 + weave
    img[:, :, 2] = 0.22 + weave
    img[:, :, 3] = 1.0

    # Electric cyan side rails
    side_mask = (xs < 0.15) | (xs > 0.85)
    img[np.broadcast_to(side_mask, (h, w))] = np.array([0.08, 0.78, 1.0, 1.0], dtype=np.float32)

    # Diagonal racing chevrons (crimson + gold)
    diag = ys + np.abs(xs - 0.5) * 0.65
    gold_band = ((diag > 0.18) & (diag < 0.26)) | ((diag > 0.78) & (diag < 0.84))
    red_band = ((diag > 0.28) & (diag < 0.44)) | ((diag > 0.60) & (diag < 0.76))
    img[gold_band] = np.array([1.0, 0.84, 0.12, 1.0], dtype=np.float32)
    img[red_band] = np.array([0.96, 0.18, 0.24, 1.0], dtype=np.float32)

    # Bright gold tip nose
    img[:72, :, :3] = np.array([1.0, 0.82, 0.10], dtype=np.float32)
    img[58:78, :, :3] = np.array([0.96, 0.16, 0.20], dtype=np.float32)

    # Vertical "SKY 36" stripe
    draw_text(img, "SKY", 68, 110, 6, (1.0, 1.0, 1.0, 1.0))
    draw_text(img, "41", 90, 390, 7, (1.0, 0.86, 0.18, 1.0))

    return pack_numpy_rgba("Tex_SkiLivery", img, 'sRGB')


def build_jumbotron_texture():
    """Giant 4K winter stadium LED scoreboard."""
    w, h = 512, 256
    img = np.zeros((h, w, 4), dtype=np.float32)
    ys = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]

    img[:, :, 0] = 0.03 + 0.04 * (1.0 - ys)
    img[:, :, 1] = 0.08 + 0.10 * (1.0 - ys)
    img[:, :, 2] = 0.22 + 0.18 * (1.0 - ys)
    img[:, :, 3] = 1.0

    # Neon frame border
    img[:10, :, :3] = np.array([0.15, 0.85, 1.0], dtype=np.float32)
    img[-10:, :, :3] = np.array([1.0, 0.78, 0.12], dtype=np.float32)
    img[:, :10, :3] = np.array([0.15, 0.85, 1.0], dtype=np.float32)
    img[:, -10:, :3] = np.array([0.15, 0.85, 1.0], dtype=np.float32)

    # Top header stripe
    img[18:60, 20:w - 20, :3] = np.array([0.92, 0.14, 0.22], dtype=np.float32)
    draw_text(img, "SKY JUMP 3D", 92, 25, 4, (1.0, 0.96, 0.86, 1.0))
    draw_text(img, "HS-145M NIGHT", 104, 82, 4, (0.35, 0.92, 1.0, 1.0))
    draw_text(img, "WORLD RECORD", 112, 134, 4, (1.0, 0.84, 0.16, 1.0))
    draw_text(img, "253.5M", 140, 178, 7, (1.0, 1.0, 1.0, 1.0))

    # Subtle LED scanline grid
    img[::4, :, :3] *= 0.86
    return pack_numpy_rgba("Tex_Jumbotron", img, 'sRGB')


def build_sponsor_texture():
    w, h = 512, 128
    img = np.zeros((h, w, 4), dtype=np.float32)
    img[:, :, :3] = np.array([0.05, 0.14, 0.42], dtype=np.float32)
    img[:, :, 3] = 1.0
    # Diagonal alpine stripes
    xs = np.linspace(0, 1, w)[None, :]
    ys = np.linspace(0, 1, h)[:, None]
    s1 = (xs > 0.72) & (xs < 0.80)
    s2 = (xs >= 0.80) & (xs < 0.90)
    img[np.broadcast_to(s1, (h, w))] = np.array([1.0, 0.82, 0.12, 1.0], dtype=np.float32)
    img[np.broadcast_to(s2, (h, w))] = np.array([0.96, 0.16, 0.24, 1.0], dtype=np.float32)
    img[:10, :, :3] = np.array([1.0, 0.82, 0.12], dtype=np.float32)
    img[-10:, :, :3] = np.array([0.16, 0.82, 1.0], dtype=np.float32)
    draw_text(img, "ALPINE MAX", 34, 38, 6, (1.0, 1.0, 1.0, 1.0))
    return pack_numpy_rgba("Tex_Sponsor", img, 'sRGB')


def build_on_air_texture():
    w, h = 256, 64
    img = np.zeros((h, w, 4), dtype=np.float32)
    img[:, :, :3] = np.array([0.92, 0.10, 0.12], dtype=np.float32)
    img[:, :, 3] = 1.0
    img[:5, :, :3] = np.array([1.0, 0.86, 0.86], dtype=np.float32)
    img[-5:, :, :3] = np.array([1.0, 0.86, 0.86], dtype=np.float32)
    draw_text(img, "ON AIR", 24, 12, 6, (1.0, 1.0, 1.0, 1.0))
    return pack_numpy_rgba("Tex_OnAir", img, 'sRGB')


# ---------------------------------------------------------------------------
# 1. SKIER GEAR GLB (Ski_Left, Ski_Right, Giant_Snowball)
# ---------------------------------------------------------------------------
def build_single_ski(name, col, mat_top, mat_edge, mat_binding, mat_boot):
    """Builds a sculpted 2.60m Olympic jumping ski along -Z (Blender +Y). Origin at boot center."""
    parts = []
    # Ski runs from tail z=+1.08 (bl y=-1.08) to rocker tip z=-1.52 (bl y=+1.52)
    n_len = 24
    y_vals = np.linspace(-1.08, 1.52, n_len)

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()
    rings = []
    for i, yv in enumerate(y_vals):
        v_norm = i / (n_len - 1)  # 0=tail, 1=tip
        # Carving hourglass width + slight taper toward rounded tip
        if v_norm < 0.86:
            hw = 0.056 - 0.008 * math.sin(v_norm * math.pi)
        else:
            t_tip = (v_norm - 0.86) / 0.14
            hw = 0.056 * math.sqrt(max(0.06, 1.0 - t_tip * t_tip))
        # Iconic upturned rocker tip curve!
        if yv > 1.02:
            t_r = (yv - 1.02) / 0.50
            z_off = 0.24 * (t_r ** 2.15)
        elif yv < -0.92:
            t_t = (-0.92 - yv) / 0.16
            z_off = 0.025 * (t_t ** 2.0)
        else:
            z_off = 0.0
        thick = 0.018 if abs(yv) < 0.45 else 0.013
        # 4-corner chamfered cross section (top-left, top-right, bot-right, bot-left)
        ring = [
            bm.verts.new((-hw * 0.92, yv, z_off + thick)),
            bm.verts.new((hw * 0.92, yv, z_off + thick)),
            bm.verts.new((hw, yv, z_off)),
            bm.verts.new((-hw, yv, z_off)),
        ]
        rings.append((ring, v_norm))

    for i in range(n_len - 1):
        r0, v0 = rings[i]
        r1, v1 = rings[i + 1]
        for j in range(4):
            jn = (j + 1) % 4
            f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
            if j == 0:
                f.loops[0][uv_layer].uv = (0.0, v0)
                f.loops[1][uv_layer].uv = (1.0, v0)
                f.loops[2][uv_layer].uv = (1.0, v1)
                f.loops[3][uv_layer].uv = (0.0, v1)
            else:
                f.loops[0][uv_layer].uv = (0.05, v0)
                f.loops[1][uv_layer].uv = (0.12, v0)
                f.loops[2][uv_layer].uv = (0.12, v1)
                f.loops[3][uv_layer].uv = (0.05, v1)
    bm.faces.new((rings[0][0][3], rings[0][0][2], rings[0][0][1], rings[0][0][0]))
    bm.faces.new((rings[-1][0][0], rings[-1][0][1], rings[-1][0][2], rings[-1][0][3]))
    ski_body = mesh_from_bm(f"{name}_Body", bm, col, mat=mat_top, smooth=True)
    parts.append(ski_body)

    # Metallic steel edges along both sides
    for side in (-1.0, 1.0):
        edge = create_box(
            f"{name}_Edge_{'L' if side < 0 else 'R'}",
            (0.010, 2.02, 0.010),
            (side * 0.056, -0.02, 0.005),
            col,
            mat=mat_edge,
        )
        parts.append(edge)

    # 3D racing binding plate & toe/heel jaws
    parts.append(create_box(f"{name}_Plate", (0.074, 0.34, 0.024), (0.0, -0.02, 0.028), col, mat=mat_binding, bevel_w=0.005))
    parts.append(create_box(f"{name}_Toe", (0.082, 0.09, 0.042), (0.0, 0.14, 0.050), col, mat=mat_binding, bevel_w=0.006))
    parts.append(create_box(f"{name}_Heel", (0.072, 0.08, 0.055), (0.0, -0.18, 0.056), col, mat=mat_binding, bevel_w=0.006))

    # Visible boot toe box in front of player POV
    parts.append(create_box(f"{name}_Boot", (0.088, 0.25, 0.095), (0.0, 0.02, 0.086), col, mat=mat_boot, bevel_w=0.018, segments=2))
    parts.append(create_box(f"{name}_BootCuff", (0.092, 0.12, 0.13), (0.0, -0.06, 0.165), col, mat=mat_binding, bevel_w=0.014, segments=2))

    return join_objects(parts, name, col, keep_location=(0.0, 0.0, 0.0))


def build_giant_snowball(col, mat_snow, mat_helmet, mat_visor, mat_ski_top, mat_red):
    """Radius ~1.0m lumpy snow boulder with embedded broken ski tips & skier helmet/goggles!"""
    parts = []
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)
    rng = np.random.default_rng(108)
    for v in bm.verts:
        p = v.co
        # Smooth organic bumps so it reads as packed rolling snow, not a flat primitive
        bump = (
            0.09 * math.sin(p.x * 4.2 + p.y * 2.5)
            + 0.07 * math.cos(p.y * 3.8 - p.z * 3.1)
            + 0.06 * math.sin(p.z * 5.0 + p.x * 2.0)
            + (rng.random() - 0.5) * 0.04
        )
        v.co = p.normalized() * (1.0 + bump)
    body = mesh_from_bm("Snowball_Core", bm, col, mat=mat_snow, smooth=True)
    apply_box_uv(body, scale=1.2)
    parts.append(body)

    # Extra packed snow lumps protruding from sides
    for i, pos in enumerate([
        (0.75, 0.35, 0.42), (-0.68, 0.40, -0.35), (0.28, -0.78, 0.48),
        (-0.35, -0.52, -0.72), (0.15, 0.85, -0.25),
    ]):
        bml = bmesh.new()
        bmesh.ops.create_icosphere(bml, subdivisions=2, radius=0.34 + 0.06 * (i % 3))
        for v in bml.verts:
            v.co += Vector(pos)
        lump = mesh_from_bm(f"Snowball_Lump_{i}", bml, col, mat=mat_snow, smooth=True)
        parts.append(lump)

    # Two hilarious broken skis sticking out wildly!
    parts.append(create_box("Stuck_Ski_1", (0.14, 1.35, 0.03), (0.58, 0.42, 0.72), col, mat=mat_ski_top, rot_euler=(0.45, -0.35, -0.58)))
    parts.append(create_box("Stuck_Ski_2", (0.14, 1.25, 0.03), (-0.62, -0.28, 0.76), col, mat=mat_ski_top, rot_euler=(-0.38, 0.42, 0.65)))

    # Skier helmet + reflective cyan visor poking out the top!
    bmh = bmesh.new()
    bmesh.ops.create_uvsphere(bmh, u_segments=14, v_segments=10, radius=0.28)
    for v in bmh.verts:
        v.co += Vector((0.0, 0.48, 0.86))
    parts.append(mesh_from_bm("Stuck_Helmet", bmh, col, mat=mat_helmet, smooth=True))
    parts.append(create_box("Stuck_Visor", (0.34, 0.14, 0.15), (0.0, 0.70, 0.86), col, mat=mat_visor, bevel_w=0.03))
    parts.append(create_box("Stuck_Scarf", (0.46, 0.12, 0.08), (0.28, 0.45, 0.66), col, mat=mat_red, rot_euler=(0.1, 0.2, 0.45), bevel_w=0.02))

    return join_objects(parts, "Giant_Snowball", col, keep_location=(0.0, 0.0, 0.0))


def build_skier_gear_asset():
    clear_scene()
    col = ensure_collection("SkierGear")

    tex_ski = build_ski_livery_texture()
    mat_ski_top = make_pbr_mat("Mat_SkiTop", albedo_img=tex_ski, roughness=0.20, coat_weight=0.85, coat_roughness=0.08)
    mat_edge = make_pbr_mat("Mat_SkiEdge", base_color=(0.82, 0.88, 0.96, 1.0), metallic=0.92, roughness=0.18)
    mat_binding = make_pbr_mat("Mat_Binding", base_color=(0.09, 0.11, 0.15, 1.0), metallic=0.45, roughness=0.35)
    mat_boot = make_pbr_mat("Mat_Boot", base_color=(0.95, 0.24, 0.18, 1.0), roughness=0.28, coat_weight=0.55)
    mat_snow = make_pbr_mat("Mat_SnowBall", base_color=(0.90, 0.95, 1.0, 1.0), roughness=0.72)
    mat_helmet = make_pbr_mat("Mat_Helmet", base_color=(0.08, 0.56, 0.98, 1.0), roughness=0.20, coat_weight=0.85)
    mat_visor = make_pbr_mat("Mat_Visor", base_color=(1.0, 0.72, 0.08, 1.0), metallic=0.92, roughness=0.08, emissive_color=(1.0, 0.45, 0.05, 1.0), emissive_strength=0.6)
    mat_red = make_pbr_mat("Mat_ScarfRed", base_color=(0.95, 0.14, 0.18, 1.0), roughness=0.65)

    build_single_ski("Ski_Left", col, mat_ski_top, mat_edge, mat_binding, mat_boot)
    build_single_ski("Ski_Right", col, mat_ski_top, mat_edge, mat_binding, mat_boot)
    build_giant_snowball(col, mat_snow, mat_helmet, mat_visor, mat_ski_top, mat_red)

    out_path = os.path.join(ASSETS_DIR, "skier_gear.glb")
    export_glb(out_path)
    return inspect_exported_scene("skier_gear.glb", out_path)


# ---------------------------------------------------------------------------
# 2. PROPS GLB (Broadcast_Booth, Jumbotron_Board, Sponsor_Wall, Aerial_Ring, Debris)
# ---------------------------------------------------------------------------
def build_broadcast_booth(col, mat_steel, mat_wall, mat_glass, mat_onair, mat_cyan, mat_dark, mat_gold):
    """2-story glass commentary booth. Origin at bottom-center (0, 0, 0)."""
    parts = []
    # Lower concrete/steel base (h=2.8m)
    parts.append(create_box("Booth_Base", (5.8, 3.6, 2.8), (0.0, 0.0, 1.4), col, mat=mat_wall, bevel_w=0.06))
    parts.append(create_box("Booth_Band", (6.0, 3.8, 0.24), (0.0, 0.0, 2.82), col, mat=mat_cyan))

    # Upper commentary glass floor (z=2.95..5.75)
    for sx in (-2.75, 2.75):
        for sy in (-1.65, 1.65):
            parts.append(create_box(f"Booth_Col_{sx}_{sy}", (0.24, 0.24, 2.85), (sx, sy, 4.35), col, mat=mat_steel))
    # Front glass panel & side glass panels facing down-hill (+Z/+Y->front facing -Y in Blender = +Z in Three.js)
    parts.append(create_box("Booth_Glass_Front", (5.35, 0.10, 2.45), (0.0, -1.62, 4.25), col, mat=mat_glass))
    parts.append(create_box("Booth_Glass_Back", (5.35, 0.10, 2.45), (0.0, 1.62, 4.25), col, mat=mat_glass))
    parts.append(create_box("Booth_Glass_L", (0.10, 3.15, 2.45), (-2.72, 0.0, 4.25), col, mat=mat_glass))
    parts.append(create_box("Booth_Glass_R", (0.10, 3.15, 2.45), (2.72, 0.0, 4.25), col, mat=mat_glass))

    # Interior desk + 8K broadcast camera silhouette
    parts.append(create_box("Booth_Desk", (4.2, 0.78, 0.90), (0.0, -0.75, 3.40), col, mat=mat_dark, bevel_w=0.03))
    parts.append(create_box("Booth_CamBody", (0.42, 0.65, 0.36), (0.0, -0.95, 4.18), col, mat=mat_steel, bevel_w=0.03))
    parts.append(create_cylinder_between("Booth_CamLens", (0.0, -1.25, 4.18), (0.0, -1.55, 4.18), 0.13, 0.10, 12, col, mat=mat_gold))

    # Sloped overhang roof + glowing ON AIR signboard!
    parts.append(create_box("Booth_Roof", (6.5, 4.4, 0.36), (0.0, -0.10, 5.95), col, mat=mat_steel, bevel_w=0.06))
    parts.append(create_box("Booth_SignBack", (3.1, 0.22, 0.85), (0.0, -1.85, 6.58), col, mat=mat_dark, bevel_w=0.03))
    parts.append(create_quad_plane(
        "Booth_OnAirFace",
        [(-1.45, -1.97, 6.22), (1.45, -1.97, 6.22), (1.45, -1.97, 6.94), (-1.45, -1.97, 6.94)],
        col, mat=mat_onair,
        uvs=((0, 0), (1, 0), (1, 1), (0, 1)),
    ))
    return join_objects(parts, "Broadcast_Booth", col, keep_location=(0.0, 0.0, 0.0))


def build_jumbotron_board(col, mat_steel, mat_dark, mat_screen, mat_gold, mat_cyan):
    """Giant 4K winter stadium LED scoreboard. Origin at bottom-center (0, 0, 0)."""
    parts = []
    # Twin sturdy truss legs
    for sx in (-4.8, 4.8):
        parts.append(create_box(f"JB_Leg_{sx}", (0.75, 0.85, 11.2), (sx, 0.0, 5.6), col, mat=mat_steel, bevel_w=0.05))
        parts.append(create_box(f"JB_Foot_{sx}", (1.9, 2.2, 0.65), (sx, 0.0, 0.32), col, mat=mat_dark, bevel_w=0.06))
    # Cross brace
    parts.append(create_box("JB_Cross", (9.2, 0.50, 0.50), (0.0, 0.0, 3.6), col, mat=mat_steel))
    # Main bezel housing
    parts.append(create_box("JB_Frame", (13.4, 1.15, 7.2), (0.0, 0.0, 8.6), col, mat=mat_dark, bevel_w=0.12))
    parts.append(create_box("JB_TopBar", (13.7, 1.25, 0.28), (0.0, 0.0, 12.25), col, mat=mat_cyan))
    parts.append(create_box("JB_BotBar", (13.7, 1.25, 0.28), (0.0, 0.0, 4.95), col, mat=mat_gold))
    # Glowing LED face (facing -Y in Blender = +Z towards jumper)
    parts.append(create_quad_plane(
        "JB_Screen",
        [(-6.2, -0.60, 5.45), (6.2, -0.60, 5.45), (6.2, -0.60, 11.75), (-6.2, -0.60, 11.75)],
        col, mat=mat_screen,
        uvs=((0, 0), (1, 0), (1, 1), (0, 1)),
    ))
    return join_objects(parts, "Jumbotron_Board", col, keep_location=(0.0, 0.0, 0.0))


def build_sponsor_wall(col, mat_sponsor, mat_dark, mat_red):
    """Padded sponsor wall barrier (5.6m wide x 1.7m tall). Origin at bottom-center."""
    parts = []
    parts.append(create_box("SW_Body", (5.6, 0.55, 1.55), (0.0, 0.0, 0.78), col, mat=mat_dark, bevel_w=0.06))
    parts.append(create_box("SW_Cap", (5.68, 0.62, 0.16), (0.0, 0.0, 1.60), col, mat=mat_red, bevel_w=0.04))
    parts.append(create_quad_plane(
        "SW_Banner",
        [(-2.72, -0.29, 0.12), (2.72, -0.29, 0.12), (2.72, -0.29, 1.48), (-2.72, -0.29, 1.48)],
        col, mat=mat_sponsor,
        uvs=((0, 0), (1, 0), (1, 1), (0, 1)),
    ))
    return join_objects(parts, "Sponsor_Wall", col, keep_location=(0.0, 0.0, 0.0))


def build_props_asset():
    clear_scene()
    col = ensure_collection("Props")

    tex_jb = build_jumbotron_texture()
    tex_sp = build_sponsor_texture()
    tex_oa = build_on_air_texture()

    mat_steel = make_pbr_mat("Mat_Steel", base_color=(0.30, 0.36, 0.44, 1.0), metallic=0.80, roughness=0.30)
    mat_dark = make_pbr_mat("Mat_DarkFrame", base_color=(0.08, 0.10, 0.16, 1.0), metallic=0.45, roughness=0.38)
    mat_wall = make_pbr_mat("Mat_BoothWall", base_color=(0.82, 0.86, 0.92, 1.0), roughness=0.50)
    mat_glass = make_pbr_mat(
        "Mat_BoothGlass",
        base_color=(0.68, 0.90, 1.0, 1.0),
        roughness=0.06,
        metallic=0.15,
        alpha_blend=True,
        alpha_val=0.42,
        double_sided=True,
    )
    mat_onair = make_pbr_mat("Mat_OnAir", albedo_img=tex_oa, emissive_img=tex_oa, emissive_strength=3.2, roughness=0.25)
    mat_screen = make_pbr_mat("Mat_JumbotronScreen", albedo_img=tex_jb, emissive_img=tex_jb, emissive_strength=2.8, roughness=0.15)
    mat_sponsor = make_pbr_mat("Mat_SponsorFace", albedo_img=tex_sp, roughness=0.30)
    mat_cyan = make_pbr_mat("Mat_NeonCyan", base_color=(0.12, 0.88, 1.0, 1.0), emissive_color=(0.12, 0.88, 1.0, 1.0), emissive_strength=3.4)
    mat_gold = make_pbr_mat("Mat_RingGold", base_color=(1.0, 0.82, 0.12, 1.0), metallic=0.88, roughness=0.16, emissive_color=(1.0, 0.65, 0.05, 1.0), emissive_strength=1.8)
    mat_red = make_pbr_mat("Mat_PadRed", base_color=(0.94, 0.16, 0.22, 1.0), roughness=0.42)
    mat_snow = make_pbr_mat("Mat_SnowChunk", base_color=(0.92, 0.96, 1.0, 1.0), roughness=0.68)

    build_broadcast_booth(col, mat_steel, mat_wall, mat_glass, mat_onair, mat_cyan, mat_dark, mat_gold)
    build_jumbotron_board(col, mat_steel, mat_dark, mat_screen, mat_gold, mat_cyan)
    build_sponsor_wall(col, mat_sponsor, mat_dark, mat_red)

    # Golden Aerial Boost Ring (facing along Y = Three.js -Z flight path)
    create_torus_xz("Aerial_Ring", (0.0, 0.0, 0.0), major_r=3.2, minor_r=0.22, maj_segs=28, min_segs=10, col=col, mat=mat_gold)

    # Shatter glass shard
    bm_sh = bmesh.new()
    v0 = bm_sh.verts.new((-0.24, -0.02, -0.18))
    v1 = bm_sh.verts.new((0.28, 0.01, -0.06))
    v2 = bm_sh.verts.new((0.02, 0.03, 0.30))
    v3 = bm_sh.verts.new((-0.06, 0.09, 0.02))
    bm_sh.faces.new((v0, v1, v2))
    bm_sh.faces.new((v0, v2, v3))
    bm_sh.faces.new((v1, v3, v2))
    bm_sh.faces.new((v0, v3, v1))
    mesh_from_bm("Glass_Shard", bm_sh, col, mat=mat_glass, smooth=False)

    # Snow chunk debris
    bm_sc = bmesh.new()
    bmesh.ops.create_icosphere(bm_sc, subdivisions=1, radius=0.24)
    for v in bm_sc.verts:
        v.co.x *= 1.25
        v.co.z *= 0.78
    mesh_from_bm("Snow_Chunk", bm_sc, col, mat=mat_snow, smooth=False)

    out_path = os.path.join(ASSETS_DIR, "props.glb")
    export_glb(out_path)
    return inspect_exported_scene("props.glb", out_path)


# ---------------------------------------------------------------------------
# 3. STADIUM GLB (Jump_Inrun_Track, Landing_Hill_Main)
# ---------------------------------------------------------------------------
def build_inrun_track(col, mat_ice, mat_snow, mat_steel, mat_dark, mat_cyan, mat_red, mat_gold):
    parts = []
    # Parametric deck from s=-80 to s=0
    n_seg = 40
    s_vals = np.linspace(-80.0, 0.0, n_seg + 1)
    hw_deck = 2.25
    wall_h = 0.72
    deck_t = 0.65

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()
    rows = []
    for i, sv in enumerate(s_vals):
        yv = inrun_y(sv)
        row = [
            bm.verts.new(t2b(-hw_deck - 0.35, yv + wall_h, -sv)),
            bm.verts.new(t2b(-hw_deck, yv + wall_h, -sv)),
            bm.verts.new(t2b(-hw_deck, yv, -sv)),
            bm.verts.new(t2b(hw_deck, yv, -sv)),
            bm.verts.new(t2b(hw_deck, yv + wall_h, -sv)),
            bm.verts.new(t2b(hw_deck + 0.35, yv + wall_h, -sv)),
            bm.verts.new(t2b(hw_deck + 0.35, yv - deck_t, -sv)),
            bm.verts.new(t2b(-hw_deck - 0.35, yv - deck_t, -sv)),
        ]
        rows.append((row, i / n_seg))

    for i in range(n_seg):
        r0, v0 = rows[i]
        r1, v1 = rows[i + 1]
        for j in range(8):
            jn = (j + 1) % 8
            f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
            f.loops[0][uv_layer].uv = (j / 8.0, v0)
            f.loops[1][uv_layer].uv = ((j + 1) / 8.0, v0)
            f.loops[2][uv_layer].uv = ((j + 1) / 8.0, v1)
            f.loops[3][uv_layer].uv = (j / 8.0, v1)
    # Close start and lip caps
    bm.faces.new(rows[0][0][::-1])
    bm.faces.new(rows[-1][0])
    parts.append(mesh_from_bm("Inrun_Deck", bm, col, mat=mat_snow, smooth=False, recalc_normals=True))

    # Dual glistening ice track grooves (x = +-0.28m) & side LED guide rails
    for x_rail, rad, mat_r, nm in [
        (-0.28, 0.085, mat_ice, "Rail_Ice_L"),
        (0.28, 0.085, mat_ice, "Rail_Ice_R"),
        (-2.12, 0.06, mat_cyan, "Rail_LED_L"),
        (2.12, 0.06, mat_cyan, "Rail_LED_R"),
    ]:
        bm_r = bmesh.new()
        r_rows = []
        for sv in s_vals:
            yv = inrun_y(sv) + (0.04 if "Ice" in nm else 0.72)
            dx = rad if "Ice" in nm else 0.05
            dy = 0.03 if "Ice" in nm else 0.06
            if "LED" in nm:
                sx = -2.25 if x_rail < 0 else 2.25
                r_rows.append([
                    bm_r.verts.new(t2b(sx - dx, yv, -sv)),
                    bm_r.verts.new(t2b(sx + dx, yv, -sv)),
                    bm_r.verts.new(t2b(sx + dx, yv + dy, -sv)),
                    bm_r.verts.new(t2b(sx - dx, yv + dy, -sv)),
                ])
            else:
                r_rows.append([
                    bm_r.verts.new(t2b(x_rail - dx, yv - 0.02, -sv)),
                    bm_r.verts.new(t2b(x_rail + dx, yv - 0.02, -sv)),
                    bm_r.verts.new(t2b(x_rail + dx * 0.7, yv + dy, -sv)),
                    bm_r.verts.new(t2b(x_rail - dx * 0.7, yv + dy, -sv)),
                ])
        for i in range(n_seg):
            a, b = r_rows[i], r_rows[i + 1]
            for j in range(4):
                jn = (j + 1) % 4
                bm_r.faces.new((a[j], a[jn], b[jn], b[j]))
        parts.append(mesh_from_bm(nm, bm_r, col, mat=mat_r, smooth=False, recalc_normals=True))

    # Steel support tower & trestle legs underneath the inrun
    for sv in (-76.0, -56.0, -36.0, -18.0, -3.5):
        yv = inrun_y(sv) - deck_t
        base_y = -6.0
        for sx in (-2.05, 2.05):
            p_top = t2b(sx, yv, -sv)
            p_bot = t2b(sx * 1.45, base_y, -sv)
            parts.append(create_cylinder_between(f"Inrun_Leg_{sv}_{sx}", p_bot, p_top, 0.36, 0.28, 8, col, mat=mat_steel))
        parts.append(create_cylinder_between(
            f"Inrun_Cross_{sv}",
            t2b(-2.05, yv - 0.1, -sv),
            t2b(2.05, yv - 0.1, -sv),
            0.22, 0.22, 8, col, mat=mat_steel,
        ))
        parts.append(create_cylinder_between(
            f"Inrun_X1_{sv}",
            t2b(-2.45, base_y + 2.0, -sv),
            t2b(2.05, yv - 0.2, -sv),
            0.14, 0.14, 6, col, mat=mat_dark,
        ))

    # Iconic illuminated Start Gate Arch at s=-76m
    sy = inrun_y(-76.0)
    parts.append(create_box("Start_Post_L", (0.45, 0.55, 4.4), t2b(-2.45, sy + 2.2, 76.0), col, mat=mat_dark))
    parts.append(create_box("Start_Post_R", (0.45, 0.55, 4.4), t2b(2.45, sy + 2.2, 76.0), col, mat=mat_dark))
    parts.append(create_box("Start_Beam", (5.6, 0.65, 0.72), t2b(0.0, sy + 4.35, 76.0), col, mat=mat_cyan))

    # TAKEOFF 0.00m Laser Gate & Neon Line at s=0!
    parts.append(create_box("Takeoff_Line_Red", (4.55, 0.55, 0.08), t2b(0.0, 0.04, 0.28), col, mat=mat_red))
    parts.append(create_box("Takeoff_Line_Gold", (4.65, 0.24, 0.11), t2b(0.0, 0.06, 0.02), col, mat=mat_gold))
    for sx in (-2.55, 2.55):
        parts.append(create_box(f"Takeoff_Pillar_{sx}", (0.34, 0.34, 2.65), t2b(sx, 1.32, 0.0), col, mat=mat_dark))
        parts.append(create_box(f"Takeoff_Glow_{sx}", (0.18, 0.18, 2.2), t2b(sx * 0.94, 1.35, -0.05), col, mat=mat_red))

    return join_objects(parts, "Jump_Inrun_Track", col, keep_location=(0.0, 0.0, 0.0))


def build_landing_hill(col, mat_landing, mat_snow, mat_net, mat_steel, mat_dark, mat_flood, mat_crowd_a, mat_crowd_b, mat_mountain, mat_cyan):
    parts = []

    # 1. Exact parametric landing hill surface (s = 0..265m)
    n_s = 66
    s_vals = np.linspace(0.0, 265.0, n_s + 1)
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()
    rows = []
    for i, sv in enumerate(s_vals):
        yv = landing_y(sv)
        hw = landing_half_width(sv)
        v_coord = 1.0 - (sv / 265.0)
        # Slight dish curvature on outer 2m so snow looks plush & banked
        row = [
            bm.verts.new(t2b(-hw - 1.8, yv + 1.15, -sv)),
            bm.verts.new(t2b(-hw, yv, -sv)),
            bm.verts.new(t2b(0.0, yv, -sv)),
            bm.verts.new(t2b(hw, yv, -sv)),
            bm.verts.new(t2b(hw + 1.8, yv + 1.15, -sv)),
        ]
        rows.append((row, v_coord))

    u_coords = [0.0, 0.06, 0.5, 0.94, 1.0]
    for i in range(n_s):
        r0, v0 = rows[i]
        r1, v1 = rows[i + 1]
        for j in range(4):
            f = bm.faces.new((r0[j], r0[j + 1], r1[j + 1], r1[j]))
            f.loops[0][uv_layer].uv = (u_coords[j], v0)
            f.loops[1][uv_layer].uv = (u_coords[j + 1], v0)
            f.loops[2][uv_layer].uv = (u_coords[j + 1], v1)
            f.loops[3][uv_layer].uv = (u_coords[j], v1)
    # Use vertex order facing UP (+Y Three.js -> +Z Blender) without recalc flipping it
    hill_mesh = mesh_from_bm("Landing_Surface", bm, col, mat=mat_landing, smooth=True, recalc_normals=False)
    parts.append(hill_mesh)

    # Outer snow valley skirt extending far past fences
    bm_sk = bmesh.new()
    for side in (-1.0, 1.0):
        sk_rows = []
        for sv in np.linspace(-20.0, 290.0, 24):
            yv = landing_y(max(0.0, sv))
            hw = landing_half_width(max(0.0, sv)) + 1.5
            sk_rows.append([
                bm_sk.verts.new(t2b(side * hw, yv + 0.8, -sv)),
                bm_sk.verts.new(t2b(side * (hw + 55.0), yv + 6.5, -sv)),
            ])
        for i in range(len(sk_rows) - 1):
            a, b = sk_rows[i], sk_rows[i + 1]
            if side > 0:
                bm_sk.faces.new((a[0], a[1], b[1], b[0]))
            else:
                bm_sk.faces.new((a[1], a[0], b[0], b[1]))
    parts.append(mesh_from_bm("Valley_Skirt", bm_sk, col, mat=mat_snow, smooth=True, recalc_normals=True))

    # 2. Blue Alpine Wind-Screen Nets & Poles along both edges
    for side in (-1.0, 1.0):
        for sv in np.linspace(12.0, 224.0, 26):
            pass
        bm_net = bmesh.new()
        nr = []
        for idx, sv in enumerate(np.linspace(12.0, 224.0, 26)):
            yv = landing_y(sv)
            hw = landing_half_width(sv) + 0.55
            nr.append((
                bm_net.verts.new(t2b(side * hw, yv, -sv)),
                bm_net.verts.new(t2b(side * hw, yv + 1.75, -sv)),
            ))
            if idx % 2 == 0:
                parts.append(create_cylinder_between(
                    f"NetPole_{side}_{idx}",
                    t2b(side * hw, yv - 0.1, -sv),
                    t2b(side * hw, yv + 2.0, -sv),
                    0.09, 0.08, 6, col, mat=mat_steel,
                ))
        for i in range(len(nr) - 1):
            a0, a1 = nr[i]
            b0, b1 = nr[i + 1]
            bm_net.faces.new((a0, a1, b1, b0))
        parts.append(mesh_from_bm(f"WindNet_{side}", bm_net, col, mat=mat_net, smooth=False, recalc_normals=False))

    # 3. Six Dramatic Stadium Floodlight Towers (3 left, 3 right)
    for sv in (55.0, 125.0, 195.0):
        yv = landing_y(sv)
        hw = landing_half_width(sv) + 5.8
        for side in (-1.0, 1.0):
            base = t2b(side * hw, yv, -sv)
            top = t2b(side * (hw - 0.8), yv + 22.0, -sv)
            parts.append(create_cylinder_between(f"Tower_{sv}_{side}", base, top, 0.52, 0.30, 8, col, mat=mat_steel))
            parts.append(create_box(
                f"Tower_Head_{sv}_{side}",
                (1.1, 4.6, 2.5),
                top,
                col,
                mat=mat_dark,
                rot_euler=(0.0, 0.28 * side, 0.0),
            ))
            parts.append(create_box(
                f"Tower_Lamp_{sv}_{side}",
                (0.32, 4.2, 2.0),
                t2b(side * (hw - 1.35), yv + 21.8, -sv),
                col,
                mat=mat_flood,
                rot_euler=(0.0, 0.28 * side, 0.0),
            ))

    # 4. Tiered Spectator Grandstands framing the outrun & K-point!
    for idx, sv in enumerate((130.0, 165.0, 200.0, 228.0)):
        yv = landing_y(sv)
        hw = landing_half_width(sv) + 3.2
        for side in (-1.0, 1.0):
            for tier in range(3):
                tx = side * (hw + 2.0 + tier * 2.2)
                ty = yv + 1.2 + tier * 1.8
                m_c = mat_crowd_a if (idx + tier) % 2 == 0 else mat_crowd_b
                parts.append(create_box(f"Stand_{sv}_{side}_{tier}", (2.1, 26.0, 1.8), t2b(tx, ty, -sv), col, mat=m_c))
            # Neon stadium fascia accent strip
            parts.append(create_box(f"Fascia_{sv}_{side}", (0.28, 26.0, 0.42), t2b(side * (hw + 0.9), yv + 1.9, -sv), col, mat=mat_cyan))

    # 5. Panoramic Snowy Alpine Mountain Peaks behind outrun (dramatic skyline!)
    peak_specs = [
        (-135, 315, 118, 92),
        (-55,  330, 145, 96),
        (38,   340, 165, 108),
        (132,  320, 132, 95),
        (-190, 220, 105, 86),
        (190,  225, 112, 88),
        (-165, 115, 88,  78),
        (165,  118, 94,  80),
    ]
    for i, (px, ps, ph, pr) in enumerate(peak_specs):
        bm_p = bmesh.new()
        bmesh.ops.create_cone(bm_p, cap_ends=True, cap_tris=True, segments=7, radius1=pr, radius2=2.5, depth=ph)
        center = t2b(px, -110.0 + ph * 0.5, -ps)
        for v in bm_p.verts:
            jitter = 1.0 + 0.14 * math.sin(v.co.x * 0.08 + i)
            v.co.x *= jitter
            v.co.y *= 0.85
            v.co += center
        parts.append(mesh_from_bm(f"Peak_{i}", bm_p, col, mat=mat_mountain, smooth=False))

    return join_objects(parts, "Landing_Hill_Main", col, keep_location=(0.0, 0.0, 0.0))


def build_stadium_asset():
    clear_scene()
    col = ensure_collection("Stadium")

    tex_landing = build_landing_snow_texture()
    mat_landing = make_pbr_mat("Mat_LandingSnow", albedo_img=tex_landing, roughness=0.58)
    mat_snow = make_pbr_mat("Mat_AlpineSnow", base_color=(0.82, 0.89, 0.98, 1.0), roughness=0.72)
    mat_ice = make_pbr_mat("Mat_IceTrack", base_color=(0.72, 0.92, 1.0, 1.0), roughness=0.06, metallic=0.18, coat_weight=1.0, emissive_color=(0.18, 0.58, 0.96, 1.0), emissive_strength=0.45)
    mat_steel = make_pbr_mat("Mat_TrussSteel", base_color=(0.24, 0.30, 0.40, 1.0), metallic=0.78, roughness=0.34)
    mat_dark = make_pbr_mat("Mat_DarkTrim", base_color=(0.06, 0.09, 0.15, 1.0), metallic=0.42, roughness=0.42)
    mat_cyan = make_pbr_mat("Mat_InrunLED", base_color=(0.12, 0.86, 1.0, 1.0), emissive_color=(0.12, 0.86, 1.0, 1.0), emissive_strength=3.2)
    mat_red = make_pbr_mat("Mat_TakeoffRed", base_color=(1.0, 0.14, 0.22, 1.0), emissive_color=(1.0, 0.14, 0.22, 1.0), emissive_strength=3.8)
    mat_gold = make_pbr_mat("Mat_TakeoffGold", base_color=(1.0, 0.84, 0.10, 1.0), emissive_color=(1.0, 0.84, 0.10, 1.0), emissive_strength=3.6)
    mat_net = make_pbr_mat("Mat_WindNet", base_color=(0.06, 0.42, 0.88, 1.0), roughness=0.68, double_sided=True)
    mat_flood = make_pbr_mat("Mat_FloodLamp", base_color=(1.0, 0.98, 0.90, 1.0), emissive_color=(1.0, 0.96, 0.86, 1.0), emissive_strength=6.0)
    mat_crowd_a = make_pbr_mat("Mat_StandA", base_color=(0.11, 0.16, 0.28, 1.0), roughness=0.75)
    mat_crowd_b = make_pbr_mat("Mat_StandB", base_color=(0.18, 0.22, 0.36, 1.0), roughness=0.75)
    mat_mountain = make_pbr_mat("Mat_MountainPeak", base_color=(0.56, 0.68, 0.86, 1.0), roughness=0.84)

    build_inrun_track(col, mat_ice, mat_snow, mat_steel, mat_dark, mat_cyan, mat_red, mat_gold)
    build_landing_hill(col, mat_landing, mat_snow, mat_net, mat_steel, mat_dark, mat_flood, mat_crowd_a, mat_crowd_b, mat_mountain, mat_cyan)

    out_path = os.path.join(ASSETS_DIR, "stadium.glb")
    export_glb(out_path)
    return inspect_exported_scene("stadium.glb", out_path)


# ---------------------------------------------------------------------------
# Hero EEVEE Next RTX Preview & OGP Render
# ---------------------------------------------------------------------------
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


def add_light(name, ltype, loc, target, energy, color, size, col):
    ldata = bpy.data.lights.new(name, type=ltype)
    ldata.energy = energy
    ldata.color = color
    if ltype == 'AREA':
        ldata.size = size
    elif ltype == 'SUN':
        ldata.angle = math.radians(2.5)
    lobj = bpy.data.objects.new(name, ldata)
    lobj.location = loc
    direction = Vector(target) - Vector(loc)
    lobj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    link_obj(lobj, col)
    return lobj


def setup_hero_scene(res_x, res_y, samples=28):
    clear_scene()
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE_NEXT'
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.eevee.taa_render_samples = samples
    scene.view_settings.view_transform = 'AgX'
    for lk in ('AgX - Punchy', 'AgX - Medium High Contrast', 'None'):
        try:
            scene.view_settings.look = lk
            break
        except Exception:
            pass
    scene.view_settings.exposure = 0.20

    col = ensure_collection("HeroPreview")
    world = bpy.data.worlds.new("NightAlpineWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.035, 0.075, 0.19, 1.0)
        bg.inputs["Strength"].default_value = 0.95

    import_glb_as_root(os.path.join(ASSETS_DIR, "stadium.glb"), "StadiumRoot", col)
    _, gear_objs = import_glb_as_root(os.path.join(ASSETS_DIR, "skier_gear.glb"), "GearRoot", col)
    g_by = {o.name: o for o in gear_objs}

    _, prop_objs = import_glb_as_root(os.path.join(ASSETS_DIR, "props.glb"), "PropsRoot", col)
    p_by = {o.name: o for o in prop_objs}

    # Place finish area props at y = -99.2
    if "Sponsor_Wall" in p_by:
        p_by["Sponsor_Wall"].location = t2b(0.0, -99.2, -228.0)
    if "Broadcast_Booth" in p_by:
        p_by["Broadcast_Booth"].location = t2b(5.5, -99.2, -235.0)
    if "Jumbotron_Board" in p_by:
        p_by["Jumbotron_Board"].location = t2b(0.0, -99.2, -243.0)
    if "Aerial_Ring" in p_by:
        p_by["Aerial_Ring"].location = t2b(0.0, -6.5, -52.0)
    if "Glass_Shard" in p_by:
        p_by["Glass_Shard"].hide_render = True
    if "Snow_Chunk" in p_by:
        p_by["Snow_Chunk"].hide_render = True
    if "Giant_Snowball" in g_by:
        g_by["Giant_Snowball"].hide_render = True

    # Place V-style skis in foreground of jumper POV just off the takeoff lip!
    if "Ski_Left" in g_by:
        g_by["Ski_Left"].location = t2b(-0.42, 1.38, 1.25)
        g_by["Ski_Left"].rotation_euler = (math.radians(-16), math.radians(-10), math.radians(20))
    if "Ski_Right" in g_by:
        g_by["Ski_Right"].location = t2b(0.42, 1.38, 1.25)
        g_by["Ski_Right"].rotation_euler = (math.radians(-16), math.radians(10), math.radians(-20))

    add_light("AlpineSun", 'SUN', t2b(45, 90, 60), t2b(0, -40, -120), energy=2.4, color=(0.76, 0.88, 1.0), size=1.0, col=col)
    add_light("TakeoffGlow", 'AREA', t2b(0, 6.0, 2.0), t2b(0, 0.0, -4.0), energy=950, color=(1.0, 0.78, 0.36), size=4.0, col=col)
    add_light("HillKey1", 'AREA', t2b(-22, -10, -60), t2b(0, -35, -80), energy=12000, color=(0.40, 0.80, 1.0), size=14.0, col=col)
    add_light("HillKey2", 'AREA', t2b(22, -35, -135), t2b(0, -68, -145), energy=15000, color=(1.0, 0.90, 0.72), size=18.0, col=col)

    cdata = bpy.data.cameras.new("JumperPOV")
    cdata.lens = 20.0
    cdata.clip_end = 900.0
    cobj = bpy.data.objects.new("JumperPOV", cdata)
    cobj.location = t2b(0.0, 2.55, 4.2)
    direction = t2b(0.0, -28.0, -95.0) - cobj.location
    cobj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    link_obj(cobj, col)
    scene.camera = cobj
    return scene


def render_previews(preview_dir=None, ogp_path=None):
    if preview_dir:
        os.makedirs(preview_dir, exist_ok=True)
        scene = setup_hero_scene(1080, 720, samples=24)
        out_png = os.path.join(preview_dir, "preview_skijump_hero.png")
        scene.render.filepath = out_png
        bpy.ops.render.render(write_still=True)
        print(f"[RENDER] Saved hero preview: {out_png}")

        # Second shot: close-up of finish destruction area (Booth + Jumbotron + Giant Snowball)
        sb = bpy.data.objects.get("Giant_Snowball")
        if sb:
            sb.hide_render = False
            sb.location = t2b(-1.2, -97.0, -225.0)
            sb.scale = (2.1, 2.1, 2.1)
        cam = scene.camera
        cam.location = t2b(-3.8, -94.0, -214.0)
        d2 = t2b(1.5, -95.5, -238.0) - cam.location
        cam.rotation_euler = d2.to_track_quat('-Z', 'Y').to_euler()
        cam.data.lens = 24.0
        out_png2 = os.path.join(preview_dir, "preview_skijump_crash.png")
        scene.render.filepath = out_png2
        bpy.ops.render.render(write_still=True)
        print(f"[RENDER] Saved crash-zone preview: {out_png2}")

    if ogp_path:
        os.makedirs(os.path.dirname(ogp_path), exist_ok=True)
        scene = setup_hero_scene(1200, 630, samples=28)
        scene.render.filepath = ogp_path
        bpy.ops.render.render(write_still=True)
        print(f"[RENDER] Saved raw OGP render: {ogp_path}")


def main():
    preview_dir, ogp_path = parse_extra_args()
    print("=== Day 41 限界スキージャンプ 3D — Building Blender 4.5 PBR GLB Assets ===")
    reports = [
        build_skier_gear_asset(),
        build_props_asset(),
        build_stadium_asset(),
    ]
    total_kb = sum(r["size_kb"] for r in reports)
    total_tris = sum(r["tris"] for r in reports)
    print(f"=== TOTAL: {total_kb:.1f} KB ({total_kb / 1024.0:.2f} MB) | {total_tris} tris across 3 GLBs ===")
    if preview_dir or ogp_path:
        render_previews(preview_dir, ogp_path)


if __name__ == "__main__":
    main()
