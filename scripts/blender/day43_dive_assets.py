"""
Day 43 "限界高飛び込み 3D (NO-SPLASH DIVE 3D)"
High-Craft Blender 4.5 PBR Asset Pipeline
Outputs 3 mobile-optimized GLB files into scratch/assets/:
  - arena.glb  (Pool_Basin, Dive_Tower, Dive_Top_Deck, Arena_Stand)
  - diver.glb  (Diver_Torso, Diver_Arm_L, Diver_Arm_R,
                Diver_Thigh_L, Diver_Thigh_R, Diver_Shin_L, Diver_Shin_R)
  - props.glb  (Judge_Desk, Broadcast_Cam_8K, Score_Board_4K,
                Vip_Champagne_Table, Glass_Shard, Water_Drop_Mesh)

Coordinate convention:
  Three.js Y-up: dive direction = +X, water surface = Y=0, camera on +Z side.
  t2b(tx, ty, tz) = Vector((tx, -tz, ty))
  glTF export uses export_yup=True so Blender (X, -Z, Y) -> Three.js (X, Y, Z).
"""

import math
import os
import sys
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "..", ".."))
ASSETS_DIR = os.path.join(REPO_ROOT, "games", "day43-no-splash-dive-3d", "assets")
os.makedirs(ASSETS_DIR, exist_ok=True)


def t2b(tx, ty, tz):
    return Vector((tx, -tz, ty))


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
    return obj


def get_bsdf(mat):
    nt = mat.node_tree
    for n in nt.nodes:
        if n.type == 'BSDF_PRINCIPLED':
            return n
    return nt.nodes.new("ShaderNodeBsdfPrincipled")


def make_mat(name, color, roughness=0.45, metallic=0.0, emission=None, emission_strength=0.0, alpha=1.0):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = get_bsdf(mat)
    bsdf.inputs["Base Color"].default_value = (color[0], color[1], color[2], 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if alpha < 1.0 and "Alpha" in bsdf.inputs:
        bsdf.inputs["Alpha"].default_value = alpha
    if emission is not None and "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (emission[0], emission[1], emission[2], 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def make_checker_image_mat(name, c1, c2, size=256, tiles=8, roughness=0.22):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    img = bpy.data.images.new(name + "_img", width=size, height=size, alpha=False)
    pixels = [0.0] * (size * size * 4)
    step = size // tiles
    for y in range(size):
        for x in range(size):
            gx = x % step
            gy = y % step
            is_grout = (gx < 2 or gy < 2)
            if is_grout:
                col = c2
            else:
                v = 1.0 + 0.06 * (((x // step) + (y // step)) % 2 - 0.5)
                col = (min(1.0, c1[0] * v), min(1.0, c1[1] * v), min(1.0, c1[2] * v))
            idx = (y * size + x) * 4
            pixels[idx] = col[0]
            pixels[idx + 1] = col[1]
            pixels[idx + 2] = col[2]
            pixels[idx + 3] = 1.0
    img.pixels.foreach_set(pixels)
    img.pack()

    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = get_bsdf(mat)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = 0.0
    return mat


def make_scoreboard_mat(name="Mat_ScoreBoardScreen"):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    w, h = 512, 256
    img = bpy.data.images.new(name + "_img", width=w, height=h, alpha=False)
    pixels = [0.0] * (w * h * 4)
    for y in range(h):
        for x in range(w):
            # Dark LED background with crisp cyan/gold telemetry bars
            r, g, b = 0.02, 0.06, 0.16
            if y < 14 or y > h - 14 or x < 14 or x > w - 14:
                r, g, b = 0.06, 0.72, 0.96
            elif 175 < y < 222 and 34 < x < w - 34:
                r, g, b = 0.04, 0.20, 0.45
                if 185 < y < 212 and 48 < x < 310:
                    r, g, b = 0.99, 0.84, 0.18
            elif 60 < y < 152 and 40 < x < w - 40:
                slot = (x - 40) // 88
                lx = (x - 40) % 88
                if lx < 74 and (y > 70 and y < 142):
                    if slot in (0, 2, 4):
                        r, g, b = 0.08, 0.86, 0.96
                    else:
                        r, g, b = 0.98, 0.42, 0.16
                if y < 86 and lx < 74:
                    r, g, b = min(1.0, r + 0.18), min(1.0, g + 0.18), min(1.0, b + 0.18)
            elif 26 < y < 44 and 40 < x < 380:
                r, g, b = 0.18, 0.96, 0.68
            # Subtle LED scanlines
            if y % 4 == 0:
                r *= 0.84
                g *= 0.84
                b *= 0.84
            idx = (y * w + x) * 4
            pixels[idx] = r
            pixels[idx + 1] = g
            pixels[idx + 2] = b
            pixels[idx + 3] = 1.0
    img.pixels.foreach_set(pixels)
    img.pack()

    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = get_bsdf(mat)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    if "Emission Color" in bsdf.inputs:
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 1.6
    bsdf.inputs["Roughness"].default_value = 0.18
    return mat


def add_box(bm, center_t, size_t, mat_idx=0, rot_euler_t=None):
    sx, sy, sz = size_t
    geom = bmesh.ops.create_cube(bm, size=1.0)
    verts = geom["verts"]
    mat_scale = Matrix.Diagonal((sx, sz, sy, 1.0))  # Three(x,y,z) -> Blender(x,z,y)
    mat_rot = Matrix.Identity(4)
    if rot_euler_t is not None:
        rx, ry, rz = rot_euler_t
        mat_rot = Euler((rx, -rz, ry), 'XYZ').to_matrix().to_4x4()
    mat_trans = Matrix.Translation(t2b(*center_t))
    xf = mat_trans @ mat_rot @ mat_scale
    bmesh.ops.transform(bm, matrix=xf, verts=verts)
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx
    return verts


def add_cyl(bm, center_t, radius1, radius2, depth, segs=16, mat_idx=0, axis='Y'):
    geom = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=radius1, radius2=radius2, depth=depth
    )
    verts = geom["verts"]
    rot = Matrix.Identity(4)
    if axis == 'X':
        rot = Euler((0.0, math.pi / 2.0, 0.0), 'XYZ').to_matrix().to_4x4()
    elif axis == 'Z':
        rot = Euler((math.pi / 2.0, 0.0, 0.0), 'XYZ').to_matrix().to_4x4()
    xf = Matrix.Translation(t2b(*center_t)) @ rot
    bmesh.ops.transform(bm, matrix=xf, verts=verts)
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx
    return verts


def add_sphere(bm, center_t, radii_t, segs=18, rings=12, mat_idx=0):
    geom = bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=1.0)
    verts = geom["verts"]
    rx, ry, rz = radii_t
    xf = Matrix.Translation(t2b(*center_t)) @ Matrix.Diagonal((rx, rz, ry, 1.0))
    bmesh.ops.transform(bm, matrix=xf, verts=verts)
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx
    return verts


def add_loft_along_y(bm, profiles, segs=18, mat_idx=0, cap=True):
    """
    profiles: list of (ty, tx_offset, tz_offset, rx, rz) in Three.js Y-up coords.
    Creates a smooth sculpted organic loft mesh!
    """
    rings_verts = []
    for (ty, ox, oz, rx, rz) in profiles:
        ring = []
        for i in range(segs):
            a = 2.0 * math.pi * i / segs
            tx = ox + rx * math.cos(a)
            tz = oz + rz * math.sin(a)
            v = bm.verts.new(t2b(tx, ty, tz))
            ring.append(v)
        rings_verts.append(ring)

    for r_i in range(len(rings_verts) - 1):
        r0 = rings_verts[r_i]
        r1 = rings_verts[r_i + 1]
        for i in range(segs):
            ni = (i + 1) % segs
            try:
                f = bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))
                f.material_index = mat_idx
                f.smooth = True
            except ValueError:
                pass

    if cap and len(rings_verts) >= 2:
        try:
            f0 = bm.faces.new(list(reversed(rings_verts[0])))
            f0.material_index = mat_idx
            f0.smooth = True
        except ValueError:
            pass
        try:
            f1 = bm.faces.new(rings_verts[-1])
            f1.material_index = mat_idx
            f1.smooth = True
        except ValueError:
            pass


def finalize_mesh(name, bm, mats, col, smooth=False, box_uv=True, uv_scale=0.35):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name + "_Mesh")
    if box_uv:
        uv_layer = bm.loops.layers.uv.new("UVMap")
        for f in bm.faces:
            n = f.normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            for loop in f.loops:
                co = loop.vert.co
                if az >= ax and az >= ay:
                    loop[uv_layer].uv = (co.x * uv_scale, co.y * uv_scale)
                elif ax >= ay:
                    loop[uv_layer].uv = (co.y * uv_scale, co.z * uv_scale)
                else:
                    loop[uv_layer].uv = (co.x * uv_scale, co.z * uv_scale)
    bm.to_mesh(mesh)
    bm.free()
    for m in mats:
        mesh.materials.append(m)
    if smooth:
        for p in mesh.polygons:
            p.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    link_obj(obj, col)
    return obj


def export_collection_glb(col, filename):
    bpy.ops.object.select_all(action='DESELECT')
    tris = 0
    for obj in col.objects:
        obj.select_set(True)
        if obj.type == 'MESH':
            for p in obj.data.polygons:
                tris += max(0, len(p.vertices) - 2)
    out_path = os.path.join(ASSETS_DIR, filename)
    bpy.ops.export_scene.gltf(
        filepath=out_path,
        export_format='GLB',
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials='EXPORT',
    )
    size_kb = os.path.getsize(out_path) / 1024.0
    print(f"[EXPORT] {filename}: {size_kb:.1f} KB | {tris} tris | {len(col.objects)} objs")
    return {"file": filename, "size_kb": size_kb, "tris": tris}


# ===========================================================================
# 1. ARENA.GLB — Pool_Basin, Dive_Tower, Dive_Top_Deck, Arena_Stand
# ===========================================================================
def build_arena_glb():
    clear_scene()
    col = ensure_collection("Arena")

    m_tile = make_checker_image_mat("Mat_PoolTile", (0.24, 0.72, 0.90), (0.82, 0.95, 1.0), size=256, tiles=8, roughness=0.18)
    m_lane = make_mat("Mat_PoolLane", (0.04, 0.16, 0.42), roughness=0.22)
    m_deck = make_checker_image_mat("Mat_DeckTile", (0.84, 0.88, 0.92), (0.68, 0.74, 0.80), size=256, tiles=8, roughness=0.58)
    m_coping = make_mat("Mat_Coping", (0.94, 0.96, 0.98), roughness=0.35)
    m_concrete = make_mat("Mat_TowerConcrete", (0.86, 0.89, 0.93), roughness=0.55)
    m_mat_blue = make_mat("Mat_DiveMatBlue", (0.05, 0.44, 0.86), roughness=0.72)
    m_mat_edge = make_mat("Mat_DiveEdgeYellow", (0.98, 0.82, 0.12), roughness=0.42)
    m_steel = make_mat("Mat_Stainless", (0.82, 0.87, 0.92), roughness=0.16, metallic=0.92)
    m_stand = make_mat("Mat_StandConcrete", (0.14, 0.20, 0.30), roughness=0.65)
    m_seat_b = make_mat("Mat_SeatBlue", (0.09, 0.46, 0.86), roughness=0.48)
    m_seat_c = make_mat("Mat_SeatCyan", (0.10, 0.76, 0.84), roughness=0.48)
    m_seat_o = make_mat("Mat_SeatOrange", (0.96, 0.44, 0.12), roughness=0.48)
    m_led = make_mat("Mat_ArenaLED", (0.90, 0.97, 1.0), roughness=0.15, emission=(0.75, 0.92, 1.0), emission_strength=3.8)
    m_arch = make_mat("Mat_RoofArch", (0.20, 0.27, 0.38), roughness=0.40, metallic=0.60)
    m_grate = make_mat("Mat_Grate", (0.45, 0.52, 0.60), roughness=0.42, metallic=0.45)

    # --- Pool_Basin ---
    # Inner pool: X in [-8.0, 12.0] (20m long), Z in [-8.0, 8.0] (16m wide), depth 5.0m (Y from -5.0 to 0.0)
    bm = bmesh.new()
    # Floor & 4 walls
    add_box(bm, (2.0, -5.2, 0.0), (20.4, 0.4, 16.4), mat_idx=0)
    add_box(bm, (2.0, -2.5, -8.2), (20.8, 5.4, 0.4), mat_idx=0)   # back wall
    add_box(bm, (2.0, -2.5, 8.2), (20.8, 5.4, 0.4), mat_idx=0)    # front wall
    add_box(bm, (-8.2, -2.5, 0.0), (0.4, 5.4, 16.8), mat_idx=0)   # left wall (under tower)
    add_box(bm, (12.2, -2.5, 0.0), (0.4, 5.4, 16.8), mat_idx=0)   # right wall

    # Dark navy target cross & lane lines on floor
    for lz in (-4.2, 0.0, 4.2):
        add_box(bm, (2.0, -4.96, lz), (16.4, 0.06, 0.36), mat_idx=1)
        add_box(bm, (-5.8, -4.96, lz), (0.36, 0.06, 1.4), mat_idx=1)
        add_box(bm, (9.8, -4.96, lz), (0.36, 0.06, 1.4), mat_idx=1)
    # Landing bullseye cross right under dive point (x=0, z=0)
    add_box(bm, (0.0, -4.94, 0.0), (0.48, 0.08, 3.6), mat_idx=1)
    add_box(bm, (0.0, -4.94, 0.0), (3.6, 0.08, 0.48), mat_idx=1)

    # Surrounding anti-slip deck slabs (Y top = 0.25)
    add_box(bm, (2.0, -0.05, -13.0), (46.0, 0.6, 10.0), mat_idx=2)   # back deck
    add_box(bm, (2.0, -0.05, 13.0), (46.0, 0.6, 10.0), mat_idx=2)    # front deck
    add_box(bm, (-14.5, -0.05, 0.0), (13.0, 0.6, 16.0), mat_idx=2)   # left tower deck
    add_box(bm, (18.5, -0.05, 0.0), (13.0, 0.6, 16.0), mat_idx=2)    # right judge deck

    # Raised white pool coping border & drainage grates
    add_box(bm, (2.0, 0.28, -8.35), (21.6, 0.12, 0.72), mat_idx=3)
    add_box(bm, (2.0, 0.28, 8.35), (21.6, 0.12, 0.72), mat_idx=3)
    add_box(bm, (-8.35, 0.28, 0.0), (0.72, 0.12, 16.0), mat_idx=3)
    add_box(bm, (12.35, 0.28, 0.0), (0.72, 0.12, 16.0), mat_idx=3)
    add_box(bm, (2.0, 0.26, -8.92), (22.4, 0.08, 0.42), mat_idx=4)
    add_box(bm, (2.0, 0.26, 8.92), (22.4, 0.08, 0.42), mat_idx=4)

    # Stainless pool ladders on far right & back wall
    for lx in (9.5,):
        for dx in (-0.32, 0.32):
            add_cyl(bm, (lx + dx, -0.6, -7.85), 0.04, 0.04, 3.0, segs=10, mat_idx=5, axis='Y')
            add_cyl(bm, (lx + dx, 0.85, -8.25), 0.04, 0.04, 0.85, segs=10, mat_idx=5, axis='Z')
        for ry in (-1.7, -1.2, -0.7, -0.2):
            add_cyl(bm, (lx, ry, -7.85), 0.025, 0.025, 0.64, segs=8, mat_idx=5, axis='X')

    finalize_mesh("Pool_Basin", bm, [m_tile, m_lane, m_deck, m_coping, m_grate, m_steel], col, smooth=False, uv_scale=0.35)

    # --- Dive_Tower (Base 3m, 5m, 7.5m, 10m multi-tier concrete & steel tower) ---
    bm = bmesh.new()
    # Two sculpted angled main columns rising behind pool left wall
    add_box(bm, (-10.6, 5.1, -1.6), (1.35, 10.2, 0.95), mat_idx=0, rot_euler_t=(0, 0, -0.05))
    add_box(bm, (-10.6, 5.1, 1.6), (1.35, 10.2, 0.95), mat_idx=0, rot_euler_t=(0, 0, -0.05))
    # Rear bracing spine & stair flights
    add_box(bm, (-12.8, 5.0, 0.0), (1.1, 10.0, 3.6), mat_idx=0)
    # Cross beams
    for cy in (2.8, 4.8, 7.3, 9.7):
        add_box(bm, (-11.6, cy, 0.0), (2.4, 0.35, 3.6), mat_idx=0)

    # Lower decorative springboards & platforms (3m, 5m, 7.5m) offset in Z so clear silhouette
    def add_platform_slab(x_tip, y_h, z_c, length, width):
        cx = x_tip - length * 0.5
        add_box(bm, (cx, y_h - 0.16, z_c), (length, 0.32, width), mat_idx=0)
        add_box(bm, (cx + 0.05, y_h + 0.025, z_c), (length - 0.1, 0.05, width - 0.14), mat_idx=1)
        # Yellow safety edge lip
        add_box(bm, (x_tip - 0.12, y_h + 0.03, z_c), (0.24, 0.06, width - 0.14), mat_idx=2)
        # Stainless handrails along rear 65%
        rl = length * 0.68
        rx = cx - length * 0.16
        for sgn in (-1, 1):
            rz = z_c + sgn * (width * 0.5 - 0.08)
            add_cyl(bm, (rx, y_h + 0.92, rz), 0.035, 0.035, rl, segs=8, mat_idx=3, axis='X')
            add_cyl(bm, (rx, y_h + 0.48, rz), 0.025, 0.025, rl, segs=8, mat_idx=3, axis='X')
            for px in (rx - rl * 0.45, rx, rx + rl * 0.45):
                add_cyl(bm, (px, y_h + 0.46, rz), 0.032, 0.032, 0.92, segs=8, mat_idx=3, axis='Y')

    add_platform_slab(-5.2, 3.0, 2.9, 5.6, 1.8)
    add_platform_slab(-4.8, 5.0, -2.9, 6.2, 1.9)
    add_platform_slab(-4.6, 7.5, 2.8, 6.4, 2.0)
    # 10m Main Platform at Z=0, tip at X=-3.6
    add_platform_slab(-3.6, 10.0, 0.0, 7.6, 2.4)
    # Cantilever diagonal struts under 10m deck
    add_box(bm, (-7.8, 8.6, 0.0), (4.6, 0.42, 2.1), mat_idx=0, rot_euler_t=(0, 0, 0.42))

    # Diagonal staircase treads on the back side
    for step in range(18):
        sy = 0.6 + step * 0.52
        sx = -14.2 + (step % 9) * 0.35
        add_box(bm, (sx, sy, -0.8 if (step // 9) % 2 == 0 else 0.8), (0.62, 0.08, 1.1), mat_idx=3)

    finalize_mesh("Dive_Tower", bm, [m_concrete, m_mat_blue, m_mat_edge, m_steel], col, smooth=False, uv_scale=0.35)

    # --- Dive_Top_Deck (Dynamic high-altitude platform centered at Y=0, tip at X=-3.6) ---
    bm = bmesh.new()
    # Cantilever slab + non-slip blue mat + yellow safety nose + handrails + glowing rim
    add_box(bm, (-7.4, -0.22, 0.0), (7.6, 0.44, 2.6), mat_idx=0)
    add_box(bm, (-7.35, 0.03, 0.0), (7.4, 0.06, 2.42), mat_idx=1)
    add_box(bm, (-3.72, 0.04, 0.0), (0.28, 0.07, 2.42), mat_idx=2)
    add_box(bm, (-7.6, -1.0, 0.0), (5.0, 0.36, 2.0), mat_idx=0, rot_euler_t=(0, 0, 0.35))
    # Rear safety cage & handrails
    for sgn in (-1, 1):
        rz = sgn * 1.22
        add_cyl(bm, (-8.3, 0.96, rz), 0.04, 0.04, 5.4, segs=8, mat_idx=3, axis='X')
        add_cyl(bm, (-8.3, 0.50, rz), 0.028, 0.028, 5.4, segs=8, mat_idx=3, axis='X')
        for px in (-10.8, -9.0, -7.2, -5.65):
            add_cyl(bm, (px, 0.48, rz), 0.035, 0.035, 0.98, segs=8, mat_idx=3, axis='Y')
    # Side LED accent strips
    add_box(bm, (-7.4, -0.22, 1.32), (7.2, 0.08, 0.05), mat_idx=4)
    add_box(bm, (-7.4, -0.22, -1.32), (7.2, 0.08, 0.05), mat_idx=4)
    finalize_mesh("Dive_Top_Deck", bm, [m_concrete, m_mat_blue, m_mat_edge, m_steel, m_led], col, smooth=False, uv_scale=0.35)

    # --- Arena_Stand (Grandstand seating + roof arches + LED light banks) ---
    bm = bmesh.new()
    # Back grandstand tiers (Z = -15 to -27)
    for tier in range(7):
        ty = 0.8 + tier * 1.15
        tz = -14.8 - tier * 1.75
        add_box(bm, (2.0, ty - 0.55, tz), (46.0, 1.15, 1.75), mat_idx=0)
        # Colorful seat blocks
        for blk in range(14):
            bx = -18.5 + blk * 3.15
            m_idx = 1 + ((blk + tier) % 3)
            add_box(bm, (bx, ty + 0.14, tz + 0.25), (2.7, 0.34, 0.62), mat_idx=m_idx)

    # Side walls / angled grandstands left-far & right-far
    add_box(bm, (24.5, 4.5, -10.5), (1.2, 9.0, 36.0), mat_idx=0)
    add_box(bm, (-20.5, 4.5, -10.5), (1.2, 9.0, 36.0), mat_idx=0)

    # High arched roof ribs + bright overhead LED banks (high up so 100m doesn't clip too fast)
    for rx in (-14.0, -4.0, 6.0, 16.0):
        add_box(bm, (rx, 13.5, -24.5), (0.9, 27.0, 1.1), mat_idx=4)
        add_box(bm, (rx, 26.5, -12.5), (0.9, 1.2, 24.5), mat_idx=4, rot_euler_t=(0.08, 0, 0))
    # Horizontal LED light rigs on back canopy
    for lx in (-10.0, 0.0, 10.0):
        add_box(bm, (lx, 21.5, -15.5), (6.5, 0.45, 1.2), mat_idx=5)

    finalize_mesh(
        "Arena_Stand", bm,
        [m_stand, m_seat_b, m_seat_c, m_seat_o, m_arch, m_led],
        col, smooth=False, uv_scale=0.25
    )

    return export_collection_glb(col, "arena.glb")


# ===========================================================================
# 2. DIVER.GLB — Articulated Anime-Styled High-Diver Rig
# ===========================================================================
def build_diver_glb():
    clear_scene()
    col = ensure_collection("Diver")

    m_skin = make_mat("Mat_Skin", (0.96, 0.77, 0.63), roughness=0.42)
    m_suit_r = make_mat("Mat_SuitRed", (0.92, 0.14, 0.22), roughness=0.34)
    m_suit_w = make_mat("Mat_SuitWhite", (0.97, 0.98, 1.0), roughness=0.30)
    m_cap = make_mat("Mat_SwimCap", (0.06, 0.56, 0.94), roughness=0.24)
    m_goggle = make_mat("Mat_GogglesMirror", (0.08, 0.92, 0.98), roughness=0.06, metallic=0.88)
    m_goggle_fr = make_mat("Mat_GoggleFrame", (0.08, 0.10, 0.16), roughness=0.35)

    # --- Diver_Torso (pivot at waist (0,0,0), extends up to head top ~0.88m, facing +X) ---
    bm = bmesh.new()
    # Athletic pelvis + torso loft (y=0..0.55)
    torso_prof = [
        (-0.08, 0.00, 0.0, 0.105, 0.145),
        (0.02,  0.00, 0.0, 0.118, 0.155),
        (0.14,  0.00, 0.0, 0.108, 0.142),
        (0.28,  0.005, 0.0, 0.125, 0.168),
        (0.42,  0.008, 0.0, 0.138, 0.195),
        (0.51,  0.004, 0.0, 0.115, 0.185),
        (0.55,  0.00, 0.0, 0.062, 0.068),
    ]
    add_loft_along_y(bm, torso_prof, segs=18, mat_idx=0, cap=True)
    # Tight red racing trunks covering pelvis
    trunk_prof = [
        (-0.085, 0.0, 0.0, 0.112, 0.152),
        (0.055,  0.0, 0.0, 0.123, 0.161),
    ]
    add_loft_along_y(bm, trunk_prof, segs=18, mat_idx=1, cap=True)
    # Crisp white side racing stripes on trunks
    add_box(bm, (0.0, -0.015, 0.152), (0.06, 0.13, 0.022), mat_idx=2)
    add_box(bm, (0.0, -0.015, -0.152), (0.06, 0.13, 0.022), mat_idx=2)
    # Bold red athletic chest stripe emblem for readable silhouette in air
    add_box(bm, (0.128, 0.34, 0.0), (0.025, 0.14, 0.18), mat_idx=1)
    add_box(bm, (0.132, 0.34, 0.0), (0.025, 0.04, 0.20), mat_idx=2)

    # Neck
    add_cyl(bm, (0.0, 0.59, 0.0), 0.058, 0.054, 0.11, segs=14, mat_idx=0, axis='Y')
    # Head (slightly elongated anime-clean oval)
    add_sphere(bm, (0.01, 0.74, 0.0), (0.115, 0.132, 0.105), segs=18, rings=12, mat_idx=0)
    # Nose bump facing +X
    add_sphere(bm, (0.124, 0.725, 0.0), (0.024, 0.026, 0.018), segs=10, rings=8, mat_idx=0)
    # Bright cyan swim cap sitting snugly over top/back of head
    add_sphere(bm, (-0.008, 0.77, 0.0), (0.118, 0.118, 0.110), segs=18, rings=12, mat_idx=3)
    # Red stripe along swim cap center
    add_sphere(bm, (-0.008, 0.78, 0.0), (0.121, 0.115, 0.028), segs=16, rings=10, mat_idx=1)
    # Goggles frame & glowing mirror lenses facing +X
    add_box(bm, (0.098, 0.755, 0.0), (0.042, 0.048, 0.155), mat_idx=5)
    add_sphere(bm, (0.118, 0.755, 0.042), (0.022, 0.024, 0.032), segs=12, rings=8, mat_idx=4)
    add_sphere(bm, (0.118, 0.755, -0.042), (0.022, 0.024, 0.032), segs=12, rings=8, mat_idx=4)
    # Strap around cap
    add_cyl(bm, (-0.005, 0.755, 0.0), 0.112, 0.112, 0.022, segs=18, mat_idx=5, axis='Y')

    finalize_mesh(
        "Diver_Torso", bm,
        [m_skin, m_suit_r, m_suit_w, m_cap, m_goggle, m_goggle_fr],
        col, smooth=True, box_uv=True, uv_scale=1.2
    )

    # --- Arms (pivot at shoulder (0,0,0), extends downward along -Y) ---
    for side, name in ((-1, "Diver_Arm_L"), (1, "Diver_Arm_R")):
        bm = bmesh.new()
        arm_prof = [
            (0.03,  0.0, 0.0, 0.056, 0.056),
            (-0.04, 0.0, 0.0, 0.058, 0.058),
            (-0.18, 0.0, 0.0, 0.048, 0.048),
            (-0.30, 0.0, 0.0, 0.042, 0.042),
            (-0.46, 0.005, 0.0, 0.036, 0.034),
            (-0.56, 0.008, 0.0, 0.028, 0.024),
        ]
        add_loft_along_y(bm, arm_prof, segs=12, mat_idx=0, cap=True)
        # Flat diving hand blade (aligned so palms meet on clean vertical entry!)
        add_box(bm, (0.008, -0.635, 0.0), (0.072, 0.15, 0.026), mat_idx=0)
        # Sport wristband accent near wrist
        add_cyl(bm, (0.008, -0.535, 0.0), 0.034, 0.034, 0.042, segs=12, mat_idx=1, axis='Y')
        finalize_mesh(name, bm, [m_skin, m_suit_r], col, smooth=True, box_uv=True, uv_scale=1.5)

    # --- Thighs (pivot at hip (0,0,0), extends downward along -Y) ---
    for side, name in ((-1, "Diver_Thigh_L"), (1, "Diver_Thigh_R")):
        bm = bmesh.new()
        th_prof = [
            (0.03,  0.0, 0.0, 0.088, 0.084),
            (-0.08, 0.0, 0.0, 0.086, 0.082),
            (-0.24, 0.0, 0.0, 0.074, 0.070),
            (-0.41, 0.0, 0.0, 0.058, 0.056),
            (-0.45, 0.0, 0.0, 0.054, 0.052),
        ]
        add_loft_along_y(bm, th_prof, segs=14, mat_idx=0, cap=True)
        # Red swim-trunk leg cuff
        cuff_prof = [
            (0.03,  0.0, 0.0, 0.092, 0.088),
            (-0.14, 0.0, 0.0, 0.085, 0.081),
        ]
        add_loft_along_y(bm, cuff_prof, segs=14, mat_idx=1, cap=True)
        finalize_mesh(name, bm, [m_skin, m_suit_r], col, smooth=True, box_uv=True, uv_scale=1.5)

    # --- Shins + Pointed Feet (pivot at knee (0,0,0), extends downward along -Y) ---
    for side, name in ((-1, "Diver_Shin_L"), (1, "Diver_Shin_R")):
        bm = bmesh.new()
        sh_prof = [
            (0.02,  0.0, 0.0, 0.054, 0.052),
            (-0.12, -0.008, 0.0, 0.058, 0.054),
            (-0.28, -0.005, 0.0, 0.044, 0.042),
            (-0.41, 0.0, 0.0, 0.034, 0.032),
            (-0.56, 0.015, 0.0, 0.038, 0.022),  # pointed toes
        ]
        add_loft_along_y(bm, sh_prof, segs=12, mat_idx=0, cap=True)
        finalize_mesh(name, bm, [m_skin], col, smooth=True, box_uv=True, uv_scale=1.5)

    return export_collection_glb(col, "diver.glb")


# ===========================================================================
# 3. PROPS.GLB — Poolside Destructibles & Debris
# ===========================================================================
def build_props_glb():
    clear_scene()
    col = ensure_collection("Props")

    m_white = make_mat("Mat_PropWhite", (0.94, 0.96, 0.99), roughness=0.38)
    m_blue = make_mat("Mat_PropBlue", (0.06, 0.32, 0.72), roughness=0.35)
    m_navy = make_mat("Mat_JudgeSuit", (0.08, 0.14, 0.28), roughness=0.58)
    m_skin = make_mat("Mat_JudgeSkin", (0.94, 0.76, 0.62), roughness=0.48)
    m_dark = make_mat("Mat_CamDark", (0.10, 0.12, 0.16), roughness=0.32, metallic=0.65)
    m_metal = make_mat("Mat_PropMetal", (0.76, 0.80, 0.86), roughness=0.22, metallic=0.88)
    m_red_glow = make_mat("Mat_OnAirRed", (1.0, 0.10, 0.12), roughness=0.20, emission=(1.0, 0.12, 0.12), emission_strength=4.5)
    m_gold = make_mat("Mat_ChampGold", (0.98, 0.80, 0.24), roughness=0.18, metallic=0.85)
    m_glass = make_mat("Mat_PropGlass", (0.78, 0.95, 1.0), roughness=0.06, metallic=0.15, alpha=0.65)
    m_screen = make_scoreboard_mat("Mat_ScoreBoardScreen")
    m_water = make_mat("Mat_WaterDrop", (0.48, 0.88, 1.0), roughness=0.04, metallic=0.05, alpha=0.82)

    # --- Judge_Desk (centered at origin, bottom Y=0, faces -X toward pool) ---
    bm = bmesh.new()
    # Long blue-skirted table (length along Z)
    add_box(bm, (0.0, 0.42, 0.0), (0.85, 0.78, 4.4), mat_idx=1)
    add_box(bm, (0.0, 0.84, 0.0), (0.98, 0.08, 4.6), mat_idx=0)
    # 3 seated judges + score consoles
    for jz in (-1.35, 0.0, 1.35):
        # White score pad on desk
        add_box(bm, (-0.22, 0.95, jz), (0.28, 0.18, 0.42), mat_idx=0, rot_euler_t=(0, 0, -0.35))
        # Chair back
        add_box(bm, (0.78, 0.52, jz), (0.12, 0.96, 0.52), mat_idx=4)
        # Judge torso (navy blazer) & white shirt collar
        add_box(bm, (0.58, 1.15, jz), (0.36, 0.62, 0.48), mat_idx=2)
        add_box(bm, (0.40, 1.32, jz), (0.06, 0.24, 0.16), mat_idx=0)
        # Head
        add_sphere(bm, (0.56, 1.62, jz), (0.14, 0.16, 0.13), segs=12, rings=8, mat_idx=3)
        # Dark hair cap
        add_sphere(bm, (0.58, 1.68, jz), (0.145, 0.11, 0.135), segs=12, rings=8, mat_idx=4)
    finalize_mesh("Judge_Desk", bm, [m_white, m_blue, m_navy, m_skin, m_dark], col, smooth=False, uv_scale=0.5)

    # --- Broadcast_Cam_8K (bottom Y=0, lens faces -X toward dive point) ---
    bm = bmesh.new()
    # Heavy tripod legs
    for ang in (0.0, 2.094, 4.188):
        fx = math.cos(ang) * 0.58
        fz = math.sin(ang) * 0.58
        add_box(bm, (fx * 0.5, 0.72, fz * 0.5), (0.07, 1.52, 0.07), mat_idx=0,
                rot_euler_t=(fz * 0.42, 0, -fx * 0.42))
    add_cyl(bm, (0.0, 1.48, 0.0), 0.16, 0.18, 0.20, segs=12, mat_idx=1, axis='Y')
    # Camera body box
    add_box(bm, (0.12, 1.82, 0.0), (0.95, 0.48, 0.44), mat_idx=0)
    # Side silver accents & top handle
    add_box(bm, (0.12, 2.16, 0.0), (0.62, 0.08, 0.08), mat_idx=1)
    add_box(bm, (0.42, 1.98, 0.0), (0.28, 0.16, 0.22), mat_idx=1)
    # Huge telephoto lens barrel + matte hood facing -X
    add_cyl(bm, (-0.65, 1.80, 0.0), 0.16, 0.14, 0.68, segs=16, mat_idx=0, axis='X')
    add_box(bm, (-1.04, 1.80, 0.0), (0.26, 0.42, 0.50), mat_idx=0)
    # Glass front element
    add_cyl(bm, (-0.98, 1.80, 0.0), 0.14, 0.14, 0.06, segs=16, mat_idx=3, axis='X')
    # Glowing red ON AIR tally lamp
    add_box(bm, (-0.30, 2.12, 0.0), (0.12, 0.12, 0.18), mat_idx=2)
    finalize_mesh("Broadcast_Cam_8K", bm, [m_dark, m_metal, m_red_glow, m_glass], col, smooth=False, uv_scale=0.6)

    # --- Score_Board_4K (bottom Y=0, screen faces +Z & -X friendly diagonal) ---
    bm = bmesh.new()
    # Two steel truss legs
    for lx in (-2.6, 2.6):
        add_box(bm, (lx, 2.4, 0.0), (0.42, 4.8, 0.42), mat_idx=1)
        add_box(bm, (lx, 0.18, 0.0), (1.1, 0.36, 1.2), mat_idx=0)
    # Cabinet frame
    add_box(bm, (0.0, 5.1, 0.0), (8.2, 4.4, 0.65), mat_idx=0)
    # Glowing LED screen face on +Z side (facing camera!)
    geom = bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=1.0)
    sv = geom["verts"]
    # Map grid to exact X in [-3.7, 3.7], Y in [3.2, 7.0], Z = +0.35 facing +Z
    uv_layer = bm.loops.layers.uv.new("UVMap")
    for v in sv:
        u = (v.co.x + 1.0) * 0.5
        vv = (v.co.y + 1.0) * 0.5
        v.co = t2b(-3.7 + u * 7.4, 3.2 + vv * 3.8, 0.35)
    for f in bm.faces:
        if all(v in sv for v in f.verts):
            f.material_index = 2
            for loop in f.loops:
                lx = loop.vert.co.x
                ly = loop.vert.co.z
                loop[uv_layer].uv = ((lx + 3.7) / 7.4, (ly - 3.2) / 3.8)
    # Top sponsor beacon strip
    add_box(bm, (0.0, 7.42, 0.0), (7.6, 0.24, 0.30), mat_idx=3)
    finalize_mesh("Score_Board_4K", bm, [m_dark, m_metal, m_screen, m_red_glow], col, smooth=False, box_uv=False)

    # --- Vip_Champagne_Table (bottom Y=0) ---
    bm = bmesh.new()
    # Draped white round cloth
    add_cyl(bm, (0.0, 0.48, 0.0), 0.72, 0.66, 0.96, segs=18, mat_idx=0, axis='Y')
    add_cyl(bm, (0.0, 0.98, 0.0), 0.70, 0.70, 0.05, segs=18, mat_idx=0, axis='Y')
    # 3-tier golden champagne glasses
    for gx, gz in ((-0.16, -0.14), (0.16, -0.14), (-0.16, 0.14), (0.16, 0.14)):
        add_cyl(bm, (gx, 1.14, gz), 0.045, 0.068, 0.22, segs=10, mat_idx=2, axis='Y')
    for gx, gz in ((-0.09, -0.05), (0.09, -0.05), (0.0, 0.10)):
        add_cyl(bm, (gx, 1.36, gz), 0.042, 0.062, 0.20, segs=10, mat_idx=2, axis='Y')
    add_cyl(bm, (0.0, 1.56, 0.0), 0.040, 0.060, 0.20, segs=10, mat_idx=2, axis='Y')
    # Gold foil champagne bottle next to tower
    add_cyl(bm, (0.42, 1.18, 0.18), 0.065, 0.062, 0.34, segs=10, mat_idx=1, axis='Y')
    add_cyl(bm, (0.42, 1.44, 0.18), 0.024, 0.060, 0.20, segs=10, mat_idx=1, axis='Y')
    finalize_mesh("Vip_Champagne_Table", bm, [m_white, m_gold, m_glass], col, smooth=True, box_uv=True, uv_scale=0.8)

    # --- Glass_Shard ---
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=True, segments=4, radius1=0.22, radius2=0.02, depth=0.38)
    finalize_mesh("Glass_Shard", bm, [m_glass], col, smooth=False, uv_scale=1.5)

    # --- Water_Drop_Mesh ---
    bm = bmesh.new()
    add_sphere(bm, (0.0, 0.0, 0.0), (0.14, 0.20, 0.14), segs=10, rings=8, mat_idx=0)
    finalize_mesh("Water_Drop_Mesh", bm, [m_water], col, smooth=True, uv_scale=1.0)

    return export_collection_glb(col, "props.glb")


def main():
    print("=== Day 43 限界高飛び込み 3D — Building Blender 4.5 PBR GLBs ===")
    reports = [
        build_arena_glb(),
        build_diver_glb(),
        build_props_glb(),
    ]
    total_kb = sum(r["size_kb"] for r in reports)
    total_tris = sum(r["tris"] for r in reports)
    print(f"=== TOTAL: {total_kb:.1f} KB ({total_kb / 1024.0:.2f} MB) | {total_tris} tris ===")


if __name__ == "__main__":
    main()
