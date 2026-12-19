"""
Day 35 "限界スウィッシュ 3D (SWISH BREAK 3D)"
==========================================================================
High-Craft Blender 4.5 PBR Asset Pipeline
Runs headlessly via:
    "C:\\Program Files\\Blender Foundation\\Blender 4.5\\blender.exe" --background --python scripts/blender/day35_basketball_assets.py -- --preview-dir <dir>

Generates 3 mobile-optimized glTF 2.0 binary (.glb) assets in games/day35-swish-break-3d/assets/:
  1. arena.glb      (~180-300 KB) — Arena_Court_Main (mirror maple parquet court, painted key/3pt lines,
                                    LED ribbon boards, lower bowl risers, cosmic roof trusses) +
                                    separate named node Overhead_Jumbotron at (0, 7.85, -6.80).
  2. hoop_gear.glb  (~130-220 KB) — Stanchion_Base, Backboard_Frame, Backboard_Glass (separate breakable
                                    mesh with 3D white shooter's square), Pro_Rim (origin at torus center),
                                    Gold_Rim (origin at torus center), Pro_Basketball (r=0.122m with
                                    physically sculpted 8-panel rib grooves + pebbled leather normal/albedo).
  3. props.glb      (~70-130 KB)  — Defender_Blocker (giant mechanical BLOCK foam hand),
                                    Courtside_VIP_Rig (8K broadcast camera + champagne table),
                                    Glass_Shard (beveled crystal shard for backboard shatter).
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
ASSETS_DIR = os.path.join(REPO_ROOT, "games", "day35-swish-break-3d", "assets")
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


def create_torus_xy(name, center_bl, major_r, minor_r, maj_segs, min_segs, col, mat=None):
    """Creates a horizontal torus in Three.js XZ plane -> in Blender XY plane!"""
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
            zz = minor_r * math.sin(th)
            ring.append(bm.verts.new((cx + rr * c_phi, cy + rr * s_phi, cz + zz)))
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


def create_quad_plane(name, corners_bl, col, mat=None, uvs=((0, 0), (1, 0), (1, 1), (0, 1))):
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()
    verts = [bm.verts.new(Vector(p)) for p in corners_bl]
    f = bm.faces.new(verts)
    for lp, uv in zip(f.loops, uvs):
        lp[uv_layer].uv = uv
    return mesh_from_bm(name, bm, col, mat=mat, smooth=False, recalc_normals=True)


def create_lathe_mesh(name, profile_rz, radial_segs, col, mat=None, cap_bottom=True, cap_top=True, offset=(0.0, 0.0, 0.0)):
    ox, oy, oz = offset
    bm = bmesh.new()
    rings = []
    for r, z in profile_rz:
        ring = []
        for j in range(radial_segs):
            ang = 2.0 * math.pi * j / radial_segs
            ring.append(bm.verts.new((ox + r * math.cos(ang), oy + r * math.sin(ang), oz + z)))
        rings.append(ring)
    uv_layer = bm.loops.layers.uv.verify()
    n_prof = len(profile_rz)
    for i in range(n_prof - 1):
        v0 = i / max(1, n_prof - 1)
        v1 = (i + 1) / max(1, n_prof - 1)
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
                bm.faces.new((rings[0][jn], rings[0][j], c))
            except ValueError:
                pass
    if cap_top and profile_rz[-1][0] > 1e-5:
        c = bm.verts.new((ox, oy, oz + profile_rz[-1][1]))
        for j in range(radial_segs):
            jn = (j + 1) % radial_segs
            try:
                bm.faces.new((rings[-1][j], rings[-1][jn], c))
            except ValueError:
                pass
    return mesh_from_bm(name, bm, col, mat=mat, smooth=True)


# ---------------------------------------------------------------------------
# Procedural Texture & PBR Helpers
# ---------------------------------------------------------------------------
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


FONT_5X7 = {
    'A': ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    'B': ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    'C': ["01111", "10000", "10000", "10000", "10000", "10000", "01111"],
    'D': ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    'E': ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    'G': ["01111", "10000", "10000", "10111", "10001", "10001", "01110"],
    'H': ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    'I': ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    'K': ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    'L': ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    'M': ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    'N': ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    'O': ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    'P': ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    'R': ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    'S': ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    'T': ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    'W': ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    'X': ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    '0': ["01110", "10011", "10101", "10101", "11001", "10001", "01110"],
    '1': ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    '3': ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    '4': ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    '5': ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    '8': ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    '9': ["01110", "10001", "10001", "01111", "00001", "00001", "01110"],
    '.': ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    '!': ["00100", "00100", "00100", "00100", "00100", "00000", "00100"],
    ' ': ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
    '-': ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
}


def draw_pixel_text(img_rgba, text, x0, y0, scale, color_rgb, glow_rgb=None):
    h, w, _ = img_rgba.shape
    c = np.array(color_rgb, dtype=np.float32)
    g = np.array(glow_rgb, dtype=np.float32) if glow_rgb is not None else None
    cur_x = x0
    for ch in text.upper():
        pat = FONT_5X7.get(ch, FONT_5X7[' '])
        for r, row in enumerate(pat):
            for col_i, bit in enumerate(row):
                if bit == '1':
                    px0 = cur_x + col_i * scale
                    py0 = y0 + r * scale
                    if g is not None:
                        ga, gb = max(0, px0 - scale // 2), min(w, px0 + scale + scale // 2)
                        yc, yd = max(0, py0 - scale // 2), min(h, py0 + scale + scale // 2)
                        img_rgba[yc:yd, ga:gb, :3] = np.clip(img_rgba[yc:yd, ga:gb, :3] + g * 0.35, 0.0, 1.0)
                    xa, xb = max(0, px0), min(w, px0 + scale)
                    ya, yb = max(0, py0), min(h, py0 + scale)
                    img_rgba[ya:yb, xa:xb, :3] = c
        cur_x += 6 * scale


def text_pixel_width(text, scale):
    return max(0, len(text) * 6 - 1) * scale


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
        export_image_quality=86,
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
        print(f"   - {oname}: {otris} tris | pivot_gl={piv_gl}")
    return {"label": label, "path": filepath, "size_kb": round(size_kb, 1), "tris": tris}


# ===========================================================================
# Procedural Textures: Maple Hardwood Court, Pebbled Basketball, LED Screens
# ===========================================================================
def basketball_seam_field(sx, sy, sz):
    """
    Returns minimum angular/surface distance [0..1] to the authentic 8-panel basketball black ribs:
      1) Horizontal equator ring: sy == 0
      2) Vertical meridian ring: sx == 0
      3) Classic figure-8 / horseshoe wrap curves on +Z and -Z hemispheres!
    """
    d_eq = np.abs(sy)
    d_mer = np.abs(sx)
    # Two symmetric C-lobes wrapping the ball
    # Parameterized as (sx^2 - 0.42)^2 + (sy * 0.88)^2 on front/back
    lobe_val = np.abs(np.hypot(sx * 1.18, sy * 0.84) - 0.76) + 0.22 * np.maximum(0.0, 0.28 - np.abs(sz))
    return np.minimum(np.minimum(d_eq, d_mer), lobe_val)


def build_basketball_textures():
    """512x512 Horween pebbled orange leather albedo + tangent-space normal map with deep black seams."""
    W, H = 512, 512
    u = np.linspace(0.0, 1.0, W, endpoint=False)[None, :]
    v = np.linspace(0.0, 1.0, H, endpoint=False)[:, None]

    phi = u * 2.0 * math.pi
    theta = v * math.pi  # row 0 = top pole (theta=0), row H-1 = bottom pole (theta=pi)

    sx = np.sin(theta) * np.cos(phi)
    sz = np.sin(theta) * np.sin(phi)
    sy = np.cos(theta)

    seam_d = basketball_seam_field(sx, sy, sz)
    seam_w = 0.030
    seam_mask = np.clip((seam_d - seam_w) / 0.010, 0.0, 1.0)  # 0 inside black rib, 1 on orange leather

    # High-frequency isotropic basketball pebble grain on 3D unit sphere (no UV pole stretching!)
    # Multi-octave cellular-like trigonometric pebble lattice
    f = 92.0
    p1 = np.sin(sx * f + 0.4) * np.sin(sy * f - 0.7) * np.sin(sz * f + 1.1)
    p2 = np.cos((sx * 0.8 + sz * 0.6) * f * 1.13) * np.cos((sy * 0.8 - sx * 0.6) * f * 1.13)
    pebble = np.clip(0.5 + 0.55 * p1 + 0.45 * p2, 0.0, 1.0)
    pebble_dome = np.power(pebble, 0.65)

    # Rich NBA deep burnt-orange leather + subtle warm highlight on each pebble dome
    leather_r = 0.88 + 0.10 * pebble_dome
    leather_g = 0.34 + 0.09 * pebble_dome
    leather_b = 0.05 + 0.04 * pebble_dome

    # Subtle gold pro-crest accent near front panel center (sx~0.35, sy~0.35, sz>0.7)
    crest_box = (np.abs(sx - 0.34) < 0.14) & (np.abs(sy - 0.28) < 0.055) & (sz > 0.75)
    leather_r = np.where(crest_box, 0.98, leather_r)
    leather_g = np.where(crest_box, 0.78, leather_g)
    leather_b = np.where(crest_box, 0.18, leather_b)

    # Matte black rubber channel ribs
    rib_r, rib_g, rib_b = 0.045, 0.045, 0.052
    albedo = np.ones((H, W, 4), dtype=np.float32)
    albedo[:, :, 0] = rib_r + (leather_r - rib_r) * seam_mask
    albedo[:, :, 1] = rib_g + (leather_g - rib_g) * seam_mask
    albedo[:, :, 2] = rib_b + (leather_b - rib_b) * seam_mask

    # Height map -> tangent-space normal map
    height = pebble_dome * 0.45 * seam_mask - (1.0 - seam_mask) * 1.15
    dh_du = np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)
    dh_dv = np.roll(height, 1, axis=0) - np.roll(height, -1, axis=0)
    strength = 2.4
    nx = -dh_du * strength
    ny = -dh_dv * strength
    nz = np.ones_like(nx)
    nlen = np.maximum(1e-6, np.sqrt(nx * nx + ny * ny + nz * nz))
    norm_img = np.ones((H, W, 4), dtype=np.float32)
    norm_img[:, :, 0] = 0.5 + 0.5 * (nx / nlen)
    norm_img[:, :, 1] = 0.5 + 0.5 * (ny / nlen)
    norm_img[:, :, 2] = 0.5 + 0.5 * (nz / nlen)

    alb_tex = pack_numpy_rgba("BasketballAlbedo", albedo, 'sRGB')
    nrm_tex = pack_numpy_rgba("BasketballNormal", norm_img, 'Non-Color')
    return alb_tex, nrm_tex


def build_court_texture():
    """
    512x512 NBA Championship Maple Hardwood Court Texture.
    Mapped over X in [-7.7, +7.7] (width=15.4m -> u in [0..1])
    and Three.js Z in [-10.5, +7.5] (length=18.0m -> row 0 = Z=-10.5 baseline end, row H-1 = Z=+7.5 shooter back).
    Main hoop center is at Three.js (0, 3.05, -6.80), baseline is at Z = -8.35!
    """
    W, H = 512, 512
    img = np.ones((H, W, 4), dtype=np.float32)

    u = np.linspace(0.0, 1.0, W)[None, :]
    v_row = np.linspace(0.0, 1.0, H)[:, None]

    # World coordinates in Three.js meters
    wx = (u - 0.5) * 15.4           # -7.7 .. +7.7
    wz = -10.5 + v_row * 18.0       # -10.5 (top) .. +7.5 (bottom)

    # 1. Golden honey-maple parquet strips (64 strips across width, staggered plank joints along Z)
    strip_f = (wx + 7.7) / 0.18
    strip_id = np.floor(strip_f)
    plank_z = np.floor((wz + 12.0 + (strip_id % 3) * 0.85) / 1.65)
    seed = np.sin(strip_id * 12.9898 + plank_z * 78.233) * 43758.5453
    rnd = seed - np.floor(seed)

    seam_x = np.minimum(strip_f - strip_id, 1.0 - (strip_f - strip_id)) < 0.06
    grain = 0.5 + 0.5 * np.sin(wz * 26.0 + rnd * 18.0)

    r = 0.80 + 0.13 * rnd - 0.04 * grain
    g = 0.56 + 0.11 * rnd - 0.04 * grain
    b = 0.30 + 0.08 * rnd - 0.03 * grain
    r = np.where(seam_x, r * 0.84, r)
    g = np.where(seam_x, g * 0.82, g)
    b = np.where(seam_x, b * 0.80, b)

    # 2. Outer court apron (outside sideline |wx| > 6.5 or behind baseline wz < -8.35)
    apron = (np.abs(wx) > 6.5) | (wz < -8.35)
    r = np.where(apron, 0.05, r)
    g = np.where(apron, 0.09, g)
    b = np.where(apron, 0.23, b)

    # 3. Painted Free-Throw Key ("The Paint"): |wx| <= 2.45, wz in [-8.35, -2.55]
    in_paint = (np.abs(wx) <= 2.45) & (wz >= -8.35) & (wz <= -2.55)
    # Rich royal blue-indigo key with subtle wood grain showing through
    r = np.where(in_paint, 0.08 + 0.04 * rnd, r)
    g = np.where(in_paint, 0.22 + 0.05 * rnd, g)
    b = np.where(in_paint, 0.58 + 0.06 * rnd, b)

    # Inner crimson-orange restricted arc under hoop (center (0, -6.80), radius 1.25m)
    dist_hoop = np.hypot(wx, wz - (-6.80))
    in_restr = (dist_hoop <= 1.25) & (wz >= -7.35)
    r = np.where(in_restr, 0.85, r)
    g = np.where(in_restr, 0.22, g)
    b = np.where(in_restr, 0.14, b)

    # 4. Crisp white 5cm court lines!
    lw = 0.075
    baseline = (np.abs(wz - (-8.35)) < lw) & (np.abs(wx) <= 6.55)
    sideline = (np.abs(np.abs(wx) - 6.50) < lw) & (wz >= -8.35)
    key_sides = (np.abs(np.abs(wx) - 2.45) < lw) & (wz >= -8.35) & (wz <= -2.55)
    ft_line = (np.abs(wz - (-2.55)) < lw) & (np.abs(wx) <= 2.50)
    ft_circle = np.abs( np.hypot(wx, wz - (-2.55)) - 1.80 ) < lw
    restr_line = (np.abs(dist_hoop - 1.25) < lw) & (wz >= -7.35)

    # NBA/FIBA 3-Point Arc (radius 6.75m around hoop (0, -6.80), straight corner lines at |wx|=6.05)
    arc_3pt = (np.abs(dist_hoop - 6.40) < lw) & (np.abs(wx) <= 5.95) & (wz >= -5.0)
    corner_3pt = (np.abs(np.abs(wx) - 5.95) < lw) & (wz >= -8.35) & (wz <= -4.40)

    white_lines = baseline | sideline | key_sides | ft_line | ft_circle | restr_line | arc_3pt | corner_3pt
    r = np.where(white_lines, 0.97, r)
    g = np.where(white_lines, 0.98, g)
    b = np.where(white_lines, 0.99, b)

    # Gold neon outer accent trim outside baseline
    gold_trim = (np.abs(wz - (-8.52)) < 0.05) & (np.abs(wx) <= 6.6)
    r = np.where(gold_trim, 1.0, r)
    g = np.where(gold_trim, 0.82, g)
    b = np.where(gold_trim, 0.18, b)

    img[:, :, 0] = r
    img[:, :, 1] = g
    img[:, :, 2] = b

    # Crisp baseline apron text "SWISH ARENA 3D"
    txt = "SWISH ARENA 3D"
    tw = text_pixel_width(txt, 3)
    draw_pixel_text(img, txt, (W - tw) // 2, 18, 3, (0.98, 0.85, 0.25), glow_rgb=(0.2, 0.8, 1.0))

    return pack_numpy_rgba("ArenaCourtAlbedo", img, 'sRGB')


def build_jumbotron_screen():
    """256x256 Emissive 4K Jumbotron LED screen texture."""
    W, H = 256, 256
    img = np.ones((H, W, 4), dtype=np.float32)
    v = np.linspace(0.0, 1.0, H)[:, None]
    u = np.linspace(0.0, 1.0, W)[None, :]
    img[:, :, 0] = 0.04 + 0.10 * np.exp(-((v - 0.5) / 0.4) ** 2)
    img[:, :, 1] = 0.08 + 0.18 * (1.0 - v)
    img[:, :, 2] = 0.24 + 0.34 * np.exp(-((u - 0.5) / 0.6) ** 2)

    scan = (np.arange(H) % 4 == 0).astype(np.float32)[:, None, None]
    img[:, :, :3] *= (1.0 - 0.16 * scan)

    # Gold & cyan neon frame
    img[6:12, 6:W - 6, :3] = (1.0, 0.82, 0.20)
    img[H - 12:H - 6, 6:W - 6, :3] = (0.15, 0.92, 1.0)
    img[6:H - 6, 6:12, :3] = (1.0, 0.82, 0.20)
    img[6:H - 6, W - 12:W - 6, :3] = (0.15, 0.92, 1.0)

    hdr = "GOD SWISH"
    draw_pixel_text(img, hdr, (W - text_pixel_width(hdr, 4)) // 2, 26, 4, (0.30, 0.96, 1.0))

    big = "0.00"
    draw_pixel_text(img, big, (W - text_pixel_width(big, 9)) // 2, 84, 9, (1.0, 0.88, 0.20), glow_rgb=(1.0, 0.42, 0.0))

    img[186:232, 42:W - 42, :3] = (0.90, 0.22, 0.12)
    sub = "10X TOWER"
    draw_pixel_text(img, sub, (W - text_pixel_width(sub, 3)) // 2, 198, 3, (1.0, 1.0, 1.0))
    return pack_numpy_rgba("JumbotronLED", img, 'sRGB')


def build_led_ribbon_texture():
    """512x64 Courtside LED Ribbon Board texture."""
    W, H = 512, 64
    img = np.ones((H, W, 4), dtype=np.float32)
    img[:, :, 0] = 0.05
    img[:, :, 1] = 0.08
    img[:, :, 2] = 0.22
    img[0:5, :, :3] = (1.0, 0.78, 0.15)
    img[H - 5:H, :, :3] = (0.15, 0.88, 1.0)
    msg = "SWISH BREAK 3D - 0.00MM GOD SWISH!"
    tw = text_pixel_width(msg, 2)
    draw_pixel_text(img, msg, max(8, (W - tw) // 2), 20, 2, (1.0, 0.90, 0.25), glow_rgb=(1.0, 0.35, 0.05))
    return pack_numpy_rgba("RibbonLED", img, 'sRGB')


# ===========================================================================
# 1. HOOP GEAR (hoop_gear.glb)
#    Stanchion_Base, Backboard_Frame, Backboard_Glass, Pro_Rim, Gold_Rim, Pro_Basketball
# ===========================================================================
def build_sculpted_basketball(col, mat_ball):
    """
    Creates an authentic 0.122m radius basketball at origin (0,0,0) with physically indented
    8-panel rib grooves so its silhouette & specular highlights read unmistakably as a pro basketball!
    """
    R = 0.122
    n_lat = 28
    n_lon = 44
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    rings = []
    for i in range(n_lat + 1):
        v_uv = i / n_lat  # 0 = top (+Y in Three.js -> +Z in Blender), 1 = bottom (-Z in Blender)
        theta = v_uv * math.pi
        sin_t, cos_t = math.sin(theta), math.cos(theta)
        ring = []
        for j in range(n_lon + 1):
            u_uv = j / n_lon
            phi = u_uv * 2.0 * math.pi
            # Three.js unit coords: sx = sin_t*cos(phi), sy = cos_t, sz = sin_t*sin(phi)
            sx = sin_t * math.cos(phi)
            sy = cos_t
            sz = sin_t * math.sin(phi)
            seam_d = float(basketball_seam_field(np.array(sx), np.array(sy), np.array(sz)))
            groove = max(0.0, 1.0 - seam_d / 0.032)
            rr = R * (1.0 - 0.024 * (groove ** 1.5))
            # Map Three.js (sx, sy, sz)*rr -> Blender t2b(sx*rr, sy*rr, sz*rr) = (sx*rr, -sz*rr, sy*rr)
            vert = bm.verts.new((sx * rr, -sz * rr, sy * rr))
            ring.append((vert, u_uv, 1.0 - v_uv))
        rings.append(ring)

    for i in range(n_lat):
        for j in range(n_lon):
            v00, u00, t00 = rings[i][j]
            v10, u10, t10 = rings[i][j + 1]
            v11, u11, t11 = rings[i + 1][j + 1]
            v01, u01, t01 = rings[i + 1][j]
            try:
                f = bm.faces.new((v00, v01, v11, v10))
                f.loops[0][uv_layer].uv = (u00, t00)
                f.loops[1][uv_layer].uv = (u01, t01)
                f.loops[2][uv_layer].uv = (u11, t11)
                f.loops[3][uv_layer].uv = (u10, t10)
            except ValueError:
                pass

    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    obj = mesh_from_bm("Pro_Basketball", bm, col, mat=mat_ball, smooth=True)
    obj.location = Vector((0.0, 0.0, 0.0))
    return obj


def build_rim_object(name, col, mat_rim, mat_hook):
    """
    Origin (0, 0, 0) = Exact center of the horizontal basketball rim torus!
    Major radius R = 0.235m, tube minor_r = 0.012m.
    Rear L-bracket extends from Three.js z = -0.235 back to z = -0.320 (where backboard sits).
    """
    parts = []
    # Main steel hoop ring
    parts.append(create_torus_xy(f"{name}_torus", t2b(0.0, 0.0, 0.0), 0.235, 0.012, 32, 12, col, mat=mat_rim))
    # Breakaway spring housing & mounting plate at back (Three.js z = -0.235 .. -0.320)
    parts.append(create_box(f"{name}_neck", (0.11, 0.085, 0.036), t2b(0.0, -0.012, -0.275), col, mat=mat_rim, bevel_w=0.005))
    parts.append(create_box(f"{name}_plate", (0.16, 0.022, 0.13), t2b(0.0, -0.035, -0.312), col, mat=mat_rim, bevel_w=0.004))
    parts.append(create_cylinder_between(f"{name}_braceL", t2b(-0.085, -0.01, -0.225), t2b(-0.055, -0.075, -0.308), 0.009, 0.009, 8, col, mat=mat_rim))
    parts.append(create_cylinder_between(f"{name}_braceR", t2b(0.085, -0.01, -0.225), t2b(0.055, -0.075, -0.308), 0.009, 0.009, 8, col, mat=mat_rim))
    # 12 net hook loops welded around underside of rim
    for k in range(12):
        ang = 2.0 * math.pi * k / 12.0
        hx = 0.232 * math.cos(ang)
        hz = 0.232 * math.sin(ang)
        parts.append(create_torus_xy(f"{name}_hk{k}", t2b(hx, -0.017, hz), 0.013, 0.0035, 8, 6, col, mat=mat_hook))
    return join_objects(parts, name, col, keep_location=Vector((0.0, 0.0, 0.0)))


def build_hoop_gear_asset():
    clear_scene()
    col = ensure_collection("HoopGear")

    ball_alb, ball_nrm = build_basketball_textures()
    mat_ball = make_pbr_material(
        "Mat_ProBasketball",
        metallic=0.02,
        roughness=0.40,
        albedo_img=ball_alb,
        normal_img=ball_nrm,
        normal_strength=1.25,
        coat_weight=0.22,
        coat_roughness=0.25,
    )
    mat_rim_orange = make_pbr_material(
        "Mat_ProRimOrange",
        base_color=(0.98, 0.22, 0.05, 1.0),
        metallic=0.42,
        roughness=0.22,
        coat_weight=0.65,
        coat_roughness=0.12,
    )
    mat_rim_gold = make_pbr_material(
        "Mat_GoldRim",
        base_color=(1.0, 0.80, 0.16, 1.0),
        metallic=0.88,
        roughness=0.16,
        emissive_color=(1.0, 0.60, 0.05, 1.0),
        emissive_strength=0.45,
    )
    mat_steel_dark = make_pbr_material("Mat_DarkSteel", base_color=(0.14, 0.16, 0.22, 1.0), metallic=0.82, roughness=0.28)
    mat_chrome = make_pbr_material("Mat_Chrome", base_color=(0.86, 0.89, 0.94, 1.0), metallic=0.94, roughness=0.14)
    mat_pad_blue = make_pbr_material("Mat_PadNavy", base_color=(0.07, 0.16, 0.44, 1.0), metallic=0.05, roughness=0.52)
    mat_led_gold = make_pbr_material(
        "Mat_ShotClockLED",
        base_color=(1.0, 0.35, 0.08, 1.0),
        emissive_color=(1.0, 0.28, 0.06, 1.0),
        emissive_strength=2.6,
    )
    mat_white_line = make_pbr_material(
        "Mat_ShooterWhite",
        base_color=(0.98, 0.99, 1.0, 1.0),
        roughness=0.22,
        emissive_color=(0.85, 0.94, 1.0, 1.0),
        emissive_strength=0.55,
    )
    mat_glass = make_pbr_material(
        "Mat_TemperedGlass",
        base_color=(0.68, 0.88, 0.98, 0.32),
        metallic=0.10,
        roughness=0.06,
        coat_weight=1.0,
        coat_roughness=0.03,
        alpha_blend=True,
        alpha_val=0.30,
        double_sided=True,
    )

    # 1. Pro_Basketball at (0,0,0)
    build_sculpted_basketball(col, mat_ball)

    # 2. Pro_Rim & Gold_Rim (both centered at (0,0,0)!)
    build_rim_object("Pro_Rim", col, mat_rim_orange, mat_chrome)
    build_rim_object("Gold_Rim", col, mat_rim_gold, mat_rim_gold)

    # 3. Backboard_Frame (local origin (0,0,0) = center of backboard front face!)
    # Width 1.84m (Three.js X), Height 1.08m (Three.js Y), Depth 0.06m (Three.js Z -> Blender Y)
    frame_parts = [
        # Top, Bottom, Left, Right outer metal frame bars (leaving clear glass window inside!)
        create_box("bb_top", (1.84, 0.06, 0.055), t2b(0.0, 0.515, -0.03), col, mat=mat_steel_dark, bevel_w=0.008),
        create_box("bb_bot", (1.84, 0.06, 0.055), t2b(0.0, -0.515, -0.03), col, mat=mat_steel_dark, bevel_w=0.008),
        create_box("bb_lft", (0.055, 0.06, 1.08), t2b(-0.895, 0.0, -0.03), col, mat=mat_steel_dark, bevel_w=0.008),
        create_box("bb_rgt", (0.055, 0.06, 1.08), t2b(0.895, 0.0, -0.03), col, mat=mat_steel_dark, bevel_w=0.008),
        # Lower safety foam padding along bottom & lower corners
        create_box("bb_pad_bot", (1.88, 0.09, 0.085), t2b(0.0, -0.54, -0.03), col, mat=mat_pad_blue, bevel_w=0.015),
        create_box("bb_pad_l", (0.085, 0.09, 0.34), t2b(-0.90, -0.40, -0.03), col, mat=mat_pad_blue, bevel_w=0.015),
        create_box("bb_pad_r", (0.085, 0.09, 0.34), t2b(0.90, -0.40, -0.03), col, mat=mat_pad_blue, bevel_w=0.015),
        # Top perimeter glowing shot-clock LED strip
        create_box("bb_led_top", (1.76, 0.025, 0.026), t2b(0.0, 0.548, -0.01), col, mat=mat_led_gold),
        # Rear mounting H-strut behind rim mount area (y = -0.33)
        create_box("bb_rear_hub", (0.34, 0.12, 0.26), t2b(0.0, -0.32, -0.10), col, mat=mat_steel_dark, bevel_w=0.01),
    ]
    join_objects(frame_parts, "Backboard_Frame", col, keep_location=Vector((0.0, 0.0, 0.0)))

    # 4. Backboard_Glass (separate mesh at exact same local origin (0,0,0) so it shatters cleanly!)
    # Rim center sits at local y = -0.33 relative to backboard center; shooter's square sits right above it:
    # Shooter's square: width 0.59m, height 0.45m, bottom edge at y = -0.28, top edge at y = +0.17
    sq_w, sq_h, sq_y, t_line = 0.59, 0.45, -0.055, 0.034
    glass_parts = [
        create_box("bb_glass_pane", (1.73, 0.024, 0.97), t2b(0.0, 0.0, -0.022), col, mat=mat_glass),
        # Crisp white Shooter's Square target box on front glass face
        create_box("sq_top", (sq_w, 0.010, t_line), t2b(0.0, sq_y + sq_h * 0.5, -0.008), col, mat=mat_white_line),
        create_box("sq_bot", (sq_w, 0.010, t_line), t2b(0.0, sq_y - sq_h * 0.5, -0.008), col, mat=mat_white_line),
        create_box("sq_lft", (t_line, 0.010, sq_h), t2b(-sq_w * 0.5 + t_line * 0.5, sq_y, -0.008), col, mat=mat_white_line),
        create_box("sq_rgt", (t_line, 0.010, sq_h), t2b(sq_w * 0.5 - t_line * 0.5, sq_y, -0.008), col, mat=mat_white_line),
        # Crisp white inner perimeter border lines
        create_box("bd_top", (1.68, 0.008, 0.024), t2b(0.0, 0.46, -0.009), col, mat=mat_white_line),
        create_box("bd_bot", (1.68, 0.008, 0.024), t2b(0.0, -0.46, -0.009), col, mat=mat_white_line),
        create_box("bd_lft", (0.024, 0.008, 0.94), t2b(-0.83, 0.0, -0.009), col, mat=mat_white_line),
        create_box("bd_rgt", (0.024, 0.008, 0.94), t2b(0.83, 0.0, -0.009), col, mat=mat_white_line),
    ]
    join_objects(glass_parts, "Backboard_Glass", col, keep_location=Vector((0.0, 0.0, 0.0)))

    # 5. Stanchion_Base (local origin (0,0,0) on floor at Three.js (0, 0, -8.55))
    # Reaches forward (+Z in Three.js) by +1.28m to meet rear of backboard at z = -7.27 (y = 3.06)
    st_parts = [
        create_box("st_floor_wt", (1.18, 1.55, 0.58), t2b(0.0, 0.29, -0.45), col, mat=mat_steel_dark, bevel_w=0.03),
        create_box("st_front_pad", (0.96, 0.65, 1.72), t2b(0.0, 0.86, 0.12), col, mat=mat_pad_blue, bevel_w=0.05),
        create_box("st_gold_stripe", (0.98, 0.67, 0.10), t2b(0.0, 1.38, 0.12), col, mat=mat_rim_gold, bevel_w=0.01),
        create_cylinder_between("st_main_boom", t2b(0.0, 1.55, 0.05), t2b(0.0, 3.12, 0.88), 0.125, 0.105, 12, col, mat=mat_steel_dark),
        create_cylinder_between("st_upper_arm", t2b(0.0, 3.08, 0.84), t2b(0.0, 3.06, 1.32), 0.095, 0.085, 12, col, mat=mat_steel_dark),
        create_cylinder_between("st_hyd_piston", t2b(0.0, 0.95, -0.20), t2b(0.0, 2.45, 0.55), 0.048, 0.038, 10, col, mat=mat_chrome),
    ]
    join_objects(st_parts, "Stanchion_Base", col, keep_location=Vector((0.0, 0.0, 0.0)))

    out_path = os.path.join(ASSETS_DIR, "hoop_gear.glb")
    export_glb(out_path)
    return inspect_exported_scene("hoop_gear.glb", out_path)


# ===========================================================================
# 2. PROPS (props.glb): Defender_Blocker, Courtside_VIP_Rig, Glass_Shard
# ===========================================================================
def build_props_asset():
    clear_scene()
    col = ensure_collection("Props")

    mat_red_foam = make_pbr_material(
        "Mat_BlockerFoam",
        base_color=(0.95, 0.12, 0.24, 1.0),
        roughness=0.38,
        emissive_color=(0.95, 0.08, 0.20, 1.0),
        emissive_strength=0.35,
    )
    mat_yellow = make_pbr_material("Mat_WarnGold", base_color=(1.0, 0.84, 0.16, 1.0), metallic=0.3, roughness=0.28)
    mat_carbon = make_pbr_material("Mat_Carbon", base_color=(0.10, 0.12, 0.16, 1.0), metallic=0.78, roughness=0.28)
    mat_lens = make_pbr_material("Mat_8KLens", base_color=(0.06, 0.20, 0.42, 1.0), metallic=0.85, roughness=0.05, coat_weight=1.0)
    mat_rec = make_pbr_material("Mat_RecRed", base_color=(1.0, 0.1, 0.1, 1.0), emissive_color=(1.0, 0.08, 0.12, 1.0), emissive_strength=3.5)
    mat_crystal = make_pbr_material(
        "Mat_GlassShard",
        base_color=(0.78, 0.94, 1.0, 1.0),
        metallic=0.25,
        roughness=0.06,
        emissive_color=(0.35, 0.78, 1.0, 1.0),
        emissive_strength=0.35,
        coat_weight=1.0,
    )

    # 1. Defender_Blocker (origin (0,0,0) at palm center! ~0.72m wide x 0.92m tall)
    blk_parts = [
        create_box("blk_palm", (0.48, 0.085, 0.44), t2b(0.0, -0.06, 0.0), col, mat=mat_red_foam, bevel_w=0.03),
        create_box("blk_badge", (0.38, 0.098, 0.13), t2b(0.0, -0.06, 0.0), col, mat=mat_yellow, bevel_w=0.01),
        create_cylinder_between("blk_wrist", t2b(0.0, -0.26, 0.0), t2b(0.0, -0.62, 0.0), 0.075, 0.055, 10, col, mat=mat_carbon),
    ]
    # 5 spread blocker fingers!
    finger_specs = [
        (-0.27, 0.04, -0.18, 0.24, 28),   # Thumb
        (-0.16, 0.16, -0.20, 0.34, 10),   # Index
        (-0.05, 0.18, -0.06, 0.38, 3),    # Middle
        (0.07, 0.17, 0.08, 0.35, -5),     # Ring
        (0.18, 0.14, 0.22, 0.29, -14),    # Pinky
    ]
    for idx, (x0, y0, x1, flen, _ang) in enumerate(finger_specs):
        p0 = t2b(x0, y0, 0.0)
        p1 = t2b(x0 + (x1 - x0) * 0.65, y0 + flen, 0.0)
        blk_parts.append(create_cylinder_between(f"blk_f{idx}", p0, p1, 0.046, 0.038, 10, col, mat=mat_red_foam))
    join_objects(blk_parts, "Defender_Blocker", col, keep_location=Vector((0.0, 0.0, 0.0)))

    # 2. Courtside_VIP_Rig (origin (0,0,0) on floor: 8K Cinema Camera on tripod + VIP Gold Champagne Table)
    vip_parts = [
        # Tripod legs
        create_cylinder_between("cam_leg1", t2b(-0.35, 0.0, 0.28), t2b(0.0, 1.05, 0.0), 0.025, 0.022, 8, col, mat=mat_carbon),
        create_cylinder_between("cam_leg2", t2b(0.35, 0.0, 0.28), t2b(0.0, 1.05, 0.0), 0.025, 0.022, 8, col, mat=mat_carbon),
        create_cylinder_between("cam_leg3", t2b(0.0, 0.0, -0.38), t2b(0.0, 1.05, 0.0), 0.025, 0.022, 8, col, mat=mat_carbon),
        # 8K Broadcast camera body + telephoto lens + matte box + REC light
        create_box("cam_body", (0.32, 0.52, 0.30), t2b(0.0, 1.24, -0.04), col, mat=mat_carbon, bevel_w=0.02),
        create_cylinder_between("cam_tele", t2b(0.0, 1.24, 0.20), t2b(0.0, 1.24, 0.56), 0.105, 0.135, 14, col, mat=mat_carbon),
        create_cylinder_between("cam_glass", t2b(0.0, 1.24, 0.54), t2b(0.0, 1.24, 0.57), 0.118, 0.118, 14, col, mat=mat_lens),
        create_box("cam_tally", (0.10, 0.06, 0.05), t2b(0.0, 1.43, 0.16), col, mat=mat_rec),
        # Adjacent VIP Champagne Table, Gold Bucket, Magnum Bottle & 2 Crystal Flutes at x = +0.72
        create_lathe_mesh("vip_tbl", [(0.0, 0.0), (0.26, 0.0), (0.05, 0.06), (0.045, 0.76), (0.38, 0.79), (0.38, 0.83), (0.0, 0.83)], 16, col, mat=mat_yellow, offset=t2b(0.72, 0.0, 0.0)),
        create_lathe_mesh("vip_bucket", [(0.0, 0.83), (0.10, 0.83), (0.14, 1.04), (0.125, 1.04), (0.09, 0.86)], 14, col, mat=mat_crystal, offset=t2b(0.72, 0.0, 0.0)),
        create_lathe_mesh("vip_bottle", [(0.0, 0.85), (0.055, 0.85), (0.055, 1.08), (0.022, 1.18), (0.025, 1.27), (0.0, 1.27)], 12, col, mat=mat_yellow, offset=t2b(0.72, 0.0, 0.0)),
        create_lathe_mesh("vip_flute1", [(0.0, 0.83), (0.04, 0.83), (0.008, 0.845), (0.008, 0.93), (0.036, 1.04), (0.032, 1.04), (0.006, 0.94)], 10, col, mat=mat_crystal, offset=t2b(0.50, 0.0, 0.14)),
        create_lathe_mesh("vip_flute2", [(0.0, 0.83), (0.04, 0.83), (0.008, 0.845), (0.008, 0.93), (0.036, 1.04), (0.032, 1.04), (0.006, 0.94)], 10, col, mat=mat_crystal, offset=t2b(0.93, 0.0, 0.14)),
    ]
    join_objects(vip_parts, "Courtside_VIP_Rig", col, keep_location=Vector((0.0, 0.0, 0.0)))

    # 3. Glass_Shard (irregular beveled crystal wedge at (0,0,0) for 48-shard backboard explosion!)
    bm = bmesh.new()
    pts = [
        t2b(0.00, 0.09, 0.00),
        t2b(-0.07, -0.04, 0.014),
        t2b(0.06, -0.07, 0.014),
        t2b(0.08, 0.03, -0.014),
        t2b(-0.05, 0.02, -0.014),
    ]
    for p in pts:
        bm.verts.new(p)
    bmesh.ops.convex_hull(bm, input=list(bm.verts))
    shard = mesh_from_bm("Glass_Shard", bm, col, mat=mat_crystal, smooth=False)
    apply_box_uv(shard, scale=4.0)
    shard.location = Vector((0.0, 0.0, 0.0))

    out_path = os.path.join(ASSETS_DIR, "props.glb")
    export_glb(out_path)
    return inspect_exported_scene("props.glb", out_path)


# ===========================================================================
# 3. ARENA (arena.glb): Arena_Court_Main + separate Overhead_Jumbotron
# ===========================================================================
def build_arena_asset():
    clear_scene()
    col = ensure_collection("Arena")

    court_alb = build_court_texture()
    jumbo_tex = build_jumbotron_screen()
    ribbon_tex = build_led_ribbon_texture()

    mat_court = make_pbr_material(
        "Mat_MapleCourt",
        metallic=0.04,
        roughness=0.17,
        albedo_img=court_alb,
        coat_weight=0.85,
        coat_roughness=0.08,
    )
    mat_dark_struct = make_pbr_material("Mat_ArenaDark", base_color=(0.05, 0.07, 0.14, 1.0), metallic=0.65, roughness=0.42)
    mat_riser = make_pbr_material("Mat_BowlRiser", base_color=(0.07, 0.10, 0.20, 1.0), metallic=0.35, roughness=0.55)
    mat_neon_cyan = make_pbr_material("Mat_NeonCyan", base_color=(0.15, 0.92, 1.0, 1.0), emissive_color=(0.12, 0.88, 1.0, 1.0), emissive_strength=3.2)
    mat_neon_gold = make_pbr_material("Mat_NeonGold", base_color=(1.0, 0.82, 0.18, 1.0), emissive_color=(1.0, 0.72, 0.10, 1.0), emissive_strength=2.8)
    mat_neon_orange = make_pbr_material("Mat_NeonOrange", base_color=(1.0, 0.34, 0.08, 1.0), emissive_color=(1.0, 0.28, 0.05, 1.0), emissive_strength=2.6)
    mat_ribbon = make_pbr_material("Mat_RibbonLED", albedo_img=ribbon_tex, emissive_img=ribbon_tex, emissive_strength=2.2, roughness=0.25)
    mat_jumbo_scr = make_pbr_material("Mat_JumbotronScreen", albedo_img=jumbo_tex, emissive_img=jumbo_tex, emissive_strength=2.4, roughness=0.18)

    arena_parts = []

    # 1. Championship Maple Hardwood Floor Quad: Three.js X in [-7.7..+7.7], Z in [-10.5..+7.5], Y = 0.0
    # Note: In build_court_texture, row 0 (top -> Blender UV v=1) is Z=-10.5, row H-1 (Blender UV v=0) is Z=+7.5
    court_quad = create_quad_plane(
        "court_floor",
        [
            t2b(-7.7, 0.0, 7.5),
            t2b(7.7, 0.0, 7.5),
            t2b(7.7, 0.0, -10.5),
            t2b(-7.7, 0.0, -10.5),
        ],
        col,
        mat=mat_court,
        uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)),
    )
    arena_parts.append(court_quad)
    # Outer dark arena subfloor slab extending deeper so camera never sees void
    arena_parts.append(create_box("subfloor", (28.0, 28.0, 0.12), t2b(0.0, -0.065, -3.0), col, mat=mat_dark_struct))

    # 2. Courtside LED Advertising / Scoreboard Barriers along back baseline & side baselines
    arena_parts.append(create_box("led_back_wall", (14.6, 0.28, 0.96), t2b(0.0, 0.48, -10.2), col, mat=mat_dark_struct, bevel_w=0.02))
    arena_parts.append(
        create_quad_plane(
            "led_back_face",
            [t2b(-7.1, 0.10, -10.04), t2b(7.1, 0.10, -10.04), t2b(7.1, 0.88, -10.04), t2b(-7.1, 0.88, -10.04)],
            col,
            mat=mat_ribbon,
            uvs=((0.0, 0.0), (2.0, 0.0), (2.0, 1.0), (0.0, 1.0)),
        )
    )
    # Side courtside barriers
    for sx in (-1.0, 1.0):
        arena_parts.append(create_box(f"side_wall_{sx}", (0.30, 16.5, 0.88), t2b(sx * 7.55, 0.44, -2.0), col, mat=mat_dark_struct, bevel_w=0.02))
        arena_parts.append(create_box(f"side_neon_{sx}", (0.08, 16.2, 0.07), t2b(sx * 7.38, 0.84, -2.0), col, mat=(mat_neon_cyan if sx < 0 else mat_neon_orange)))

    # 3. Tiered Lower & Upper Stadium Bowl Risers + Arena Structural Columns (behind baseline z = -11..-19.5)
    for tier in range(9):
        ty = 1.05 + tier * 1.02
        tz = -11.2 - tier * 1.05
        tw = 17.0 + tier * 1.6
        arena_parts.append(create_box(f"bowl_back_{tier}", (tw, 1.12, 0.92), t2b(0.0, ty, tz), col, mat=mat_riser, bevel_w=0.02))
        if tier in (1, 4, 7):
            nmat = mat_neon_cyan if tier == 1 else (mat_neon_gold if tier == 4 else mat_neon_orange)
            arena_parts.append(create_box(f"bowl_strip_{tier}", (tw - 0.4, 0.08, 0.08), t2b(0.0, ty + 0.46, tz + 0.56), col, mat=nmat))

    for col_x in (-9.5, -4.8, 4.8, 9.5):
        arena_parts.append(create_box(f"arena_pillar_{col_x}", (0.55, 0.55, 11.2), t2b(col_x, 5.6, -19.8), col, mat=mat_dark_struct))
        arena_parts.append(create_box(f"pillar_led_{col_x}", (0.10, 0.10, 10.6), t2b(col_x, 5.6, -19.48), col, mat=mat_neon_cyan))

    # Side stadium tiers framing peripheral FOV
    for sx in (-1.0, 1.0):
        for tier in range(3):
            ty = 1.0 + tier * 1.05
            tx = sx * (8.4 + tier * 1.2)
            arena_parts.append(create_box(f"bowl_side_{sx}_{tier}", (1.15, 17.5, 0.95), t2b(tx, ty, -2.5), col, mat=mat_riser))

    # 4. Dramatic Overhead Arena Trusses & Stadium Light Banks (high at y = 10.8m so 10-Ring Tower fits cleanly below!)
    for az in (-9.5, -5.2, -0.8):
        arena_parts.append(create_box(f"truss_beam_{az}", (18.5, 0.36, 0.38), t2b(0.0, 11.2, az), col, mat=mat_dark_struct))
        arena_parts.append(create_box(f"truss_glow_{az}", (14.0, 0.12, 0.10), t2b(0.0, 10.98, az), col, mat=mat_neon_cyan))
        for lx in (-5.6, -2.8, 2.8, 5.6):
            arena_parts.append(create_box(f"spot_pod_{az}_{lx}", (0.68, 0.32, 0.24), t2b(lx, 10.85, az), col, mat=mat_neon_gold))

    join_objects(arena_parts, "Arena_Court_Main", col, keep_location=Vector((0.0, 0.0, 0.0)))

    # 5. Separate Named Node: Overhead_Jumbotron at Three.js (0.0, 8.65, -6.80)
    jb_center = t2b(0.0, 8.65, -6.80)
    jb_parts = [
        create_box("jb_core", (3.10, 2.10, 1.66), jb_center, col, mat=mat_dark_struct, bevel_w=0.05),
        create_box("jb_top_bar_f", (3.22, 0.10, 0.10), jb_center + t2b(0.0, 0.82, 1.06), col, mat=mat_neon_gold),
        create_box("jb_bot_bar_f", (3.22, 0.10, 0.10), jb_center + t2b(0.0, -0.82, 1.06), col, mat=mat_neon_cyan),
        create_box("jb_bot_bar_l", (0.10, 2.20, 0.10), jb_center + t2b(-1.56, -0.82, 0.0), col, mat=mat_neon_cyan),
        create_box("jb_bot_bar_r", (0.10, 2.20, 0.10), jb_center + t2b(1.56, -0.82, 0.0), col, mat=mat_neon_cyan),
        create_box("jb_cable_l", (0.08, 0.08, 2.40), jb_center + t2b(-1.10, 1.95, 0.0), col, mat=mat_dark_struct),
        create_box("jb_cable_r", (0.08, 0.08, 2.40), jb_center + t2b(1.10, 1.95, 0.0), col, mat=mat_dark_struct),
        create_quad_plane(
            "jb_front_led",
            [
                jb_center + t2b(-1.42, -0.70, 1.07),
                jb_center + t2b(1.42, -0.70, 1.07),
                jb_center + t2b(1.42, 0.70, 1.07),
                jb_center + t2b(-1.42, 0.70, 1.07),
            ],
            col,
            mat=mat_jumbo_scr,
            uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)),
        ),
    ]
    join_objects(jb_parts, "Overhead_Jumbotron", col, keep_location=jb_center)

    out_path = os.path.join(ASSETS_DIR, "arena.glb")
    export_glb(out_path)
    return inspect_exported_scene("arena.glb", out_path)


# ===========================================================================
# Hero EEVEE Next RTX Preview Render (1st-Person Shooter POV Verification)
# ===========================================================================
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
    lobj = bpy.data.objects.new(name, ldata)
    lobj.location = loc
    direction = Vector(target) - Vector(loc)
    lobj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    link_obj(lobj, col)
    return lobj


def render_basketball_hero_preview(preview_dir):
    os.makedirs(preview_dir, exist_ok=True)
    clear_scene()
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE_NEXT'
    scene.render.resolution_x = 1080
    scene.render.resolution_y = 1440
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.eevee.taa_render_samples = 36
    scene.view_settings.view_transform = 'AgX'
    for lk in ('AgX - Punchy', 'AgX - Medium High Contrast', 'None'):
        try:
            scene.view_settings.look = lk
            break
        except Exception:
            pass
    scene.view_settings.exposure = 0.25

    col = ensure_collection("HeroPreview")

    world = bpy.data.worlds.new("ArenaWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.015, 0.025, 0.07, 1.0)
        bg.inputs["Strength"].default_value = 0.65

    import_glb_as_root(os.path.join(ASSETS_DIR, "arena.glb"), "ArenaRoot", col)
    _, gear_objs = import_glb_as_root(os.path.join(ASSETS_DIR, "hoop_gear.glb"), "GearRoot", col)
    g_by = {o.name: o for o in gear_objs}

    if "Stanchion_Base" in g_by:
        g_by["Stanchion_Base"].location = t2b(0.0, 0.0, -8.55)
    if "Backboard_Frame" in g_by:
        g_by["Backboard_Frame"].location = t2b(0.0, 3.38, -7.12)
    if "Backboard_Glass" in g_by:
        g_by["Backboard_Glass"].location = t2b(0.0, 3.38, -7.12)
    if "Pro_Rim" in g_by:
        g_by["Pro_Rim"].location = t2b(0.0, 3.05, -6.80)
    if "Gold_Rim" in g_by:
        g_by["Gold_Rim"].location = t2b(0.0, 3.72, -6.80)
    if "Pro_Basketball" in g_by:
        b = g_by["Pro_Basketball"]
        b.location = t2b(0.10, 1.52, 0.35)
        b.rotation_euler = (math.radians(22), math.radians(-18), math.radians(15))

    _, prop_objs = import_glb_as_root(os.path.join(ASSETS_DIR, "props.glb"), "PropsRoot", col)
    p_by = {o.name: o for o in prop_objs}
    if "Defender_Blocker" in p_by:
        p_by["Defender_Blocker"].location = t2b(-0.68, 2.75, -4.5)
    if "Courtside_VIP_Rig" in p_by:
        p_by["Courtside_VIP_Rig"].location = t2b(2.65, 0.0, -8.1)
    if "Glass_Shard" in p_by:
        p_by["Glass_Shard"].hide_render = True

    add_light("HoopKey", 'AREA', t2b(0.0, 6.2, -4.0), t2b(0.0, 3.05, -6.8), energy=680, color=(1.0, 0.96, 0.88), size=3.2, col=col)
    add_light("CyanSide", 'AREA', t2b(-4.5, 5.0, -3.5), t2b(0.0, 1.5, -6.0), energy=360, color=(0.20, 0.88, 1.0), size=2.8, col=col)
    add_light("WarmSide", 'AREA', t2b(4.5, 5.0, -3.5), t2b(0.0, 1.5, -6.0), energy=340, color=(1.0, 0.42, 0.15), size=2.8, col=col)
    add_light("BallKey", 'AREA', t2b(0.9, 2.3, 1.8), t2b(0.1, 1.52, 0.35), energy=95, color=(1.0, 0.95, 0.88), size=1.2, col=col)

    cdata = bpy.data.cameras.new("ShooterPOV")
    cdata.lens = 24.0
    cdata.clip_end = 120.0
    cobj = bpy.data.objects.new("ShooterPOV", cdata)
    cobj.location = t2b(0.0, 1.78, 1.65)
    direction = t2b(0.0, 3.15, -6.80) - cobj.location
    cobj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    link_obj(cobj, col)
    scene.camera = cobj

    out_png = os.path.join(preview_dir, "preview_basketball_hero.png")
    scene.render.filepath = out_png
    bpy.ops.render.render(write_still=True)
    print(f"[RENDER] Saved basketball POV hero preview: {out_png}")


def main():
    preview_dir = parse_extra_args()
    print("=== Day 35 限界スウィッシュ 3D — Building Blender 4.5 PBR GLB Assets ===")
    reports = [
        build_hoop_gear_asset(),
        build_props_asset(),
        build_arena_asset(),
    ]
    total_kb = sum(r["size_kb"] for r in reports)
    total_tris = sum(r["tris"] for r in reports)
    print(f"=== TOTAL: {total_kb:.1f} KB ({total_kb / 1024.0:.2f} MB) | {total_tris} tris across 3 GLBs ===")
    if preview_dir:
        render_basketball_hero_preview(preview_dir)


if __name__ == "__main__":
    main()
