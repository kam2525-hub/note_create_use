#!/usr/bin/env python3
"""
Day 34 — STRIKE BREAK 3D: Commercial-Grade 3D Cinematic Opening Hook (0.00s - 2.50s)
====================================================================================
Runs headlessly in Blender 4.5 LTS using EEVEE Next + NVIDIA RTX 3050 GPU:
  - Imports REAL GLB assets from games/day34-strike-break-3d/assets/
    (alley.glb, bowling_gear.glb)
  - Places a 100-PIN MEGA PYRAMID on the glowing pin deck (reusing Pro_Pin / Crystal_Pin mesh data!)
  - 150 frames @ 60fps (2.50s), 1080x1920 vertical (9:16), JPEG Q95
  - 4 high-retention cinematic beats:
      * Frames   1–42 (0.00s–0.70s): Low-angle chase camera screaming behind the flaming plasma
                                     bowling ball ripping an outrageous banana curve across the neon lane!
      * Frames  43–58 (0.72s–0.97s): GOD POCKET 0.00mm IMPACT HITSTOP + golden torus shockwave & sparks!
      * Frames  59–120 (0.98s–2.00s): 100-PIN SLOW-MO EXPLOSION blasting radially & straight past camera!
      * Frames 121–150 (2.02s–2.50s): Ball rockets through pit with fireworks & whip-zoom cut!
"""

import argparse
import math
import random
import sys
import time
from pathlib import Path

import bpy
import bmesh
from mathutils import Euler, Vector


def t2b(tx: float, ty: float, tz: float) -> Vector:
    """Three.js Y-up (tx, ty, tz) -> Blender Z-up (tx, -tz, ty)."""
    return Vector((tx, -tz, ty))


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []
    parser = argparse.ArgumentParser(description="Render Day 34 STRIKE BREAK 3D Blender 4.5 opening hook")
    root = Path(__file__).resolve().parents[2]
    parser.add_argument("--assets-dir", type=str, default=str(root / "games" / "day34-strike-break-3d" / "assets"))
    parser.add_argument("--out-dir", type=str, default=str(root / "shorts" / "day34" / "render_cache" / "hook_frames"))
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
    scene.render.motion_blur_shutter = 0.26
    if hasattr(eevee, "motion_blur_steps"):
        eevee.motion_blur_steps = 1

    scene.view_settings.view_transform = "AgX"
    for lk in ("AgX - Punchy", "AgX - Medium High Contrast", "None"):
        try:
            scene.view_settings.look = lk
            break
        except Exception:
            pass
    scene.view_settings.exposure = 0.26
    scene.view_settings.gamma = 1.0

    scene.render.image_settings.file_format = "JPEG"
    scene.render.image_settings.quality = 95

    # Compositor neon bloom (FOG_GLOW)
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
            inp.default_value = 1.08
        elif inp.identifier == "Strength":
            inp.default_value = 0.36
        elif inp.identifier == "Size" and inp.type == "VALUE":
            inp.default_value = 0.72
    tree.links.new(rl.outputs["Image"], glare.inputs["Image"])
    tree.links.new(glare.outputs["Image"], comp.inputs["Image"])


def make_emissive_mat(name, color_rgba, strength=8.0, alpha=1.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = color_rgba
    bsdf.inputs["Emission Color"].default_value = color_rgba
    bsdf.inputs["Emission Strength"].default_value = strength
    bsdf.inputs["Roughness"].default_value = 0.2
    if alpha < 1.0 and "Alpha" in bsdf.inputs:
        bsdf.inputs["Alpha"].default_value = alpha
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


def create_torus(name, major_r, minor_r, mat, col):
    bm = bmesh.new()
    maj_segs, min_segs = 48, 12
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


def ball_pos_at_frame(f: int) -> Vector:
    """Dramatic banana curve trajectory in Three.js coords: z = -1.5 -> -15.35 (impact @ f=43) -> -21.0."""
    if f <= 43:
        u = (f - 1) / 42.0  # 0..1
        tz = -2.2 - 13.15 * u
        # Banana curve sweeping out to x=+0.76 at mid-lane then whipping hard LEFT into x=0.05!
        tx = 0.25 + 0.56 * math.sin(u * math.pi * 0.85) - 0.35 * (u ** 3)
        ty = 0.145
    elif f <= 58:
        # Hitstop hold right inside front pocket of the 100-pin pyramid!
        u = (f - 43) / 15.0
        tz = -15.35 - 0.45 * u
        tx = 0.05 - 0.04 * u
        ty = 0.145
    else:
        u = (f - 58) / 92.0
        tz = -15.80 - 6.8 * (u ** 0.85)
        tx = 0.01 - 0.18 * u
        ty = 0.145 + 0.35 * math.sin(min(1.0, u * 2.2) * math.pi)
    return t2b(tx, ty, tz)


def build_scene(assets_dir: Path, total_frames: int):
    clear_scene()
    scene = bpy.context.scene
    col = scene.collection

    # Rich dark cosmic world
    world = bpy.data.worlds.new("CosmicHookWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.012, 0.018, 0.052, 1.0)
        bg.inputs["Strength"].default_value = 0.55

    # 1. Import real alley.glb
    _, alley_objs = import_glb(str(assets_dir / "alley.glb"), "AlleyRoot", col)

    # Widen illuminated pin-deck platform slightly below main lane to prevent any z-fighting!
    bm_deck = bmesh.new()
    bmesh.ops.create_cube(bm_deck, size=1.0)
    for v in bm_deck.verts:
        v.co = Vector((v.co.x * 5.8, v.co.y * 6.0, v.co.z * 0.06)) + t2b(0.0, -0.058, -17.3)
    me_deck = bpy.data.meshes.new("MegaDeck")
    bm_deck.to_mesh(me_deck)
    bm_deck.free()
    deck_obj = bpy.data.objects.new("MegaDeck", me_deck)
    mat_deck = bpy.data.materials.new("MatMegaDeck")
    mat_deck.use_nodes = True
    nt_d = mat_deck.node_tree
    nt_d.nodes.clear()
    out_d = nt_d.nodes.new("ShaderNodeOutputMaterial")
    bsdf_d = nt_d.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf_d.inputs["Base Color"].default_value = (0.06, 0.10, 0.24, 1.0)
    bsdf_d.inputs["Metallic"].default_value = 0.72
    bsdf_d.inputs["Roughness"].default_value = 0.18
    nt_d.links.new(bsdf_d.outputs["BSDF"], out_d.inputs["Surface"])
    deck_obj.data.materials.append(mat_deck)
    col.objects.link(deck_obj)

    # 2. Import real bowling_gear.glb
    _, gear_objs = import_glb(str(assets_dir / "bowling_gear.glb"), "GearRoot", col)
    pro_pin_src = gear_objs["Pro_Pin"]
    crystal_pin_src = gear_objs["Crystal_Pin"]
    ball_obj = gear_objs["Pro_Ball"]
    ball_obj.rotation_mode = "XYZ"
    pro_pin_src.hide_render = True
    crystal_pin_src.hide_render = True

    # 3. Build 100-pin pyramid (exact deterministic explosion trajectories!)
    rng = random.Random(2201)
    pin_entries = []
    count = 0
    for row in range(13):
        if count >= 100:
            break
        zp = -15.35 - row * 0.26
        num = row + 1
        for k in range(num):
            if count >= 100:
                break
            xp = (k - row * 0.5) * 0.245
            is_crys = (row % 3 == 2)
            src = crystal_pin_src if is_crys else pro_pin_src
            p = bpy.data.objects.new(f"Pin_{count:03d}", src.data)
            p.rotation_mode = "XYZ"
            col.objects.link(p)

            # Deterministic explosion velocity outward from pocket (0.05, 0.2, -15.35)
            dx = xp - 0.05
            dz = zp - (-15.35)
            dist = math.hypot(dx, dz) + 0.08
            nx, nz = dx / dist, dz / dist
            blast_delay = max(0.0, (dist - 0.15) * 0.06)
            speed = rng.uniform(5.2, 11.8) * (1.0 + max(0.0, 1.2 - dist) * 0.35)
            # Send several foreground hero pins flying dramatically RIGHT past the camera lens!
            if count in (0, 1, 2, 4, 6, 9, 13):
                vx = rng.uniform(-2.6, 2.6)
                vy = rng.uniform(2.8, 5.8)
                vz = rng.uniform(6.5, 11.5)  # +Z toward camera!
            else:
                vx = nx * speed + rng.uniform(-2.2, 2.2)
                vy = rng.uniform(3.2, 8.8)
                vz = nz * speed * 0.72 + rng.uniform(-3.0, 2.2)
            spin = Vector((rng.uniform(-16, 16), rng.uniform(-12, 12), rng.uniform(-16, 16)))
            pin_entries.append({
                "obj": p,
                "home": t2b(xp, 0.0, zp),
                "vel_t": Vector((vx, vy, vz)),
                "spin": spin,
                "delay": blast_delay,
            })
            count += 1

    # 4. Flaming Plasma Ball Light + Emissive Trail Orbs + Shockwave Torus + Spark Pool
    mat_fire = make_emissive_mat("MatFlame", (1.0, 0.28, 0.03, 1.0), strength=6.5)
    mat_gold = make_emissive_mat("MatGoldShock", (1.0, 0.72, 0.12, 1.0), strength=8.5)
    mat_cyan = make_emissive_mat("MatCyanSpark", (0.12, 0.88, 1.0, 1.0), strength=7.5)

    ball_light = add_light("BallPlasmaLight", "POINT", ball_pos_at_frame(1), None, energy=160, color=(1.0, 0.48, 0.14), size=1.15, col=col)
    trail_orbs = []
    for i in range(12):
        orb = create_sphere(f"Trail_{i}", 0.072 * (1.0 - i / 16.0), mat_fire if i % 2 == 0 else mat_gold, col, segs=10)
        trail_orbs.append(orb)

    shock_ring = create_torus("GodShockwave", 0.35, 0.045, mat_gold, col)
    shock_ring.location = t2b(0.05, 0.32, -15.35)
    shock_ring.rotation_mode = "XYZ"
    shock_ring.rotation_euler = (math.radians(90), 0.0, 0.0)

    spark_entries = []
    for i in range(44):
        s_mat = mat_gold if i % 3 == 0 else (mat_fire if i % 3 == 1 else mat_cyan)
        sp = create_sphere(f"Spark_{i}", rng.uniform(0.025, 0.052), s_mat, col, segs=8)
        ang = rng.uniform(0, 2 * math.pi)
        elev = rng.uniform(0.1, 1.0)
        spd = rng.uniform(4.5, 14.0)
        spark_entries.append({
            "obj": sp,
            "vel_t": Vector((math.cos(ang) * spd, elev * spd, math.sin(ang) * spd)),
        })

    # 5. Crisp Cosmic Alley Lights
    add_light("PinDeckKey", "AREA", t2b(0.0, 3.2, -15.2), t2b(0.0, 0.3, -17.0), energy=640, color=(1.0, 0.96, 0.88), size=3.4, col=col)
    add_light("NeonFillL", "AREA", t2b(-2.4, 3.4, -9.0), t2b(0.0, 0.2, -11.0), energy=360, color=(0.15, 0.92, 1.0), size=2.6, col=col)
    add_light("NeonFillR", "AREA", t2b(2.4, 3.4, -9.0), t2b(0.0, 0.2, -11.0), energy=340, color=(1.0, 0.22, 0.72), size=2.6, col=col)
    add_light("RimBack", "AREA", t2b(0.0, 2.2, -19.2), t2b(0.0, 0.6, -15.0), energy=420, color=(0.45, 0.85, 1.0), size=3.2, col=col)

    # 6. Camera with subtle DoF
    cdata = bpy.data.cameras.new("HookCam")
    cdata.lens = 24.0
    cdata.clip_end = 120.0
    cam = bpy.data.objects.new("HookCam", cdata)
    cam.rotation_mode = "XYZ"
    col.objects.link(cam)
    scene.camera = cam

    def update_at_frame(f: int):
        bp = ball_pos_at_frame(f)
        ball_obj.location = bp
        ball_obj.rotation_euler = (-f * 0.42, f * 0.22, f * 0.55)
        ball_light.location = bp + Vector((0.0, -0.15, 0.32))

        # Flaming curve trail orbs (offset slightly behind ball so marble ball shines crisply!)
        for i, orb in enumerate(trail_orbs):
            tf = max(1, f - 2 - i * 2)
            op = ball_pos_at_frame(tf)
            jitter = Vector((math.sin(f * 0.8 + i) * 0.03, 0.0, math.cos(f * 0.9 + i) * 0.02))
            orb.location = op + jitter
            orb.hide_render = (f <= 2)
            sc = max(0.01, (1.0 - i / 14.0) * (1.0 if f <= 58 else 0.72))
            orb.scale = (sc, sc, sc)

        # Impact shockwave torus (frames 43..78)
        if 43 <= f <= 82:
            u = (f - 43) / 39.0
            shock_ring.hide_render = False
            sc = 0.6 + u * 8.5
            shock_ring.scale = (sc, sc, 0.35 + (1.0 - u) * 0.85)
        else:
            shock_ring.hide_render = True

        # Explosion sparks (frames 43..145)
        impact_origin = t2b(0.05, 0.26, -15.35)
        for sp_info in spark_entries:
            sp = sp_info["obj"]
            if f < 43:
                sp.hide_render = True
            else:
                dt_s = (f - 43) / 60.0
                # Slow-mo stretch after hitstop for dramatic cinematic feel
                t_eff = dt_s * (0.48 if f <= 115 else 0.82)
                vt = sp_info["vel_t"]
                px = vt.x * t_eff
                py = vt.y * t_eff - 4.5 * t_eff * t_eff
                pz = vt.z * t_eff
                sp.location = impact_origin + t2b(px, py, pz)
                sp.hide_render = (f > 138)
                sc = max(0.05, 1.0 - dt_s * 0.58)
                sp.scale = (sc, sc, sc)

        # 100-pin explosion physics!
        for pe in pin_entries:
            p = pe["obj"]
            if f < 43:
                p.location = pe["home"]
                p.rotation_euler = (0.0, 0.0, 0.0)
            else:
                dt_p = max(0.0, (f - 43) / 60.0 - pe["delay"])
                if dt_p <= 0.0:
                    p.location = pe["home"]
                    p.rotation_euler = (0.0, 0.0, 0.0)
                else:
                    # Epic slow-mo pin cloud staying airborne all the way to cut @ frame 150!
                    t_eff = dt_p * (0.42 if f <= 150 else 0.85)
                    vt = pe["vel_t"]
                    ox = vt.x * t_eff
                    oy = max(0.0, vt.y * t_eff - 4.2 * t_eff * t_eff)
                    oz = vt.z * t_eff
                    p.location = pe["home"] + t2b(ox, oy, oz)
                    sp = pe["spin"]
                    p.rotation_euler = (sp.x * t_eff, sp.y * t_eff, sp.z * t_eff)

        # Dynamic cinematic camera!
        if f <= 42:
            # Low screaming chase cam following banana curve behind the plasma ball!
            u = (f - 1) / 41.0
            c_loc = bp + t2b(-0.22 * (1.0 - u), 0.72 + 0.25 * u, 2.55 - 0.35 * u)
            c_tgt = bp + t2b(-0.08, 0.22, -4.5)
        elif f <= 58:
            # Dramatic hitstop side-angle close-up on the GOD POCKET impact!
            u = (f - 42) / 16.0
            c_loc = t2b(-1.35 + 0.15 * u, 1.05, -11.4 + 0.25 * u)
            c_tgt = t2b(0.05, 0.38, -15.35)
        elif f <= 120:
            # Hero wide orbit tracking the 100-pin slow-mo shrapnel exploding toward camera!
            u = (f - 58) / 62.0
            ang = -0.32 + u * 0.68
            c_loc = t2b(math.sin(ang) * 2.15, 1.15 + 0.55 * u, -10.8 + 1.6 * u)
            c_tgt = t2b(0.0, 0.95, -15.8)
        else:
            # Whip zoom forward into the flaming pit shower for cut to Shot 2!
            u = (f - 120) / 30.0
            c_loc = t2b(0.45 * (1.0 - u), 1.65 - 0.45 * u, -9.2 - 3.6 * u)
            c_tgt = t2b(0.0, 0.85, -17.5)

        cam.location = c_loc
        direction = c_tgt - c_loc
        cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()

    return update_at_frame


def main():
    args = parse_args()
    assets_dir = Path(args.assets_dir).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    update_at_frame = build_scene(assets_dir, args.frames)
    # Apply vertical 1080x1920, EEVEE Next samples, AgX Punchy, bloom & JPEG AFTER clear_scene()!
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
