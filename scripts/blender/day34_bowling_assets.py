"""
Day 34 "STRIKE BREAK 3D" (一人称3D・バナナ魔球＆100本ピン爆砕ボウリング)
==========================================================================
High-Craft Blender 4.5 PBR Asset Pipeline
Runs headlessly via:
    "C:\\Program Files\\Blender Foundation\\Blender 4.5\\blender.exe" --background --python scripts/blender/day34_bowling_assets.py -- --preview-dir <dir>

Generates 3 mobile-optimized glTF 2.0 binary (.glb) assets in games/day34-strike-break-3d/assets/:
  1. alley.glb        (~220-340 KB) — Origin at Foul Line center (0, 0, 0).
                                      Maple wood oiled lane (z=+3.5..-18.5), metallic gutters,
                                      neon cyan/magenta side rails, cosmic overhead arches,
                                      ball return rack, illuminated pinsetter back mask,
                                      and separate named node Overhead_TV at (0, 3.25, -8.2).
  2. bowling_gear.glb (~95-150 KB)  — Pro_Pin (y=0..0.381), Crystal_Pin (y=0..0.381),
                                      Pro_Ball (r=0.145, swirled urethane marble + 3 finger holes).
  3. props.glb        (~70-120 KB)  — Hazard_Bumper (y=0), VIP_Champagne_Tower (y=0).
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
ASSETS_DIR = os.path.join(REPO_ROOT, "games", "day34-strike-break-3d", "assets")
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
    """Join objects into one mesh while keeping object origin at keep_location (Blender coords)."""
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


def create_quad_plane(name, corners_bl, col, mat=None, uvs=((0, 0), (1, 0), (1, 1), (0, 1))):
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()
    verts = [bm.verts.new(Vector(p)) for p in corners_bl]
    f = bm.faces.new(verts)
    for lp, uv in zip(f.loops, uvs):
        lp[uv_layer].uv = uv
    return mesh_from_bm(name, bm, col, mat=mat, smooth=False, recalc_normals=False)


def create_lathe_mesh(name, profile_rz, radial_segs, col, mat=None, cap_bottom=True, cap_top=True, uv_v_scale=1.0, offset=(0.0, 0.0, 0.0), smooth=True):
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
    return mesh_from_bm(name, bm, col, mat=mat, smooth=smooth)


# ---------------------------------------------------------------------------
# Procedural Texture & Packed Image Helpers
# ---------------------------------------------------------------------------
def pack_numpy_rgba(name, arr_rgba, colorspace='sRGB'):
    """arr_rgba: float32 numpy array (H, W, 4) in [0..1], row 0 = TOP (flipped for Blender)."""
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


# Compact 5x7 pixel font for crisp emissive signage without external font dependencies
FONT_5X7 = {
    'A': ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    'B': ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    'C': ["01111", "10000", "10000", "10000", "10000", "10000", "01111"],
    'D': ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    'E': ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    'F': ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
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
    'U': ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    'V': ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    'X': ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    '0': ["01110", "10011", "10101", "10101", "11001", "10001", "01110"],
    '1': ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    '2': ["01110", "10001", "00001", "00110", "01000", "10000", "11111"],
    '3': ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    '4': ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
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
# Procedural Textures for Alley, Pins, Ball, TV, Props
# ===========================================================================
def build_lane_texture():
    """512x512 maple lane planks + red foul line + approach dots + 7 dark arrows + neon edge accents."""
    W, H = 512, 512
    img = np.ones((H, W, 4), dtype=np.float32)

    u = np.linspace(0.0, 1.0, W)[None, :]
    # v=0 is TOP of array = pin deck end (z = -18.5); v=1 is BOTTOM = approach end (z = +3.5)
    v = np.linspace(0.0, 1.0, H)[:, None]

    # 39 USBC maple boards across lane width
    board_f = u * 39.0
    board_id = np.floor(board_f)
    board_edge = np.minimum(board_f - board_id, 1.0 - (board_f - board_id))
    seam = (board_edge < 0.08).astype(np.float32)

    # Pseudo-random warm honey-maple plank tone per board + subtle wood grain
    rng_board = np.sin(board_id * 12.9898 + 4.1414) * 43758.5453
    rng_board = rng_board - np.floor(rng_board)
    grain = 0.5 + 0.5 * np.sin(v * 95.0 + rng_board * 40.0 + np.sin(board_f * 18.0) * 1.4)

    base_r = 0.80 + 0.13 * rng_board - 0.04 * grain
    base_g = 0.59 + 0.11 * rng_board - 0.04 * grain
    base_b = 0.34 + 0.08 * rng_board - 0.03 * grain

    # Subtle dark synthetic oil sheen darkening toward the middle-left/right tracks
    oil_mask = np.clip((v - 0.25) / 0.55, 0.0, 1.0) * np.clip((0.86 - v) / 0.25, 0.0, 1.0)
    oil_glow = np.exp(-((u - 0.5) / 0.34) ** 2) * oil_mask * 0.08
    base_r = base_r * (1.0 - seam * 0.22) + oil_glow * 0.45
    base_g = base_g * (1.0 - seam * 0.24) + oil_glow * 0.65
    base_b = base_b * (1.0 - seam * 0.28) + oil_glow * 1.25

    # Cosmic cyan/magenta edge neon tint bleeding onto boards 1-2 and 38-39
    left_bleed = np.exp(-(u / 0.055) ** 2)
    right_bleed = np.exp(-((1.0 - u) / 0.055) ** 2)
    base_r = base_r * (1.0 - right_bleed * 0.35) + right_bleed * 0.60
    base_g = base_g * (1.0 - left_bleed * 0.18) + left_bleed * 0.65
    base_b = base_b + left_bleed * 0.80 + right_bleed * 0.65

    # Faint neon lane-guide dots at foul line approach (z ~ +0.2 .. +3.5 -> v ~ 0.84 .. 1.0)
    # Approach starts at z = +3.5 (v = 1.0), foul line at z = 0.0 (v = 18.5 / 22.0 = 0.841), pins at z = -18.5 (v = 0.0)
    v_foul = 18.5 / 22.0
    foul_band = np.abs(v - v_foul) < 0.0028
    base_r = np.where(foul_band, 0.96, base_r)
    base_g = np.where(foul_band, 0.09, base_g)
    base_b = np.where(foul_band, 0.20, base_b)

    # Dark crisp foul line accent outline
    foul_edge = (np.abs(v - v_foul) >= 0.0028) & (np.abs(v - v_foul) < 0.0042)
    base_r = np.where(foul_edge, 0.06, base_r)
    base_g = np.where(foul_edge, 0.06, base_g)
    base_b = np.where(foul_edge, 0.08, base_b)

    # Pin deck darker slate/maple triangle zone hint (v < 0.09)
    deck_fade = np.clip((0.085 - v) / 0.085, 0.0, 1.0)
    base_r = base_r * (1.0 - deck_fade * 0.18)
    base_g = base_g * (1.0 - deck_fade * 0.12)
    base_b = base_b * (1.0 - deck_fade * 0.02) + deck_fade * 0.08

    img[:, :, 0] = np.clip(base_r, 0.0, 1.0)
    img[:, :, 1] = np.clip(base_g, 0.0, 1.0)
    img[:, :, 2] = np.clip(base_b, 0.0, 1.0)
    img[:, :, 3] = 1.0

    # Draw 7 classic triangular targeting arrows around z = -4.2..-4.8 (v ~ 0.62..0.65)
    arrow_boards = [5, 10, 15, 20, 25, 30, 35]
    for bi in arrow_boards:
        cx = int((bi - 0.5) / 39.0 * W)
        dist_from_mid = abs(bi - 20) // 5
        cy = int((v_foul - 0.19 - (3 - dist_from_mid) * 0.018) * H)
        aw, ah = 8, 26
        for dy in range(ah):
            half_w = int(aw * (dy / ah))
            py = cy + dy
            if 0 <= py < H:
                xa, xb = max(0, cx - half_w), min(W, cx + half_w + 1)
                img[py, xa:xb, :3] = (0.10, 0.12, 0.18) if dist_from_mid != 0 else (0.04, 0.85, 0.98)

    # Rangefinder approach dots (5 dots near z = +0.5 and +2.2)
    for vz in (v_foul + 0.024, v_foul + 0.095):
        py = int(vz * H)
        for bi in (10, 15, 20, 25, 30):
            px = int((bi - 0.5) / 39.0 * W)
            yy, xx = np.ogrid[max(0, py - 4):min(H, py + 5), max(0, px - 4):min(W, px + 5)]
            mask = (xx - px) ** 2 + (yy - py) ** 2 <= 14
            sub = img[max(0, py - 4):min(H, py + 5), max(0, px - 4):min(W, px + 5), :3]
            sub[mask] = (0.10, 0.12, 0.16)

    # Pin spot markers (10 crisp dots near pin deck v ~ 0.02..0.06)
    for row in range(4):
        z_pin = -17.3 - row * 0.27
        vp = (z_pin + 18.5) / 22.0
        py = int(vp * H)
        for k in range(row + 1):
            x_norm = 0.5 + (k - row * 0.5) * 0.17
            px = int(x_norm * W)
            yy, xx = np.ogrid[max(0, py - 4):min(H, py + 5), max(0, px - 4):min(W, px + 5)]
            mask = (xx - px) ** 2 + (yy - py) ** 2 <= 12
            sub = img[max(0, py - 4):min(H, py + 5), max(0, px - 4):min(W, px + 5), :3]
            sub[mask] = (0.04, 0.85, 0.98)

    return pack_numpy_rgba("LaneWoodAlbedo", img, 'sRGB')


def build_pinsetter_banner_texture():
    W, H = 512, 160
    img = np.zeros((H, W, 4), dtype=np.float32)
    v = np.linspace(0.0, 1.0, H)[:, None]
    u = np.linspace(0.0, 1.0, W)[None, :]
    img[:, :, 0] = 0.03 + 0.08 * np.exp(-((u - 0.5) / 0.55) ** 2)
    img[:, :, 1] = 0.05 + 0.12 * (1.0 - v)
    img[:, :, 2] = 0.14 + 0.22 * np.exp(-((u - 0.5) / 0.6) ** 2)
    img[:, :, 3] = 1.0

    # Neon top & bottom border strips
    img[6:14, :, :3] = (0.08, 0.92, 1.0)
    img[H - 14:H - 6, :, :3] = (1.0, 0.15, 0.65)
    # Subtle side chevrons
    for s in range(4):
        ox = 14 + s * 16
        for y in range(28, H - 28):
            d = abs(y - H // 2) // 3
            if ox + d < W:
                img[y, ox + d:ox + d + 5, :3] = (0.12, 0.88, 1.0)
                img[y, W - ox - d - 5:W - ox - d, :3] = (1.0, 0.2, 0.7)

    txt = "STRIKE BREAK 3D"
    sc = 4
    tw = text_pixel_width(txt, sc)
    draw_pixel_text(img, txt, (W - tw) // 2, 56, sc, (1.0, 0.95, 0.35), glow_rgb=(1.0, 0.55, 0.05))
    sub = "MAX 100 PINS"
    sc2 = 2
    sw = text_pixel_width(sub, sc2)
    draw_pixel_text(img, sub, (W - sw) // 2, 108, sc2, (0.30, 0.96, 1.0))
    return pack_numpy_rgba("PinsetterBanner", img, 'sRGB')


def build_overhead_tv_texture():
    W, H = 512, 256
    img = np.zeros((H, W, 4), dtype=np.float32)
    v = np.linspace(0.0, 1.0, H)[:, None]
    u = np.linspace(0.0, 1.0, W)[None, :]
    img[:, :, 0] = 0.02 + 0.06 * np.exp(-((v - 0.5) / 0.45) ** 2)
    img[:, :, 1] = 0.08 + 0.16 * (1.0 - v)
    img[:, :, 2] = 0.20 + 0.30 * np.exp(-((u - 0.5) / 0.65) ** 2)
    img[:, :, 3] = 1.0

    # Broadcast grid scanlines
    scan = (np.arange(H) % 4 == 0).astype(np.float32)[:, None, None]
    img[:, :, :3] *= (1.0 - 0.14 * scan)

    # Frame outline
    img[6:12, 6:W - 6, :3] = (0.12, 0.96, 1.0)
    img[H - 12:H - 6, 6:W - 6, :3] = (0.12, 0.96, 1.0)
    img[6:H - 6, 6:12, :3] = (0.12, 0.96, 1.0)
    img[6:H - 6, W - 12:W - 6, :3] = (0.12, 0.96, 1.0)

    # Header bar
    img[18:54, 18:W - 18, :3] = (0.04, 0.14, 0.32)
    hdr = "STRIKE 4K"
    tw = text_pixel_width(hdr, 3)
    draw_pixel_text(img, hdr, (W - tw) // 2, 26, 3, (0.35, 0.96, 1.0))

    # Big golden "300" center display
    big = "300"
    bw = text_pixel_width(big, 12)
    draw_pixel_text(img, big, (W - bw) // 2, 76, 12, (1.0, 0.90, 0.22), glow_rgb=(1.0, 0.45, 0.0))

    # Bottom status pill
    img[188:234, 60:W - 60, :3] = (0.85, 0.12, 0.35)
    bt = "X-X-X PRO"
    btw = text_pixel_width(bt, 3)
    draw_pixel_text(img, bt, (W - btw) // 2, 200, 3, (1.0, 1.0, 1.0))
    return pack_numpy_rgba("OverheadTVScreen", img, 'sRGB')


def build_pin_texture():
    """256x256 glossy white lacquer bowling pin texture with double crimson neck stripes + gold collar."""
    W, H = 256, 256
    img = np.ones((H, W, 4), dtype=np.float32)
    # v_blender=0 bottom, v_blender=1 top -> in array row 0 is TOP (v_blender=1)
    v_top = np.linspace(1.0, 0.0, H)[:, None]
    # Crisp ivory-white maple lacquer base with subtle vertical sheen variation
    img[:, :, 0] = 0.96 - 0.03 * (1.0 - v_top)
    img[:, :, 1] = 0.95 - 0.04 * (1.0 - v_top)
    img[:, :, 2] = 0.93 - 0.05 * (1.0 - v_top)

    # Bottom dark wear ring (v < 0.06)
    base_ring = v_top < 0.055
    img[:, :, 0] = np.where(base_ring, 0.22, img[:, :, 0])
    img[:, :, 1] = np.where(base_ring, 0.20, img[:, :, 1])
    img[:, :, 2] = np.where(base_ring, 0.24, img[:, :, 2])

    # Double bold crimson neck stripes (v around 0.65..0.77)
    s1 = (v_top >= 0.635) & (v_top <= 0.688)
    s2 = (v_top >= 0.722) & (v_top <= 0.772)
    red_mask = s1 | s2
    img[:, :, 0] = np.where(red_mask, 0.92, img[:, :, 0])
    img[:, :, 1] = np.where(red_mask, 0.08, img[:, :, 1])
    img[:, :, 2] = np.where(red_mask, 0.14, img[:, :, 2])

    # Crisp gold accent pin-stripes flanking the red bands
    gold = ((v_top >= 0.625) & (v_top < 0.635)) | ((v_top > 0.772) & (v_top <= 0.782))
    img[:, :, 0] = np.where(gold, 0.98, img[:, :, 0])
    img[:, :, 1] = np.where(gold, 0.76, img[:, :, 1])
    img[:, :, 2] = np.where(gold, 0.16, img[:, :, 2])

    img[:, :, 3] = 1.0
    return pack_numpy_rgba("ProPinAlbedo", img, 'sRGB')


def build_ball_texture():
    """512x512 cobalt-violet-gold swirled urethane bowling ball texture (equirectangular)."""
    W, H = 512, 512
    u = np.linspace(0.0, 1.0, W, endpoint=False)[None, :]
    v = np.linspace(0.0, 1.0, H, endpoint=False)[:, None]

    phi = u * 2.0 * math.pi
    theta = (1.0 - v) * math.pi
    sx = np.sin(theta) * np.cos(phi)
    sy = np.sin(theta) * np.sin(phi)
    sz = np.cos(theta)

    # Organic swirling reactive urethane marble field
    w1 = np.sin(sx * 4.8 + sy * 3.1 + np.cos(sz * 4.2) * 1.8)
    w2 = np.cos(sy * 5.6 - sz * 3.8 + np.sin(sx * 5.1) * 1.5)
    swirl = 0.5 + 0.5 * np.sin((w1 + w2) * 2.3 + sx * 2.5)
    vein = np.exp(-((np.abs(np.sin((w1 * 1.4 - w2) * 3.4))) / 0.14) ** 2)

    # Deep sapphire -> electric cyan -> neon violet + metallic gold pearl veins
    r = 0.05 + 0.42 * (swirl ** 2.2) + 0.50 * vein
    g = 0.12 + 0.62 * swirl * (1.0 - 0.35 * (swirl ** 2)) + 0.36 * vein
    b = 0.45 + 0.52 * (1.0 - swirl * 0.35) + 0.10 * vein

    # Crisp dark bevel rings around the 3 finger hole directions (matching physical indents)
    hole_dirs = [
        Vector((0.00, 0.28, 0.96)).normalized(),    # thumb
        Vector((-0.24, -0.34, 0.91)).normalized(),  # middle
        Vector((0.24, -0.34, 0.91)).normalized(),   # ring
    ]
    hole_radii = [0.165, 0.142, 0.142]
    for hd, hr in zip(hole_dirs, hole_radii):
        dot = np.clip(sx * hd.x + sy * hd.y + sz * hd.z, -1.0, 1.0)
        ang = np.arccos(dot)
        rim = np.exp(-((ang - hr * 1.08) / 0.025) ** 2)
        inside = ang < hr
        # Gold/cyan collar around finger holes so spin pops on video!
        r = np.where(inside, 0.02, r * (1.0 - rim * 0.5) + rim * 0.98)
        g = np.where(inside, 0.02, g * (1.0 - rim * 0.5) + rim * 0.85)
        b = np.where(inside, 0.04, b * (1.0 - rim * 0.5) + rim * 0.25)

    img = np.ones((H, W, 4), dtype=np.float32)
    img[:, :, 0] = np.clip(r, 0.0, 1.0)
    img[:, :, 1] = np.clip(g, 0.0, 1.0)
    img[:, :, 2] = np.clip(b, 0.0, 1.0)
    img[:, :, 3] = 1.0
    return pack_numpy_rgba("ProBallAlbedo", img, 'sRGB')


def build_hazard_stripe_texture():
    W, H = 256, 64
    u = np.linspace(0.0, 1.0, W)[None, :]
    v = np.linspace(0.0, 1.0, H)[:, None]
    stripe = (np.floor((u * 10.0 + v * 1.4)) % 2 == 0).astype(np.float32)
    img = np.ones((H, W, 4), dtype=np.float32)
    img[:, :, 0] = np.where(stripe > 0.5, 0.98, 0.09)
    img[:, :, 1] = np.where(stripe > 0.5, 0.14, 0.10)
    img[:, :, 2] = np.where(stripe > 0.5, 0.18, 0.14)
    img[:, :, 3] = 1.0
    return pack_numpy_rgba("HazardStripe", img, 'sRGB')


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
        export_image_quality=84,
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
    print(f"[EXPORT] {label}: {size_kb:.1f} KB | {tris} tris | glTF bbox min={tuple(round(v,3) for v in min_gl)} max={tuple(round(v,3) for v in max_gl)}")
    for oname, otris, piv_gl, omin, omax in objs_info:
        print(f"   - {oname}: {otris} tris | pivot_gl={piv_gl} | glTF {omin} -> {omax}")
    return {"label": label, "path": filepath, "size_kb": round(size_kb, 1), "tris": tris}


# ===========================================================================
# 1. BOWLING GEAR (bowling_gear.glb): Pro_Pin, Crystal_Pin, Pro_Ball
# ===========================================================================
def get_usbc_pin_profile():
    """Authentic USBC bowling pin silhouette (r, z) in meters, height=0.381m, max_r=0.060m."""
    pts = [
        (0.000, 0.000),
        (0.026, 0.000),
        (0.030, 0.014),
        (0.041, 0.048),
        (0.054, 0.088),
        (0.060, 0.118),
        (0.059, 0.146),
        (0.050, 0.180),
        (0.036, 0.214),
        (0.025, 0.244),
        (0.023, 0.270),
        (0.027, 0.296),
        (0.032, 0.324),
        (0.031, 0.348),
        (0.024, 0.368),
        (0.012, 0.379),
        (0.000, 0.381),
    ]
    return pts


def build_bowling_gear_asset():
    clear_scene()
    col = ensure_collection("BowlingGear")

    # Pro_Pin (origin bottom center y=0)
    pin_img = build_pin_texture()
    mat_pin = make_pbr_material(
        "Mat_ProPin",
        metallic=0.02,
        roughness=0.14,
        albedo_img=pin_img,
        coat_weight=1.0,
        coat_roughness=0.05,
    )
    prof = get_usbc_pin_profile()
    pro_pin = create_lathe_mesh("Pro_Pin", prof, radial_segs=20, col=col, mat=mat_pin, cap_bottom=True, cap_top=True, uv_v_scale=1.0, smooth=True)
    pro_pin.location = Vector((0.0, 0.0, 0.0))

    # Crystal_Pin (faceted diamond-cyan luxury variant, origin bottom center y=0)
    mat_crystal = make_pbr_material(
        "Mat_CrystalPin",
        base_color=(0.18, 0.88, 1.0, 1.0),
        metallic=0.68,
        roughness=0.08,
        emissive_color=(0.08, 0.65, 1.0, 1.0),
        emissive_strength=1.15,
        coat_weight=1.0,
        coat_roughness=0.02,
    )
    crystal_pin = create_lathe_mesh("Crystal_Pin", prof, radial_segs=10, col=col, mat=mat_crystal, cap_bottom=True, cap_top=True, smooth=False)
    crystal_pin.location = Vector((0.0, 0.0, 0.0))

    # Pro_Ball (r=0.145m, centered at origin, equirectangular UV + 3 physically indented finger holes!)
    ball_img = build_ball_texture()
    mat_ball = make_pbr_material(
        "Mat_ProBall",
        metallic=0.22,
        roughness=0.10,
        albedo_img=ball_img,
        coat_weight=1.0,
        coat_roughness=0.04,
    )
    radius = 0.145
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=28, v_segments=20, radius=radius)
    uv_layer = bm.loops.layers.uv.verify()
    hole_dirs = [
        (Vector((0.00, 0.28, 0.96)).normalized(), 0.165),
        (Vector((-0.24, -0.34, 0.91)).normalized(), 0.142),
        (Vector((0.24, -0.34, 0.91)).normalized(), 0.142),
    ]
    for v in bm.verts:
        d = v.co.normalized()
        for hd, hr in hole_dirs:
            ang = math.acos(max(-1.0, min(1.0, d.dot(hd))))
            if ang < hr:
                depth = (1.0 - (ang / hr) ** 2) * 0.026
                v.co = d * (radius - depth)
    for f in bm.faces:
        # Handle seam wrap cleanly on equirectangular UV
        us = []
        vs = []
        for lp in f.loops:
            d = lp.vert.co.normalized()
            u_val = math.atan2(d.y, d.x) / (2.0 * math.pi)
            if u_val < 0.0:
                u_val += 1.0
            v_val = 1.0 - math.acos(max(-1.0, min(1.0, d.z))) / math.pi
            us.append(u_val)
            vs.append(v_val)
        if max(us) - min(us) > 0.5:
            us = [u + 1.0 if u < 0.5 else u for u in us]
        for lp, u_val, v_val in zip(f.loops, us, vs):
            lp[uv_layer].uv = (u_val, v_val)
    pro_ball = mesh_from_bm("Pro_Ball", bm, col, mat=mat_ball, smooth=True)
    pro_ball.location = Vector((0.0, 0.0, 0.0))

    out_path = os.path.join(ASSETS_DIR, "bowling_gear.glb")
    export_glb(out_path)
    return inspect_exported_scene("bowling_gear.glb", out_path)


# ===========================================================================
# 2. PROPS (props.glb): Hazard_Bumper, VIP_Champagne_Tower
# ===========================================================================
def build_props_asset():
    clear_scene()
    col = ensure_collection("Props")

    # Hazard_Bumper (origin bottom center y=0, width 0.90m, height 0.34m, depth 0.24m)
    hz_img = build_hazard_stripe_texture()
    mat_hz = make_pbr_material("Mat_HazardStripe", metallic=0.25, roughness=0.32, albedo_img=hz_img)
    mat_neon_red = make_pbr_material(
        "Mat_NeonRedPad",
        base_color=(1.0, 0.12, 0.20, 1.0),
        metallic=0.1,
        roughness=0.25,
        emissive_color=(1.0, 0.10, 0.18, 1.0),
        emissive_strength=2.2,
    )
    mat_dark_steel = make_pbr_material("Mat_DarkSteel", base_color=(0.10, 0.12, 0.16, 1.0), metallic=0.82, roughness=0.30)

    hz_parts = [
        create_box("hz_base", (0.94, 0.26, 0.06), (0.0, 0.0, 0.03), col, mat=mat_dark_steel, bevel_w=0.012),
        create_box("hz_body", (0.88, 0.20, 0.24), (0.0, 0.0, 0.18), col, mat=mat_hz, bevel_w=0.018, uv_scale=1.1),
        create_box("hz_pad_f", (0.84, 0.05, 0.10), (0.0, -0.115, 0.19), col, mat=mat_neon_red, bevel_w=0.012),
        create_box("hz_pad_b", (0.84, 0.05, 0.10), (0.0, 0.115, 0.19), col, mat=mat_neon_red, bevel_w=0.012),
        create_box("hz_top", (0.86, 0.12, 0.045), (0.0, 0.0, 0.32), col, mat=mat_neon_red, bevel_w=0.01),
    ]
    join_objects(hz_parts, "Hazard_Bumper", col, keep_location=Vector((0.0, 0.0, 0.0)))

    # VIP_Champagne_Tower (crimson velvet pedestal + glittering gold-tinted crystal glass pyramid, origin y=0)
    mat_velvet = make_pbr_material("Mat_CrimsonVelvet", base_color=(0.48, 0.04, 0.10, 1.0), metallic=0.0, roughness=0.82)
    mat_gold = make_pbr_material("Mat_GoldTrim", base_color=(1.0, 0.80, 0.22, 1.0), metallic=0.95, roughness=0.16, emissive_color=(1.0, 0.65, 0.08, 1.0), emissive_strength=0.35)
    mat_glass_gold = make_pbr_material(
        "Mat_ChampagneGlass",
        base_color=(1.0, 0.86, 0.42, 1.0),
        metallic=0.65,
        roughness=0.06,
        emissive_color=(1.0, 0.72, 0.18, 1.0),
        emissive_strength=0.90,
        coat_weight=1.0,
        coat_roughness=0.02,
    )

    vip_parts = [
        create_box("vip_ped", (0.46, 0.46, 0.38), (0.0, 0.0, 0.19), col, mat=mat_velvet, bevel_w=0.015),
        create_box("vip_trim_b", (0.50, 0.50, 0.035), (0.0, 0.0, 0.018), col, mat=mat_gold, bevel_w=0.008),
        create_box("vip_trim_t", (0.50, 0.50, 0.035), (0.0, 0.0, 0.39), col, mat=mat_gold, bevel_w=0.008),
    ]
    coupe_prof = [
        (0.000, 0.000), (0.030, 0.000), (0.030, 0.006), (0.007, 0.014),
        (0.007, 0.068), (0.044, 0.095), (0.048, 0.128), (0.042, 0.128), (0.034, 0.100), (0.000, 0.092),
    ]
    base_z = 0.408
    glass_idx = 0
    for tier, count in enumerate((3, 2, 1)):
        spacing = 0.105
        tz = base_z + tier * 0.128
        for ix in range(count):
            for iy in range(count):
                gx = (ix - (count - 1) * 0.5) * spacing
                gy = (iy - (count - 1) * 0.5) * spacing
                vip_parts.append(create_lathe_mesh(f"vip_g_{glass_idx}", coupe_prof, 10, col, mat=mat_glass_gold, offset=(gx, gy, tz)))
                glass_idx += 1
    join_objects(vip_parts, "VIP_Champagne_Tower", col, keep_location=Vector((0.0, 0.0, 0.0)))

    out_path = os.path.join(ASSETS_DIR, "props.glb")
    export_glb(out_path)
    return inspect_exported_scene("props.glb", out_path)


# ===========================================================================
# 3. ALLEY ENVIRONMENT (alley.glb): Cosmic Pro Bowling Alley + Overhead_TV
# ===========================================================================
def build_alley_asset():
    clear_scene()
    col = ensure_collection("Alley")

    lane_img = build_lane_texture()
    banner_img = build_pinsetter_banner_texture()
    tv_img = build_overhead_tv_texture()

    mat_lane = make_pbr_material(
        "Mat_MapleLane",
        metallic=0.06,
        roughness=0.14,
        albedo_img=lane_img,
        coat_weight=1.0,
        coat_roughness=0.04,
    )
    mat_floor_dark = make_pbr_material("Mat_AlleyFloor", base_color=(0.03, 0.04, 0.09, 1.0), metallic=0.35, roughness=0.42)
    mat_gutter = make_pbr_material("Mat_Gutter", base_color=(0.09, 0.11, 0.18, 1.0), metallic=0.78, roughness=0.22)
    mat_wall_dark = make_pbr_material("Mat_CosmicWall", base_color=(0.035, 0.045, 0.11, 1.0), metallic=0.42, roughness=0.52)
    mat_trim_metal = make_pbr_material("Mat_TrimMetal", base_color=(0.14, 0.18, 0.28, 1.0), metallic=0.85, roughness=0.28)
    mat_neon_cyan = make_pbr_material(
        "Mat_NeonCyan",
        base_color=(0.12, 0.96, 1.0, 1.0),
        metallic=0.0, roughness=0.15,
        emissive_color=(0.08, 0.92, 1.0, 1.0),
        emissive_strength=3.6,
    )
    mat_neon_mag = make_pbr_material(
        "Mat_NeonMagenta",
        base_color=(1.0, 0.18, 0.72, 1.0),
        metallic=0.0, roughness=0.15,
        emissive_color=(1.0, 0.14, 0.68, 1.0),
        emissive_strength=3.4,
    )
    mat_neon_gold = make_pbr_material(
        "Mat_NeonGold",
        base_color=(1.0, 0.84, 0.25, 1.0),
        metallic=0.0, roughness=0.18,
        emissive_color=(1.0, 0.74, 0.15, 1.0),
        emissive_strength=2.8,
    )
    mat_banner = make_pbr_material(
        "Mat_PinsetterBanner",
        metallic=0.05, roughness=0.22,
        albedo_img=banner_img,
        emissive_img=banner_img,
        emissive_strength=2.0,
    )
    mat_tv_screen = make_pbr_material(
        "Mat_OverheadTVScreen",
        metallic=0.04, roughness=0.10,
        albedo_img=tv_img,
        emissive_img=tv_img,
        emissive_strength=2.4,
    )
    mat_rack_ball = make_pbr_material("Mat_SpareBall", base_color=(0.95, 0.16, 0.42, 1.0), metallic=0.32, roughness=0.10, coat_weight=1.0, coat_roughness=0.04)

    alley_parts = []

    # Main maple lane: Three.js X: -0.92..+0.92 (w=1.84m, slightly heroic for mobile sightline), Z: +3.5..-18.5
    lane_w = 1.84
    hw = lane_w * 0.5
    # Create quad directly with crisp UVs: u=0 left, u=1 right, v=0 approach (+3.5), v=1 pin deck (-18.5)
    # In Blender coords: Three.js (x, y, z) -> (x, -z, y)
    lane_quad = create_quad_plane(
        "MainLaneTop",
        [
            t2b(-hw, 0.0, 3.5),
            t2b(hw, 0.0, 3.5),
            t2b(hw, 0.0, -18.5),
            t2b(-hw, 0.0, -18.5),
        ],
        col, mat=mat_lane,
        uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)),
    )
    alley_parts.append(lane_quad)

    # Dark apron floor extending wide & deep so camera never sees void
    alley_parts.append(create_box("AlleyApronFloor", (18.0, 29.0, 0.14), t2b(0.0, -0.14, -9.0), col, mat=mat_floor_dark))

    # Left & right concave-styled gutters + neon bumper caps
    for side in (-1.0, 1.0):
        gx = side * (hw + 0.18)
        alley_parts.append(create_box(f"gutter_bot_{side}", (0.34, 21.8, 0.04), t2b(gx, -0.075, -7.5), col, mat=mat_gutter))
        alley_parts.append(create_box(f"gutter_in_{side}", (0.05, 21.8, 0.12), t2b(side * (hw + 0.025), -0.035, -7.5), col, mat=mat_trim_metal))
        alley_parts.append(create_box(f"gutter_out_{side}", (0.14, 22.4, 0.18), t2b(side * (hw + 0.42), 0.03, -7.5), col, mat=mat_trim_metal, bevel_w=0.015))
        # Glowing neon strips along lane edges!
        neon_mat = mat_neon_cyan if side < 0 else mat_neon_mag
        alley_parts.append(create_box(f"rail_neon_{side}", (0.06, 22.2, 0.055), t2b(side * (hw + 0.40), 0.135, -7.5), col, mat=neon_mat, bevel_w=0.01))
        # Low outer bumper apron so perspective framing looks lush and grounded
        alley_parts.append(create_box(f"outer_walk_{side}", (2.4, 24.5, 0.10), t2b(side * (hw + 1.65), -0.02, -7.0), col, mat=mat_floor_dark))

        # Side walls framing the cosmic arena
        alley_parts.append(create_box(f"side_wall_{side}", (0.35, 28.0, 6.2), t2b(side * 4.55, 2.9, -9.0), col, mat=mat_wall_dark))
        # Horizontal speed neon bars on side walls leading viewer's eye toward the pins!
        alley_parts.append(create_box(f"wall_neon_lo_{side}", (0.08, 23.0, 0.08), t2b(side * 4.35, 1.05, -8.5), col, mat=neon_mat))
        alley_parts.append(create_box(f"wall_neon_hi_{side}", (0.08, 23.0, 0.08), t2b(side * 4.35, 3.85, -8.5), col, mat=mat_neon_gold if side < 0 else neon_mat))

    # Cosmic glowing overhead arches (5 rhythmic perspective portals leading to the pins!)
    for idx, az in enumerate((0.5, -4.0, -8.5, -13.0, -17.5)):
        arch_mat = mat_neon_cyan if idx % 2 == 0 else mat_neon_mag
        # Left & right angled structural pillars
        for side in (-1.0, 1.0):
            alley_parts.append(create_box(f"arch_col_{idx}_{side}", (0.28, 0.34, 5.2), t2b(side * 4.25, 2.5, az), col, mat=mat_trim_metal, bevel_w=0.02))
            alley_parts.append(create_box(f"arch_col_n_{idx}_{side}", (0.07, 0.09, 4.9), t2b(side * 4.08, 2.5, az + 0.14), col, mat=arch_mat))
        # Overhead beam & neon strip
        alley_parts.append(create_box(f"arch_top_{idx}", (8.8, 0.42, 0.32), t2b(0.0, 5.10, az), col, mat=mat_trim_metal, bevel_w=0.02))
        alley_parts.append(create_box(f"arch_top_n_{idx}", (8.2, 0.09, 0.08), t2b(0.0, 4.91, az + 0.12), col, mat=arch_mat))

    # Wide dark cosmic ceiling slab
    alley_parts.append(create_box("CeilingSlab", (10.0, 29.0, 0.25), t2b(0.0, 5.38, -9.0), col, mat=mat_wall_dark))

    # Illuminated Pinsetter Back Mask & Wide Pin Deck Framing (z = -18.5 .. -21.2)
    alley_parts.append(create_box("PinDeckBackFloor", (6.8, 3.0, 0.12), t2b(0.0, -0.062, -19.8), col, mat=mat_gutter))
    alley_parts.append(create_box("PinsetterWall", (9.2, 0.55, 6.0), t2b(0.0, 2.8, -21.35), col, mat=mat_wall_dark))
    alley_parts.append(create_box("PinsetterMaskTop", (6.6, 0.50, 2.45), t2b(0.0, 2.95, -19.2), col, mat=mat_trim_metal, bevel_w=0.04))
    # Glowing trim framing the pin-pit opening
    alley_parts.append(create_box("PitTrimTop", (6.6, 0.12, 0.11), t2b(0.0, 1.72, -18.92), col, mat=mat_neon_gold))
    alley_parts.append(create_box("PitTrimL", (0.14, 0.16, 1.85), t2b(-3.26, 0.85, -18.92), col, mat=mat_neon_cyan))
    alley_parts.append(create_box("PitTrimR", (0.14, 0.16, 1.85), t2b(3.26, 0.85, -18.92), col, mat=mat_neon_mag))

    # Emissive STRIKE BREAK 3D banner quad on Pinsetter Mask facing camera (+Z)
    banner_quad = create_quad_plane(
        "PinsetterBannerQuad",
        [
            t2b(-2.95, 1.98, -18.91),
            t2b(2.95, 1.98, -18.91),
            t2b(2.95, 3.92, -18.91),
            t2b(-2.95, 3.92, -18.91),
        ],
        col, mat=mat_banner,
        uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)),
    )
    alley_parts.append(banner_quad)

    # Side ball return rack on left approach (x = -1.62, z = +1.2)
    alley_parts.append(create_box("BallReturnBody", (0.42, 2.1, 0.56), t2b(-1.62, 0.28, 1.2), col, mat=mat_trim_metal, bevel_w=0.04))
    alley_parts.append(create_box("BallReturnGlow", (0.08, 1.95, 0.06), t2b(-1.42, 0.58, 1.2), col, mat=mat_neon_cyan))
    for i, bz in enumerate((0.65, 1.05, 1.45)):
        bm_s = bmesh.new()
        bmesh.ops.create_uvsphere(bm_s, u_segments=14, v_segments=10, radius=0.13)
        for v in bm_s.verts:
            v.co += t2b(-1.62, 0.69, bz)
        sp_mat = mat_rack_ball if i == 1 else mat_gutter
        alley_parts.append(mesh_from_bm(f"SpareBall_{i}", bm_s, col, mat=sp_mat, smooth=True))

    join_objects(alley_parts, "Bowling_Alley_Main", col, keep_location=Vector((0.0, 0.0, 0.0)))

    # Also verify packed image bytes aren't stripped by glTF exporter: save PNG into a temp cache when needed
    # Separate Named Child Node: Overhead_TV at Three.js (0, 3.65, -7.2)
    # Pivot centered cleanly on the TV so Three.js can shake, tilt, and drop it on Foul-Line Slip!
    tv_center = t2b(0.0, 3.65, -7.2)
    tv_parts = [
        create_box("tv_bezel", (2.68, 0.22, 1.42), tv_center, col, mat=mat_trim_metal, bevel_w=0.03),
        create_box("tv_neon_top", (2.56, 0.06, 0.05), tv_center + t2b(0.0, 0.72, 0.11), col, mat=mat_neon_cyan),
        create_box("tv_neon_bot", (2.56, 0.06, 0.05), tv_center + t2b(0.0, -0.72, 0.11), col, mat=mat_neon_mag),
        # Ceiling suspension struts (anchored inside Overhead_TV so they detach dramatically!)
        create_box("tv_strut_l", (0.09, 0.09, 1.15), tv_center + t2b(-0.92, 1.24, 0.0), col, mat=mat_trim_metal),
        create_box("tv_strut_r", (0.09, 0.09, 1.15), tv_center + t2b(0.92, 1.24, 0.0), col, mat=mat_trim_metal),
    ]
    # Front emissive screen quad facing +Z (toward the bowler!)
    tv_screen = create_quad_plane(
        "tv_screen_quad",
        [
            tv_center + t2b(-1.24, -0.62, 0.125),
            tv_center + t2b(1.24, -0.62, 0.125),
            tv_center + t2b(1.24, 0.62, 0.125),
            tv_center + t2b(-1.24, 0.62, 0.125),
        ],
        col, mat=mat_tv_screen,
        uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)),
    )
    tv_parts.append(tv_screen)
    join_objects(tv_parts, "Overhead_TV", col, keep_location=tv_center)

    out_path = os.path.join(ASSETS_DIR, "alley.glb")
    export_glb(out_path)
    return inspect_exported_scene("alley.glb", out_path)


# ---------------------------------------------------------------------------
# Hero EEVEE Next Preview Render (1st-Person Bowler POV)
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
    elif ltype == 'SPOT':
        ldata.spot_size = math.radians(size)
        ldata.spot_blend = 0.35
    lobj = bpy.data.objects.new(name, ldata)
    lobj.location = loc
    direction = Vector(target) - Vector(loc)
    lobj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    link_obj(lobj, col)
    return lobj


def render_bowling_hero_preview(preview_dir):
    os.makedirs(preview_dir, exist_ok=True)
    clear_scene()
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE_NEXT'
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 960
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.eevee.taa_render_samples = 40
    scene.view_settings.view_transform = 'AgX'
    for lk in ('AgX - Punchy', 'AgX - Medium High Contrast', 'None'):
        try:
            scene.view_settings.look = lk
            break
        except Exception:
            pass
    scene.view_settings.exposure = 0.28

    col = ensure_collection("HeroPreview")

    # Dark cosmic world
    world = bpy.data.worlds.new("CosmicWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.015, 0.02, 0.06, 1.0)
        bg.inputs["Strength"].default_value = 0.6

    # 1. Import alley.glb
    import_glb_as_root(os.path.join(ASSETS_DIR, "alley.glb"), "AlleyRoot", col)

    # 2. Import bowling_gear.glb and rack 10 Pro_Pins + hero Pro_Ball
    _, gear_objs = import_glb_as_root(os.path.join(ASSETS_DIR, "bowling_gear.glb"), "GearRoot", col)
    g_by = {o.name: o for o in gear_objs}
    if "Crystal_Pin" in g_by:
        g_by["Crystal_Pin"].hide_render = True
        g_by["Crystal_Pin"].hide_viewport = True

    if "Pro_Pin" in g_by:
        base_pin = g_by["Pro_Pin"]
        base_pin.rotation_mode = 'XYZ'
        pin_idx = 0
        for row in range(4):
            zp = -17.3 - row * 0.27
            for k in range(row + 1):
                xp = (k - row * 0.5) * 0.305
                if pin_idx == 0:
                    p = base_pin
                else:
                    p = base_pin.copy()
                    p.data = base_pin.data
                    link_obj(p, col)
                p.location = t2b(xp, 0.0, zp)
                p.rotation_euler = (0.0, 0.0, 0.0)
                pin_idx += 1

    if "Pro_Ball" in g_by:
        ball = g_by["Pro_Ball"]
        ball.rotation_mode = 'XYZ'
        ball.location = t2b(0.22, 0.145, -1.65)
        ball.rotation_euler = (math.radians(-42), math.radians(18), math.radians(12))

    # 3. Import props.glb to preview Hazard_Bumper & VIP_Champagne_Tower
    _, prop_objs = import_glb_as_root(os.path.join(ASSETS_DIR, "props.glb"), "PropsRoot", col)
    pr_by = {o.name: o for o in prop_objs}
    if "Hazard_Bumper" in pr_by:
        pr_by["Hazard_Bumper"].location = t2b(0.0, 0.0, -9.8)
    if "VIP_Champagne_Tower" in pr_by:
        pr_by["VIP_Champagne_Tower"].location = t2b(0.62, 0.0, -14.2)

    # 4. Crisp cosmic bowling lights
    add_light("PinDeckKey", 'AREA', t2b(0.0, 2.8, -16.2), t2b(0.0, 0.2, -17.8), energy=420, color=(1.0, 0.96, 0.88), size=2.6, col=col)
    add_light("LaneStripL", 'AREA', t2b(-1.8, 3.4, -7.5), t2b(0.0, 0.0, -8.5), energy=260, color=(0.25, 0.92, 1.0), size=2.2, col=col)
    add_light("LaneStripR", 'AREA', t2b(1.8, 3.4, -7.5), t2b(0.0, 0.0, -8.5), energy=240, color=(1.0, 0.28, 0.78), size=2.2, col=col)
    add_light("BallHeroKey", 'AREA', t2b(1.1, 1.6, 0.6), t2b(0.2, 0.15, -1.6), energy=85, color=(1.0, 0.96, 0.90), size=1.2, col=col)

    # 5. Bowler's 1st-person POV camera
    cdata = bpy.data.cameras.new("BowlerPOV")
    cdata.lens = 24.0
    cdata.clip_end = 120.0
    cobj = bpy.data.objects.new("BowlerPOV", cdata)
    cobj.location = t2b(0.0, 1.48, 2.55)
    direction = t2b(0.0, 0.85, -14.0) - cobj.location
    cobj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    link_obj(cobj, col)
    scene.camera = cobj

    out_png = os.path.join(preview_dir, "preview_bowling_hero.png")
    scene.render.filepath = out_png
    bpy.ops.render.render(write_still=True)
    print(f"[RENDER] Saved bowler POV hero preview: {out_png}")


def main():
    preview_dir = parse_extra_args()
    print("=== Day 34 STRIKE BREAK 3D — Building Blender 4.5 PBR GLB Assets ===")
    reports = [
        build_bowling_gear_asset(),
        build_props_asset(),
        build_alley_asset(),
    ]
    total_kb = sum(r["size_kb"] for r in reports)
    total_tris = sum(r["tris"] for r in reports)
    print(f"=== TOTAL: {total_kb:.1f} KB ({total_kb / 1024.0:.2f} MB) | {total_tris} tris across 3 GLBs ===")
    if preview_dir:
        render_bowling_hero_preview(preview_dir)


if __name__ == "__main__":
    main()
