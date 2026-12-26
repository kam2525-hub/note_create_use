#!/usr/bin/env python3
"""
Day 41 — 限界スキージャンプ 3D (SKY JUMP BREAK 3D):
Commercial-Grade 3D Cinematic Opening Hook (0.00s - 2.50s, 150 frames @ 60fps, 1080x1920)
=========================================================================================
Runs headlessly in Blender 4.5 LTS using EEVEE Next + GPU:
  - Imports REAL GLB assets from games/day36-ski-jump-3d/assets/
    (stadium.glb, skier_gear.glb, props.glb)
  - Obeys SHORTS_RULES.md 0.00s Disaster Hook Rule:
      * Frame 1 (0.00s): INSTANT MID-DESTRUCTION! Giant snow boulder (r=3.2m with broken skis & helmet)
                         is ALREADY smashing right through the glass Broadcast Booth at the finish area
                         with 48 beveled glass shards & 36 snow chunks exploding toward the camera
                         while the giant 4K Jumbotron scoreboard begins toppling!
      * Frames 1–150 (0.00s–2.50s): Bullet-time shatter morphing into dynamic pull-back shot showing
                                    the entire domino destruction across the illuminated night arena.
"""

import argparse
import math
import random
import sys
import time
from pathlib import Path

import bpy
from mathutils import Vector, Euler


def t2b(tx: float, ty: float, tz: float) -> Vector:
    """Three.js Y-up (tx, ty, tz) -> Blender Z-up (tx, -tz, ty)."""
    return Vector((tx, -tz, ty))


def parse_args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    parser = argparse.ArgumentParser(description="Render Day 41 Ski Jump Blender 4.5 opening hook")
    root = Path(__file__).resolve().parents[2]
    parser.add_argument("--assets-dir", type=str, default=str(root / "games" / "day41-ski-jump-3d" / "assets"))
    parser.add_argument("--out-dir", type=str, default=str(root / "shorts" / "day41" / "render_cache" / "hook_frames"))
    parser.add_argument("--fps", type=int, default=60)
    parser.add_argument("--frames", type=int, default=150)
    parser.add_argument("--width", type=int, default=1080)
    parser.add_argument("--height", type=int, default=1920)
    parser.add_argument("--samples", type=int, default=14)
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
        eevee.shadow_resolution_scale = 0.80
    if hasattr(eevee, "use_raytracing"):
        eevee.use_raytracing = False

    scene.render.use_motion_blur = False
    scene.view_settings.view_transform = "AgX"
    for lk in ("AgX - Punchy", "AgX - Medium High Contrast", "None"):
        try:
            scene.view_settings.look = lk
            break
        except Exception:
            pass
    scene.view_settings.exposure = 0.12
    scene.view_settings.gamma = 1.0

    scene.render.image_settings.file_format = "JPEG"
    scene.render.image_settings.quality = 94

    scene.use_nodes = True
    tree = scene.node_tree
    tree.nodes.clear()
    rl = tree.nodes.new("CompositorNodeRLayers")
    glare = tree.nodes.new("CompositorNodeGlare")
    comp = tree.nodes.new("CompositorNodeComposite")
    glare.glare_type = "FOG_GLOW"
    glare.quality = "MEDIUM"
    for inp in glare.inputs:
        if inp.identifier == "Highlights Threshold":
            inp.default_value = 1.15
        elif inp.identifier == "Strength":
            inp.default_value = 0.34
        elif inp.identifier == "Size" and inp.type == "VALUE":
            inp.default_value = 0.65
    tree.links.new(rl.outputs["Image"], glare.inputs["Image"])
    tree.links.new(glare.outputs["Image"], comp.inputs["Image"])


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
    elif ltype == "SUN":
        ldata.angle = math.radians(2.5)
    lobj = bpy.data.objects.new(name, ldata)
    lobj.location = loc
    if target is not None:
        direction = Vector(target) - Vector(loc)
        lobj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    col.objects.link(lobj)
    return lobj


def clone_obj(src, name, col):
    o = bpy.data.objects.new(name, src.data)
    col.objects.link(o)
    return o


def main():
    args = parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    assets_dir = Path(args.assets_dir)

    t_start = time.time()
    clear_scene()
    setup_render_engine(args.width, args.height, args.fps, args.frames, args.samples)
    scene = bpy.context.scene
    col = bpy.data.collections.new("HookScene")
    scene.collection.children.link(col)

    # Rich deep alpine night sky
    world = bpy.data.worlds.new("NightAlpine")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.028, 0.068, 0.19, 1.0)
        bg.inputs["Strength"].default_value = 0.85

    import_glb(str(assets_dir / "stadium.glb"), "StadiumRoot", col)
    _, g_map = import_glb(str(assets_dir / "skier_gear.glb"), "GearRoot", col)
    _, p_map = import_glb(str(assets_dir / "props.glb"), "PropsRoot", col)

    # Hide unused skis & templates
    for nm in ("Ski_Left", "Ski_Right"):
        if nm in g_map:
            g_map[nm].hide_render = True
    if "Aerial_Ring" in p_map:
        p_map["Aerial_Ring"].hide_render = True

    FINISH_Y = -99.2
    # Place Sponsor Wall (already splintering slightly forward/aside)
    sponsor_tpl = p_map.get("Sponsor_Wall")
    sponsors = []
    if sponsor_tpl:
        sponsor_tpl.location = t2b(-6.4, FINISH_Y, -228.0)
        s_mid = clone_obj(sponsor_tpl, "Sponsor_Mid", col)
        s_mid.location = t2b(0.2, FINISH_Y + 0.6, -229.5)
        s_r = clone_obj(sponsor_tpl, "Sponsor_R", col)
        s_r.location = t2b(6.6, FINISH_Y, -228.0)
        sponsors = [(sponsor_tpl, -1), (s_mid, 0), (s_r, 1)]

    # Place two glass Broadcast Booths (right-center booth getting obliterated!)
    booth_tpl = p_map.get("Broadcast_Booth")
    booth_l = None
    if booth_tpl:
        booth_tpl.location = t2b(2.2, FINISH_Y, -235.0)
        booth_l = clone_obj(booth_tpl, "Booth_L", col)
        booth_l.location = t2b(-5.8, FINISH_Y, -235.5)

    # Giant 4K Jumbotron scoreboard right behind
    jumbo = p_map.get("Jumbotron_Board")
    if jumbo:
        jumbo.location = t2b(0.0, FINISH_Y, -243.5)

    # Giant Snowball smashing straight through Broadcast Booth at 0.00s!
    snowball = g_map.get("Giant_Snowball")
    if snowball:
        snowball.scale = (3.25, 3.25, 3.25)

    # Create 48 glass shards + 36 snow chunks radiating from booth explosion center
    rng = random.Random(3636)
    shard_tpl = p_map.get("Glass_Shard")
    chunk_tpl = p_map.get("Snow_Chunk")
    debris = []
    if shard_tpl:
        shard_tpl.hide_render = True
        for i in range(48):
            sh = clone_obj(shard_tpl, f"GlassDeb_{i}", col)
            sc = rng.uniform(1.1, 2.5)
            sh.scale = (sc, sc, sc)
            ang = rng.uniform(0, math.pi * 2)
            spd = rng.uniform(5.5, 16.5)
            debris.append((
                sh,
                Vector((2.0 + rng.uniform(-1.8, 1.8), FINISH_Y + rng.uniform(2.2, 6.2), -234.5 + rng.uniform(-1.5, 1.5))),
                Vector((math.cos(ang) * spd, rng.uniform(4.5, 14.5), rng.uniform(4.0, 18.0))),
                Vector((rng.uniform(-10, 10), rng.uniform(-10, 10), rng.uniform(-10, 10))),
                rng.uniform(0.18, 0.42),  # pre-exploded offset at 0.00s!
            ))
    if chunk_tpl:
        chunk_tpl.hide_render = True
        for i in range(36):
            ck = clone_obj(chunk_tpl, f"SnowDeb_{i}", col)
            sc = rng.uniform(1.0, 2.8)
            ck.scale = (sc, sc, sc)
            ang = rng.uniform(0, math.pi * 2)
            spd = rng.uniform(4.0, 13.5)
            debris.append((
                ck,
                Vector((1.2 + rng.uniform(-2.6, 2.6), FINISH_Y + rng.uniform(1.2, 4.8), -232.0 + rng.uniform(-2.0, 2.0))),
                Vector((math.cos(ang) * spd, rng.uniform(3.5, 12.0), rng.uniform(3.5, 15.0))),
                Vector((rng.uniform(-8, 8), rng.uniform(-8, 8), rng.uniform(-8, 8))),
                rng.uniform(0.14, 0.36),
            ))

    # Dramatic Stadium Lighting on Finish Zone
    add_light("AlpineSun", "SUN", t2b(40, 80, -180), t2b(0, FINISH_Y, -236), energy=1.6, color=(0.74, 0.88, 1.0), size=1.0, col=col)
    add_light("SmashKey", "AREA", t2b(-6.5, FINISH_Y + 13.0, -222.0), t2b(1.5, FINISH_Y + 3.5, -236.0), energy=4200, color=(1.0, 0.94, 0.84), size=8.0, col=col)
    add_light("NeonCyan", "AREA", t2b(-12.0, FINISH_Y + 9.0, -230.0), t2b(0.0, FINISH_Y + 4.0, -238.0), energy=2600, color=(0.18, 0.85, 1.0), size=6.0, col=col)
    add_light("ImpactRed", "POINT", t2b(2.2, FINISH_Y + 5.2, -233.5), None, energy=2800, color=(1.0, 0.24, 0.22), size=2.2, col=col)
    add_light("JumboBack", "AREA", t2b(0.0, FINISH_Y + 12.0, -238.0), t2b(0.0, FINISH_Y + 7.5, -243.5), energy=1800, color=(1.0, 0.86, 0.35), size=8.0, col=col)

    cdata = bpy.data.cameras.new("HookCam")
    cdata.lens = 22.0
    cdata.clip_end = 700.0
    cobj = bpy.data.objects.new("HookCam", cdata)
    col.objects.link(cobj)
    scene.camera = cobj

    n = args.frames
    for f in range(1, n + 1):
        u = (f - 1) / max(1, n - 1)
        # Bullet-time slow at start (0..0.7s) -> ramps into full chaos explosion!
        sim_t = 0.30 * u if u < 0.30 else (0.09 + (u - 0.30) * 1.48)

        # Snowball bursts through booth into jumbotron!
        if snowball:
            sb_s = 232.2 + sim_t * 12.8
            sb_x = 1.6 - sim_t * 0.8
            snowball.location = t2b(sb_x, FINISH_Y + 3.25 + math.sin(sim_t * 4.0) * 0.15, -sb_s)
            snowball.rotation_euler = (-sim_t * 4.2, sim_t * 1.4, sim_t * 0.9)

        # Center sponsor wall tumbling away
        for sp_obj, side in sponsors:
            if side == 0:
                sp_obj.location = t2b(0.2 + sim_t * 2.5, FINISH_Y + 0.6 + max(0.0, 4.8 * sim_t - 4.2 * sim_t * sim_t), -229.5 - sim_t * 6.5)
                sp_obj.rotation_euler = (-sim_t * 3.8, sim_t * 1.8, sim_t * 0.9)
            else:
                sp_obj.location = t2b(side * (6.4 + sim_t * 2.2), FINISH_Y + max(0.0, 2.0 * sim_t - 3.0 * sim_t * sim_t), -228.0 - sim_t * 2.5)
                sp_obj.rotation_euler = (-sim_t * 1.2, side * sim_t * 1.4, 0.0)

        # Broadcast booth shattering & tipping backward!
        if booth_tpl:
            booth_tpl.location = t2b(2.2 + sim_t * 2.8, FINISH_Y + max(0.0, 3.6 * sim_t - 4.5 * sim_t * sim_t), -235.0 - sim_t * 4.2)
            booth_tpl.rotation_euler = (-0.12 - sim_t * 1.15, sim_t * 0.55, sim_t * 0.45)
        if booth_l:
            booth_l.location = t2b(-5.8 - max(0.0, sim_t - 0.15) * 1.8, FINISH_Y, -235.5 - max(0.0, sim_t - 0.15) * 2.0)
            booth_l.rotation_euler = (-max(0.0, sim_t - 0.15) * 0.5, 0.0, -max(0.0, sim_t - 0.15) * 0.35)

        # Giant 4K Jumbotron buckling forward/backward dramatically!
        if jumbo:
            jt = max(0.0, sim_t - 0.22)
            jumbo.location = t2b(0.0, FINISH_Y, -243.5 - jt * 2.5)
            jumbo.rotation_euler = (-0.06 - jt * 0.95, 0.0, jt * 0.12)

        # Update flying glass shards & snow chunks
        for obj, p0, vel, rot_spd, pre_t in debris:
            dt = pre_t + sim_t * 0.95
            px = p0.x + vel.x * dt
            py = max(FINISH_Y + 0.15, p0.y + vel.y * dt - 0.5 * 14.0 * dt * dt)
            pz = p0.z + vel.z * dt
            obj.location = t2b(px, py, pz)
            obj.rotation_euler = (rot_spd.x * dt, rot_spd.y * dt, rot_spd.z * dt)

        # Hero vertical camera: close mid-explosion -> slight dramatic pull-back + impact shake
        shake = 0.28 * math.exp(-u * 4.0) * math.sin(f * 1.9)
        cam_x = -2.2 - 1.8 * u + shake
        cam_y = FINISH_Y + 4.4 + 2.8 * u + shake * 0.6
        cam_z = -221.5 + 8.5 * u
        cobj.location = t2b(cam_x, cam_y, cam_z)
        look = t2b(0.8, FINISH_Y + 3.8 + 1.2 * u, -236.0)
        direction = look - cobj.location
        cobj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()

        scene.frame_set(f)
        scene.render.filepath = str(out_dir / f"frame_{f:04d}.jpg")
        bpy.ops.render.render(write_still=True)

    print(f"[Blender Hook Day 41] Rendered {n} frames in {time.time() - t_start:.1f}s -> {out_dir}")


if __name__ == "__main__":
    main()
