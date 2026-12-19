#!/usr/bin/env python3
"""
Day 35 — 限界スウィッシュ 3D (SWISH BREAK 3D):
Commercial-Grade 3D Cinematic Opening Hook (0.00s - 2.50s, 150 frames @ 60fps, 1080x1920)
=========================================================================================
Runs headlessly in Blender 4.5 LTS using EEVEE Next + NVIDIA RTX 3050 GPU:
  - Imports REAL GLB assets from games/day35-swish-break-3d/assets/
    (arena.glb, hoop_gear.glb, props.glb)
  - Builds a towering 10-RING VERTICAL MEGA TOWER (alternating Pro_Rim & Gold_Rim + woven 3D nylon nets)
  - Obeys SHORTS_RULES.md 0.00s Disaster Hook Rule:
      * Frame 1 (0.00s): INSTANT MID-EXPLOSION! Flaming plasma basketball is ALREADY shattering the top
                         tempered-glass backboard with 64 gleaming 3D crystal shards & golden shockwave!
      * Frames 1–42 (0.00s–0.70s): Bullet-time glass explosion flying past the close-up hero camera
                                   as the ball plunges into Ring #1!
      * Frames 43–150 (0.72s–2.50s): Vertical dive camera plunging alongside the flaming basketball
                                     as it rips cleanly through ALL 10 HOOPS (#1 -> #10) with golden
                                     shockwave bursts & upward net flips!
"""

import argparse
import math
import random
import sys
import time
from pathlib import Path

import bpy
import bmesh
from mathutils import Vector


def t2b(tx: float, ty: float, tz: float) -> Vector:
    """Three.js Y-up (tx, ty, tz) -> Blender Z-up (tx, -tz, ty)."""
    return Vector((tx, -tz, ty))


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []
    parser = argparse.ArgumentParser(description="Render Day 35 SWISH BREAK 3D Blender 4.5 opening hook")
    root = Path(__file__).resolve().parents[2]
    parser.add_argument("--assets-dir", type=str, default=str(root / "games" / "day35-swish-break-3d" / "assets"))
    parser.add_argument("--out-dir", type=str, default=str(root / "shorts" / "day35" / "render_cache" / "hook_frames"))
    parser.add_argument("--fps", type=int, default=60)
    parser.add_argument("--frames", type=int, default=150)
    parser.add_argument("--width", type=int, default=1080)
    parser.add_argument("--height", type=int, default=1920)
    parser.add_argument("--samples", type=int, default=16)
    parser.add_argument("--preview-frames", type=str, default="")
    return parser.parse_args(argv)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def setup_render_engine(width: int, height: int, fps: int, frames: int, samples: int):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.fps = fps
    scene.frame_start = 1
    scene.frame_end = frames
    scene.frame_current = 1

    eevee = scene.eevee
    eevee.taa_render_samples = samples
    if hasattr(eevee, "use_shadows"):
        eevee.use_shadows = True
    if hasattr(eevee, "shadow_resolution_scale"):
        eevee.shadow_resolution_scale = 0.85
    if hasattr(eevee, "use_raytracing"):
        eevee.use_raytracing = False

    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.24
    if hasattr(eevee, "motion_blur_steps"):
        eevee.motion_blur_steps = 1

    scene.view_settings.view_transform = "AgX"
    for lk in ("AgX - Punchy", "AgX - Medium High Contrast", "None"):
        try:
            scene.view_settings.look = lk
            break
        except Exception:
            pass
    scene.view_settings.exposure = 0.28
    scene.view_settings.gamma = 1.0

    scene.render.image_settings.file_format = "JPEG"
    scene.render.image_settings.quality = 95

    scene.use_nodes = True
    tree = scene.node_tree
    tree.nodes.clear()
    rl = tree.nodes.new("CompositorNodeRLayers")
    glare = tree.nodes.new("CompositorNodeGlare")
    comp = tree.nodes.new("CompositorNodeComposite")
    glare.glare_type = "FOG_GLOW"
    glare.quality = "HIGH"
    for inp in glare.inputs:
        if inp.identifier == "Highlights Threshold":
            inp.default_value = 1.06
        elif inp.identifier == "Strength":
            inp.default_value = 0.38
        elif inp.identifier == "Size" and inp.type == "VALUE":
            inp.default_value = 0.70
    tree.links.new(rl.outputs["Image"], glare.inputs["Image"])
    tree.links.new(glare.outputs["Image"], comp.inputs["Image"])


def make_emissive_mat(name, color_rgba, strength=8.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = color_rgba
    bsdf.inputs["Emission Color"].default_value = color_rgba
    bsdf.inputs["Emission Strength"].default_value = strength
    bsdf.inputs["Roughness"].default_value = 0.18
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def import_glb(filepath: str, root_name: str, col):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=filepath)
    added = [o for o in bpy.data.objects if o not in before]
    root = bpy.data.objects.new(root_name, None)
    col.objects.link(root)
    for o in added:
        if o.parent is None:
            o.parent = root
    return root, {o.name: o for o in added}


def add_light(name, ltype, loc, target, energy, color, size, col):
    ldata = bpy.data.lights.new(name, type=ltype)
    ldata.energy = energy
    ldata.color = color
    if ltype == "AREA":
        ldata.size = size
    elif ltype == "POINT":
        ldata.shadow_soft_size = size
    lobj = bpy.data.objects.new(name, ldata)
    lobj.location = loc
    if target is not None:
        direction = Vector(target) - Vector(loc)
        lobj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    col.objects.link(lobj)
    return lobj


def create_sphere(name, radius, mat, col, segs=12):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=max(8, segs // 2), radius=radius)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    obj = bpy.data.objects.new(name, me)
    obj.data.materials.append(mat)
    col.objects.link(obj)
    return obj


def create_torus_xy(name, major_r, minor_r, mat, col):
    bm = bmesh.new()
    maj_segs, min_segs = 44, 12
    rings = []
    for i in range(maj_segs):
        a = 2.0 * math.pi * i / maj_segs
        ca, sa = math.cos(a), math.sin(a)
        ring = []
        for j in range(min_segs):
            b = 2.0 * math.pi * j / min_segs
            r = major_r + minor_r * math.cos(b)
            ring.append(bm.verts.new((r * ca, r * sa, minor_r * math.sin(b))))
        rings.append(ring)
    for i in range(maj_segs):
        inext = (i + 1) % maj_segs
        for j in range(min_segs):
            jnext = (j + 1) % min_segs
            bm.faces.new((rings[i][j], rings[inext][j], rings[inext][jnext], rings[i][jnext]))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    obj = bpy.data.objects.new(name, me)
    obj.data.materials.append(mat)
    col.objects.link(obj)
    return obj


def create_woven_net_mesh(name, mat_net, col):
    """Builds a thick 3D diamond braided white basketball net in Blender XY/Z space around (0,0,0)."""
    bm = bmesh.new()
    n_cols = 12
    base_r = [0.228, 0.194, 0.164, 0.146, 0.140, 0.152]
    base_z = [-0.014, -0.094, -0.180, -0.268, -0.354, -0.436]
    nodes = []
    for r_i in range(len(base_r)):
        row = []
        for c_i in range(n_cols):
            ang = 2.0 * math.pi * c_i / n_cols
            row.append(Vector((base_r[r_i] * math.cos(ang), base_r[r_i] * math.sin(ang), base_z[r_i])))
        nodes.append(row)

    hw = 0.0038
    for r_i in range(len(base_r) - 1):
        for c_i in range(n_cols):
            for p0, p1 in ((nodes[r_i][c_i], nodes[r_i + 1][(c_i + 1) % n_cols]), (nodes[r_i][(c_i + 1) % n_cols], nodes[r_i + 1][c_i])):
                tx, ty = -(p0.y + p1.y) * 0.5, (p0.x + p1.x) * 0.5
                tl = max(1e-5, math.hypot(tx, ty))
                off = Vector((tx / tl * hw, ty / tl * hw, 0.0))
                v0 = bm.verts.new(p0 - off)
                v1 = bm.verts.new(p0 + off)
                v2 = bm.verts.new(p1 + off)
                v3 = bm.verts.new(p1 - off)
                try:
                    bm.faces.new((v0, v1, v2, v3))
                except ValueError:
                    pass
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    obj.data.materials.append(mat_net)
    col.objects.link(obj)
    return obj


HOOP_Z = -6.80
TOP_Y = 6.95
STEP_Y = 0.50


def ball_pos_three_at_frame(f: int) -> tuple[float, float, float]:
    """
    Frame 1 (0.00s): Already smashing top backboard & entering Ring #1 at (0.0, 7.18, -6.92)!
    Frames 1..34: Bullet-time slow-mo rebound off shattered top frame straight into Ring #1 (y=6.95)!
    Frames 35..142: High-speed vertical plunge down all 10 stacked hoops (y=6.95 -> y=2.10)!
    Frames 143..150: Slam bounce off gleaming maple floor!
    """
    if f <= 34:
        u = (f - 1) / 33.0
        tx = 0.03 * (1.0 - u)
        ty = 7.22 - 0.30 * (u ** 1.15)
        tz = -6.95 + 0.15 * u
    elif f <= 140:
        u = (f - 34) / 106.0
        tx = 0.0
        ty = 6.92 - 4.92 * (u ** 1.08)
        tz = HOOP_Z
    else:
        u = (f - 140) / 10.0
        tx = 0.0
        ty = 2.00 - 1.88 * u
        tz = HOOP_Z + 0.12 * u
    return (tx, ty, tz)


def build_scene(assets_dir: Path):
    clear_scene()
    scene = bpy.context.scene
    col = scene.collection

    world = bpy.data.worlds.new("SwishHookWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.012, 0.020, 0.058, 1.0)
        bg.inputs["Strength"].default_value = 0.62

    # 1. Import Arena (winch Jumbotron up cleanly above 10-Ring Tower!)
    _, arena_objs = import_glb(str(assets_dir / "arena.glb"), "ArenaRoot", col)
    if "Overhead_Jumbotron" in arena_objs:
        arena_objs["Overhead_Jumbotron"].location = t2b(0.0, 11.4, -6.80)

    # 2. Import Hoop Gear & Props
    _, gear_objs = import_glb(str(assets_dir / "hoop_gear.glb"), "GearRoot", col)
    _, prop_objs = import_glb(str(assets_dir / "props.glb"), "PropsRoot", col)

    ball_obj = gear_objs["Pro_Basketball"]
    ball_obj.rotation_mode = "XYZ"
    pro_rim_src = gear_objs["Pro_Rim"]
    gold_rim_src = gear_objs["Gold_Rim"]
    bb_frame_src = gear_objs["Backboard_Frame"]
    bb_glass_src = gear_objs["Backboard_Glass"]
    stanchion_obj = gear_objs["Stanchion_Base"]
    stanchion_obj.location = t2b(0.0, 0.0, -8.55)

    for src in (pro_rim_src, gold_rim_src, bb_frame_src, bb_glass_src):
        src.hide_render = True
    for k, o in prop_objs.items():
        if k == "Courtside_VIP_Rig":
            o.location = t2b(2.45, 0.0, -7.85)
        else:
            o.hide_render = True

    shard_src = prop_objs["Glass_Shard"]

    mat_net = make_emissive_mat("MatNylonNet", (0.96, 0.98, 1.0, 1.0), strength=1.55)
    mat_fire = make_emissive_mat("MatFlame", (1.0, 0.30, 0.04, 1.0), strength=7.2)
    mat_gold = make_emissive_mat("MatGoldShock", (1.0, 0.78, 0.14, 1.0), strength=9.0)
    mat_crimson = make_emissive_mat("MatCrimsonShock", (1.0, 0.18, 0.32, 1.0), strength=8.5)
    mat_shard_glow = make_emissive_mat("MatCrystalGlow", (0.72, 0.94, 1.0, 1.0), strength=4.2)

    net_template = create_woven_net_mesh("NetTemplate", mat_net, col)
    net_template.hide_render = True

    # 3. Build the 10-Ring Vertical Mega Tower!
    hoop_entries = []
    for i in range(10):
        ry = TOP_Y - i * STEP_Y
        is_gold = (i == 0 or i == 9 or i % 2 == 1)
        r_src = gold_rim_src if is_gold else pro_rim_src
        rim = bpy.data.objects.new(f"TowerRim_{i}", r_src.data)
        rim.location = t2b(0.0, ry, HOOP_Z)
        col.objects.link(rim)

        net = bpy.data.objects.new(f"TowerNet_{i}", net_template.data)
        net.location = t2b(0.0, ry, HOOP_Z)
        col.objects.link(net)

        if i in (0, 3, 6, 9):
            frm = bpy.data.objects.new(f"TowerBBFrame_{i}", bb_frame_src.data)
            frm.location = t2b(0.0, ry + 0.33, HOOP_Z - 0.32)
            if i > 0:
                frm.scale = (0.88, 1.0, 0.75)
            col.objects.link(frm)
            # Note: Top backboard (i==0) glass is ALREADY SHATTERING at Frame 1 (0.00s)!
            if i > 0:
                gls = bpy.data.objects.new(f"TowerBBGlass_{i}", bb_glass_src.data)
                gls.location = t2b(0.0, ry + 0.33, HOOP_Z - 0.32)
                gls.scale = (0.88, 1.0, 0.75)
                col.objects.link(gls)

        ring_shock = create_torus_xy(f"RingShock_{i}", 0.25, 0.026, mat_gold if is_gold else mat_fire, col)
        ring_shock.location = t2b(0.0, ry, HOOP_Z)
        ring_shock.hide_render = True
        hoop_entries.append({"ry": ry, "net": net, "shock": ring_shock})

    # Tall rear dark steel tower spine connecting all 10 hoops to floor
    bm_sp = bmesh.new()
    bmesh.ops.create_cube(bm_sp, size=1.0)
    for v in bm_sp.verts:
        v.co = Vector((v.co.x * 0.16, v.co.y * 0.16, v.co.z * 7.4)) + t2b(0.0, 3.7, HOOP_Z - 0.38)
    me_sp = bpy.data.meshes.new("TowerSpine")
    bm_sp.to_mesh(me_sp)
    bm_sp.free()
    sp_obj = bpy.data.objects.new("TowerSpine", me_sp)
    mat_spine = bpy.data.materials.new("MatDarkSpine")
    mat_spine.use_nodes = True
    bsdf_sp = mat_spine.node_tree.nodes.get("Principled BSDF")
    if bsdf_sp:
        bsdf_sp.inputs["Base Color"].default_value = (0.05, 0.07, 0.14, 1.0)
        bsdf_sp.inputs["Metallic"].default_value = 0.85
        bsdf_sp.inputs["Roughness"].default_value = 0.25
    sp_obj.data.materials.append(mat_spine)
    col.objects.link(sp_obj)

    # 4. 64 Exploding Crystal Tempered-Glass Shards ALREADY in mid-burst at Frame 1 (0.00s)!
    rng = random.Random(3501)
    shard_entries = []
    blast_origin_t = (0.0, TOP_Y + 0.33, HOOP_Z - 0.26)
    for i in range(64):
        sh = bpy.data.objects.new(f"HookShard_{i:02d}", shard_src.data.copy())
        sh.data.materials.clear()
        sh.data.materials.append(mat_shard_glow if i % 3 == 0 else shard_src.data.materials[0])
        sh.rotation_mode = "XYZ"
        sc = rng.uniform(0.85, 1.95)
        sh.scale = (sc, sc, sc)
        col.objects.link(sh)

        ox = rng.uniform(-0.82, 0.82)
        oy = rng.uniform(-0.46, 0.46)
        # At Frame 1 (t_pre = 0.08s into explosion!), shards are ALREADY visibly bursting outward!
        if i < 16:
            # Foreground hero shards screaming right toward & past the camera!
            vx = ox * 3.2 + rng.uniform(-1.5, 1.5)
            vy = oy * 2.5 + rng.uniform(0.8, 3.5)
            vz = rng.uniform(5.2, 9.5)
        else:
            vx = ox * 5.8 + rng.uniform(-2.4, 2.4)
            vy = oy * 4.2 + rng.uniform(1.2, 5.2)
            vz = rng.uniform(1.6, 6.2)
        shard_entries.append({
            "obj": sh,
            "ox": ox,
            "oy": oy,
            "vel": (vx, vy, vz),
            "rot0": (rng.uniform(0, 6.28), rng.uniform(0, 6.28), rng.uniform(0, 6.28)),
            "spin": (rng.uniform(-16, 16), rng.uniform(-16, 16), rng.uniform(-16, 16)),
        })

    # Top Backboard Crimson-Gold Explosion Shockwave visible right at Frame 1 (0.00s)!
    top_blast_ring = create_torus_xy("TopBlastRing", 0.42, 0.048, mat_crimson, col)
    top_blast_ring.rotation_mode = "XYZ"
    top_blast_ring.rotation_euler = (math.radians(90), 0.0, 0.0)

    # Flaming Plasma Trail Orbs + Ball Point Light
    ball_light = add_light("BallFlameLight", "POINT", t2b(0, TOP_Y, HOOP_Z), None, energy=240, color=(1.0, 0.52, 0.12), size=1.2, col=col)
    trail_orbs = [
        create_sphere(f"FlameOrb_{k}", 0.095 * (1.0 - k / 12.0), mat_fire if k % 2 == 0 else mat_gold, col, segs=10)
        for k in range(9)
    ]

    # 5. Dramatic Stadium Spotlights illuminating the entire 10-Ring Tower!
    add_light("TowerKeyTop", "AREA", t2b(0.0, 8.8, -2.5), t2b(0.0, 6.2, HOOP_Z), energy=920, color=(1.0, 0.96, 0.88), size=3.8, col=col)
    add_light("TowerKeyMid", "AREA", t2b(0.0, 4.8, -2.2), t2b(0.0, 4.2, HOOP_Z), energy=780, color=(1.0, 0.95, 0.88), size=3.6, col=col)
    add_light("CyanRimL", "AREA", t2b(-3.8, 5.6, -4.2), t2b(0.0, 4.8, HOOP_Z), energy=520, color=(0.15, 0.90, 1.0), size=3.0, col=col)
    add_light("OrangeRimR", "AREA", t2b(3.8, 5.6, -4.2), t2b(0.0, 4.8, HOOP_Z), energy=500, color=(1.0, 0.40, 0.12), size=3.0, col=col)

    cdata = bpy.data.cameras.new("HookCam")
    cdata.lens = 23.0
    cdata.clip_end = 120.0
    cam = bpy.data.objects.new("HookCam", cdata)
    cam.rotation_mode = "XYZ"
    col.objects.link(cam)
    scene.camera = cam

    def update_at_frame(f: int):
        bx, by, bz = ball_pos_three_at_frame(f)
        bp = t2b(bx, by, bz)
        ball_obj.location = bp
        ball_obj.rotation_euler = (-f * 0.48, f * 0.25, f * 0.18)
        ball_light.location = bp + t2b(0.0, 0.15, 0.35)

        for k, orb in enumerate(trail_orbs):
            ox, oy, oz = ball_pos_three_at_frame(max(1, f - 1 - k * 2))
            orb.location = t2b(ox + math.sin(f * 0.7 + k) * 0.025, oy + 0.06 * k, oz)

        # Top glass shatter cloud (t starts at +0.085s at Frame 1 so Frame 1 is ALREADY mid-explosion!)
        t_raw = 0.085 + (f - 1) / 60.0
        # Bullet-time slow-mo during first 34 frames, then full gravity rain
        t_sh = 0.085 + ((f - 1) / 60.0) * 0.42 if f <= 34 else 0.085 + (33 / 60.0) * 0.42 + ((f - 34) / 60.0) * 0.92
        for se in shard_entries:
            vx, vy, vz = se["vel"]
            sx = blast_origin_t[0] + se["ox"] * 0.55 + vx * t_sh
            sy = max(0.04, blast_origin_t[1] + se["oy"] * 0.55 + vy * t_sh - 4.8 * t_sh * t_sh)
            sz = blast_origin_t[2] + vz * t_sh
            se["obj"].location = t2b(sx, sy, sz)
            r0, sp = se["rot0"], se["spin"]
            se["obj"].rotation_euler = (r0[0] + sp[0] * t_sh, r0[1] + sp[1] * t_sh, r0[2] + sp[2] * t_sh)

        # Top backboard crimson blast ring (visible right at Frame 1!)
        if f <= 40:
            u = (f - 1) / 39.0
            top_blast_ring.hide_render = False
            top_blast_ring.location = t2b(0.0, TOP_Y + 0.25, HOOP_Z - 0.20)
            sc = 1.15 + u * 4.8
            top_blast_ring.scale = (sc, sc, max(0.15, 1.1 - u))
        else:
            top_blast_ring.hide_render = True

        # Per-hoop net flip & golden shockwave ring as flaming ball rips through #1 -> #10!
        for he in hoop_entries:
            ry = he["ry"]
            dy = by - ry
            net = he["net"]
            shk = he["shock"]
            if -1.45 < dy <= 0.08:
                prog = min(1.0, max(0.0, (0.08 - dy) / 1.45))
                # Dramatic NBA upward net whip & flare!
                whip = math.sin(prog * math.pi)
                net.scale = (1.0 + 0.42 * whip, 1.0 + 0.42 * whip, max(0.25, 1.0 - 0.68 * whip))
                shk.hide_render = False
                ssc = 0.85 + prog * 3.4
                shk.scale = (ssc, ssc, max(0.15, 1.2 - prog))
            else:
                net.scale = (1.0, 1.0, 1.0)
                shk.hide_render = True

        # Dynamic Vertical Cinema Camera!
        if f <= 34:
            # Frame 1..34: Hero low-angle close-up framing BOTH the exploding top glass backboard AND the 10-Ring Tower below!
            u = (f - 1) / 33.0
            c_loc = t2b(0.32 * (1.0 - u), 6.25 + 0.15 * u, -3.55 - 0.15 * u)
            c_tgt = t2b(0.0, 6.75 - 0.35 * u, HOOP_Z - 0.10)
        else:
            # Frame 35..150: Thrilling vertical dive tracking the flaming ball ripping through all 10 nets!
            u = (f - 34) / 116.0
            c_loc = t2b(math.sin(u * 3.14) * 0.42, max(1.85, by + 0.38), -3.55 + 0.45 * u)
            c_tgt = t2b(0.0, max(2.15, by - 0.32), HOOP_Z)

        cam.location = c_loc
        cam.rotation_euler = (c_tgt - c_loc).to_track_quat("-Z", "Y").to_euler()

    return update_at_frame


def main():
    args = parse_args()
    assets_dir = Path(args.assets_dir).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    update_at_frame = build_scene(assets_dir)
    setup_render_engine(args.width, args.height, args.fps, args.frames, args.samples)

    scene = bpy.context.scene
    if args.preview_frames.strip():
        frame_list = [int(x.strip()) for x in args.preview_frames.split(",") if x.strip()]
    else:
        frame_list = list(range(1, args.frames + 1))

    t0 = time.time()
    for f in frame_list:
        scene.frame_set(f)
        update_at_frame(f)
        scene.render.filepath = str(out_dir / f"frame_{f:04d}.jpg")
        bpy.ops.render.render(write_still=True)
    elapsed = time.time() - t0
    print(f"[BLENDER HOOK] Rendered {len(frame_list)} frames in {elapsed:.1f}s -> {out_dir}")


if __name__ == "__main__":
    main()
