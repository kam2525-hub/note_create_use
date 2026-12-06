#!/usr/bin/env python3
"""
Day 21 — HOMERUN DERBY 3D: Commercial-Grade 3D Cinematic Opening Hook (0.00s - 2.50s)
=====================================================================================
Runs headlessly in Blender 4.5 LTS using EEVEE Next + NVIDIA RTX GPU:
  - Imports real GLB assets from games/day21-homerun-derby-3d/assets/
    (stadium.glb, pitcher.glb, baseball_gear.glb)
  - 150 frames @ 60fps (2.50s), 1080x1920 vertical (9:16), JPEG Q95
  - 4 high-retention cinematic beats:
      * Frames   1–38 (0.00s–0.63s): 195km/h Flaming Meteor Pitch rocketing from mound
      * Frames  39–54 (0.65s–0.90s): GOD BARREL IMPACT + 0.15s Hitstop + 3D shockwave & sparks
      * Frames  55–108 (0.92s–1.80s): Moonshot Comet Tracking Shot toward TARGET 122M scoreboard
      * Frames 109–150 (1.82s–2.50s): Explosive Scoreboard Smash + 48 LED shards + Fireworks!
  - Outputs 1-indexed frames: frame_0001.jpg .. frame_0150.jpg
"""

import argparse
import math
import random
import sys
import time
from pathlib import Path

import bpy
import bmesh
from mathutils import Euler, Matrix, Vector


# ---------------------------------------------------------------------------
# Coordinate Helper: Three.js Y-up (tx, ty, tz) -> Blender Z-up (tx, -tz, ty)
# ---------------------------------------------------------------------------
def t2b(tx: float, ty: float, tz: float) -> Vector:
    return Vector((tx, -tz, ty))


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    parser = argparse.ArgumentParser(description="Render Day 21 HOMERUN DERBY 3D Blender 4.5 opening hook")
    root = Path(__file__).resolve().parents[2]
    parser.add_argument("--assets-dir", type=str, default=str(root / "games" / "day21-homerun-derby-3d" / "assets"))
    parser.add_argument("--out-dir", type=str, default=str(root / "shorts" / "day21" / "render_cache" / "hook_frames"))
    parser.add_argument("--fps", type=int, default=60)
    parser.add_argument("--frames", type=int, default=150)
    parser.add_argument("--width", type=int, default=1080)
    parser.add_argument("--height", type=int, default=1920)
    parser.add_argument("--samples", type=int, default=16)
    parser.add_argument(
        "--preview-frames",
        type=str,
        default="",
        help="Optional comma-separated 1-based frames to render (e.g. '10,45,85,130')",
    )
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
    if hasattr(eevee, "use_taa_reprojection"):
        eevee.use_taa_reprojection = True

    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.28
    if hasattr(eevee, "motion_blur_steps"):
        eevee.motion_blur_steps = 1

    # AgX Punchy night-game broadcast color management
    scene.view_settings.view_transform = "AgX"
    for look_cand in ("AgX - Punchy", "AgX - Medium High Contrast", "None"):
        try:
            scene.view_settings.look = look_cand
            break
        except Exception:
            pass
    scene.view_settings.exposure = 0.22
    scene.view_settings.gamma = 1.0

    scene.render.image_settings.file_format = "JPEG"
    scene.render.image_settings.quality = 95

    # Compositor electric neon bloom (FOG_GLOW) for plasma fire, LED scoreboard & explosions!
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
            inp.default_value = 1.15
        elif inp.identifier == "Strength":
            inp.default_value = 0.34
        elif inp.identifier == "Size" and inp.type == "VALUE":
            inp.default_value = 0.72
    tree.links.new(rl.outputs["Image"], glare.inputs["Image"])
    tree.links.new(glare.outputs["Image"], comp.inputs["Image"])


def setup_world_and_lighting():
    scene = bpy.context.scene
    world = bpy.data.worlds.new("NightBallparkWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.12, 0.16, 0.34, 1.0)  # electric stadium horizon haze
    e1 = ramp.color_ramp.elements.new(0.18)
    e1.color = (0.04, 0.07, 0.20, 1.0)                           # rich twilight indigo
    ramp.color_ramp.elements[-1].position = 0.58
    ramp.color_ramp.elements[-1].color = (0.01, 0.02, 0.06, 1.0) # deep night sky zenith

    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 0.90
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    def add_light(name, ltype, loc, target, energy, color, size=4.0):
        ldata = bpy.data.lights.new(name=name, type=ltype)
        ldata.energy = energy
        ldata.color = color
        if ltype == "AREA":
            ldata.size = size
        elif ltype == "SUN":
            ldata.angle = math.radians(size)
        lobj = bpy.data.objects.new(name=name, object_data=ldata)
        scene.collection.objects.link(lobj)
        lobj.location = loc
        direction = target - loc
        lobj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        return lobj

    # Overhead stadium floodlights (sun key + cool sky fill)
    add_light("FloodSun_Key", "SUN", t2b(-36, 52, 22), t2b(0, 0, -35), energy=3.0, color=(0.94, 0.97, 1.0), size=4.0)
    add_light("FloodSun_Fill", "SUN", t2b(42, 40, -18), t2b(0, 0, -30), energy=1.35, color=(0.78, 0.88, 1.0), size=8.0)

    # Batter's box hero key & rim lights (make carbon-gold Pro_Bat & stitched Pro_Baseball gleam!)
    add_light("Batter_WarmKey", "AREA", t2b(1.8, 3.2, 2.0), t2b(0.0, 1.25, -0.35), energy=260, color=(1.0, 0.94, 0.82), size=2.4)
    add_light("Batter_CyanRim", "AREA", t2b(-2.2, 2.4, -1.8), t2b(0.0, 1.25, -0.35), energy=220, color=(0.35, 0.88, 1.0), size=2.0)

    # Mound highlight so pitcher silhouette pops sharply at 18.44m
    add_light("Mound_Spot", "AREA", t2b(3.5, 6.5, -14.5), t2b(0.0, 1.2, -18.44), energy=1100, color=(1.0, 0.98, 0.92), size=4.5)


def import_glb_group(filepath: Path, group_name: str):
    if not filepath.exists():
        raise FileNotFoundError(f"Required GLB asset missing: {filepath}")
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(filepath))
    after = set(bpy.data.objects)
    new_objs = list(after - before)

    root = bpy.data.objects.new(group_name, None)
    bpy.context.scene.collection.objects.link(root)
    for obj in new_objs:
        obj.rotation_mode = "XYZ"
        if obj.parent is None:
            obj.parent = root
    return root, new_objs


# ---------------------------------------------------------------------------
# Procedural VFX Material & Mesh Builders
# ---------------------------------------------------------------------------
def make_emissive_mat(name: str, color_rgb, strength: float, alpha: float = 1.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (*color_rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.25
    bsdf.inputs["Emission Color"].default_value = (*color_rgb, 1.0)
    bsdf.inputs["Emission Strength"].default_value = strength
    bsdf.inputs["Alpha"].default_value = alpha
    if alpha < 0.999 and hasattr(mat, "blend_method"):
        mat.blend_method = "BLEND"
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_plasma_cone_mat(name: str, c_core, c_edge, strength: float):
    """Animated-looking fiery plasma cone shader with smooth fade toward tip."""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    if hasattr(mat, "blend_method"):
        mat.blend_method = "BLEND"
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 7.5
    noise.inputs["Detail"].default_value = 3.0

    # Combine Z length fade with noise for fiery comet tail wisps
    ramp_c = nt.nodes.new("ShaderNodeValToRGB")
    ramp_c.color_ramp.elements[0].position = 0.08
    ramp_c.color_ramp.elements[0].color = (*c_core, 1.0)
    ramp_c.color_ramp.elements[1].position = 0.72
    ramp_c.color_ramp.elements[1].color = (*c_edge, 1.0)

    ramp_a = nt.nodes.new("ShaderNodeValToRGB")
    ramp_a.color_ramp.elements[0].position = 0.0
    ramp_a.color_ramp.elements[0].color = (0.88, 0.88, 0.88, 1.0)
    e_m = ramp_a.color_ramp.elements.new(0.55)
    e_m.color = (0.45, 0.45, 0.45, 1.0)
    ramp_a.color_ramp.elements[-1].position = 1.0
    ramp_a.color_ramp.elements[-1].color = (0.0, 0.0, 0.0, 1.0)

    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp_c.inputs["Fac"])
    nt.links.new(sep.outputs["Z"], ramp_a.inputs["Fac"])
    nt.links.new(ramp_c.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(ramp_c.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = strength
    nt.links.new(ramp_a.outputs["Color"], bsdf.inputs["Alpha"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def create_flame_cone_mesh(name: str, length: float, base_r: float, mat):
    """Sculpted comet plasma tail extending along local +Z from z=0 (ball center) to z=length."""
    bm = bmesh.new()
    segs_u = 16
    segs_v = 10
    rings = []
    for iv in range(segs_v + 1):
        t = iv / segs_v  # 0 at ball -> 1 at trailing tail tip
        z = t * length
        # Slight teardrop bulge right behind ball, tapering cleanly to fiery tip
        r = base_r * (0.78 + 0.35 * math.sin(min(1.0, t * 2.5) * math.pi * 0.5)) * ((1.0 - t) ** 0.85)
        r = max(0.004, r)
        ring = []
        for iu in range(segs_u):
            ang = 2.0 * math.pi * iu / segs_u
            wob = 1.0 + 0.14 * math.sin(3.0 * ang + t * 9.0) * t
            ring.append(bm.verts.new((r * wob * math.cos(ang), r * wob * math.sin(ang), z)))
        rings.append(ring)
    for iv in range(segs_v):
        for iu in range(segs_u):
            iun = (iu + 1) % segs_u
            f = bm.faces.new((rings[iv][iu], rings[iv][iun], rings[iv + 1][iun], rings[iv + 1][iu]))
            f.smooth = True
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj


def create_torus_ring(name: str, major_r: float, minor_r: float, mat, segs_u=32, segs_v=10):
    bm = bmesh.new()
    rings = []
    for iu in range(segs_u):
        u = 2.0 * math.pi * iu / segs_u
        cu, su = math.cos(u), math.sin(u)
        ring = []
        for iv in range(segs_v):
            v = 2.0 * math.pi * iv / segs_v
            r = major_r + minor_r * math.cos(v)
            ring.append(bm.verts.new((r * cu, r * su, minor_r * math.sin(v))))
        rings.append(ring)
    for iu in range(segs_u):
        iun = (iu + 1) % segs_u
        for iv in range(segs_v):
            ivn = (iv + 1) % segs_v
            f = bm.faces.new((rings[iu][iv], rings[iun][iv], rings[iun][ivn], rings[iu][ivn]))
            f.smooth = True
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj


def create_spark_mesh(name: str, length: float, radius: float, mat):
    """Elongated diamond streak shard for blazing impact sparks & firework rays."""
    bm = bmesh.new()
    v_f = bm.verts.new((0.0, 0.0, length * 0.55))
    v_b = bm.verts.new((0.0, 0.0, -length * 0.45))
    ring = [
        bm.verts.new((radius * math.cos(2 * math.pi * k / 5), radius * math.sin(2 * math.pi * k / 5), 0.0))
        for k in range(5)
    ]
    for k in range(5):
        kn = (k + 1) % 5
        bm.faces.new((ring[k], ring[kn], v_f))
        bm.faces.new((ring[kn], ring[k], v_b))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj


def create_shard_mesh(name: str, sx: float, sy: float, sz: float, mat):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z *= sz
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj


def create_sphere_mesh(name: str, radius: float, mat, subdivs=2):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=subdivs, radius=radius)
    for f in bm.faces:
        f.smooth = True
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj


def orient_to_vector(vec: Vector, up_hint: Vector = Vector((0.0, 0.0, 1.0))) -> Euler:
    """Return Euler orienting local +Z along `vec`."""
    if vec.length < 1e-6:
        return Euler((0.0, 0.0, 0.0), "XYZ")
    return vec.normalized().to_track_quat("Z", "Y").to_euler("XYZ")


# ---------------------------------------------------------------------------
# Main Cinematic Scene Builder & Keyframe Animation (Frames 1..150 @ 60fps)
# ---------------------------------------------------------------------------
def build_scene(args):
    clear_scene()
    setup_render_engine(args.width, args.height, args.fps, args.frames, args.samples)
    setup_world_and_lighting()

    assets_dir = Path(args.assets_dir).resolve()

    # 1. Import REAL Day 21 GLBs
    _, stadium_objs = import_glb_group(assets_dir / "stadium.glb", "StadiumRoot")
    pitcher_root, pitcher_objs = import_glb_group(assets_dir / "pitcher.glb", "PitcherRoot")
    _, gear_objs = import_glb_group(assets_dir / "baseball_gear.glb", "GearRoot")

    pitcher_root.location = t2b(0.0, 0.28, -18.44)
    p_by = {o.name: o for o in pitcher_objs}
    g_by = {o.name: o for o in gear_objs}
    s_by = {o.name: o for o in stadium_objs}

    bat_obj = g_by["Pro_Bat"]
    ball_obj = g_by["Pro_Baseball"]
    # Create clean pivot rigs for bat & ball so rotations are intuitive!
    bat_rig = bpy.data.objects.new("BatRig", None)
    bpy.context.scene.collection.objects.link(bat_rig)
    bat_obj.parent = bat_rig
    bat_obj.location = Vector((0.0, 0.0, 0.0))
    bat_obj.rotation_euler = Euler((0.0, 0.0, 0.0), "XYZ")

    ball_rig = bpy.data.objects.new("BallRig", None)
    bpy.context.scene.collection.objects.link(ball_rig)
    ball_obj.parent = ball_rig
    ball_obj.location = Vector((0.0, 0.0, 0.0))

    # 2. VFX Materials
    mat_fire_outer = make_plasma_cone_mat("VFX_FireOuter", (1.0, 0.42, 0.04), (0.95, 0.08, 0.02), strength=7.5)
    mat_fire_inner = make_plasma_cone_mat("VFX_FireInner", (1.0, 0.96, 0.72), (1.0, 0.58, 0.06), strength=11.0)
    mat_gold_glow  = make_emissive_mat("VFX_GoldGlow",  (1.0, 0.82, 0.18), strength=12.0)
    mat_white_glow = make_emissive_mat("VFX_WhiteGlow", (1.0, 0.98, 0.88), strength=16.0)
    mat_cyan_glow  = make_emissive_mat("VFX_CyanGlow",  (0.08, 0.92, 1.0), strength=11.0)
    mat_red_glow   = make_emissive_mat("VFX_RedGlow",   (1.0, 0.18, 0.12), strength=10.0)
    mat_pink_glow  = make_emissive_mat("VFX_PinkGlow",  (1.0, 0.20, 0.68), strength=11.0)
    mat_dark_steel = make_emissive_mat("VFX_DarkShard", (0.08, 0.10, 0.15), strength=0.0)
    mat_crater     = make_emissive_mat("VFX_Crater",    (0.01, 0.01, 0.015), strength=0.0)
    # Zero-gloss pitch-black matte scorched blast crater (no glossy pebble highlight!)
    for node in mat_crater.node_tree.nodes:
        if node.type == "BSDF_PRINCIPLED":
            node.inputs["Roughness"].default_value = 1.0
            if "Specular IOR Level" in node.inputs:
                node.inputs["Specular IOR Level"].default_value = 0.0

    # 3. Flaming Comet Tail & Point Light attached to BallRig
    flame_outer = create_flame_cone_mesh("CometFlameOuter", length=1.65, base_r=0.145, mat=mat_fire_outer)
    flame_inner = create_flame_cone_mesh("CometFlameInner", length=1.05, base_r=0.092, mat=mat_fire_inner)

    ball_light_data = bpy.data.lights.new("BallCometLight", type="POINT")
    ball_light_data.color = (1.0, 0.52, 0.12)
    ball_light_data.energy = 160.0
    ball_light_data.shadow_soft_size = 0.25
    ball_light = bpy.data.objects.new("BallCometLight", ball_light_data)
    bpy.context.scene.collection.objects.link(ball_light)

    # 18 trailing glowing ember spheres
    rng_em = random.Random(2101)
    embers = []
    for k in range(18):
        m_e = mat_gold_glow if k % 2 == 0 else mat_red_glow
        em = create_sphere_mesh(f"Ember_{k}", radius=rng_em.uniform(0.018, 0.042), mat=m_e, subdivs=1)
        embers.append((em, rng_em.uniform(0.20, 1.65), rng_em.uniform(0.0, 6.28), rng_em.uniform(0.06, 0.24)))

    # 4. GOD BARREL Impact Shockwaves + 40 Radial Sparks + Flash Light (Frames 39..54)
    impact_ring_gold = create_torus_ring("ImpactRing_Gold", 1.0, 0.032, mat_gold_glow)
    impact_ring_cyan = create_torus_ring("ImpactRing_Cyan", 1.0, 0.022, mat_cyan_glow)
    impact_core      = create_sphere_mesh("ImpactCoreFlash", 0.14, mat_white_glow, subdivs=2)

    impact_light_data = bpy.data.lights.new("ImpactFlashLight", type="POINT")
    impact_light_data.color = (1.0, 0.90, 0.55)
    impact_light_data.energy = 0.0
    impact_light_data.shadow_soft_size = 0.35
    impact_light = bpy.data.objects.new("ImpactFlashLight", impact_light_data)
    bpy.context.scene.collection.objects.link(impact_light)

    rng_sp = random.Random(2139)
    impact_sparks = []
    for k in range(40):
        az = rng_sp.uniform(0.0, 2.0 * math.pi)
        el = rng_sp.uniform(-0.85, 0.95)
        speed = rng_sp.uniform(3.8, 12.5)
        vel = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az) * 0.55 - 0.35, math.sin(el))).normalized() * speed
        mat_s = mat_white_glow if k % 3 == 0 else (mat_gold_glow if k % 3 == 1 else mat_cyan_glow)
        sp = create_spark_mesh(f"ImpactSpark_{k}", length=rng_sp.uniform(0.18, 0.42), radius=rng_sp.uniform(0.012, 0.026), mat=mat_s)
        impact_sparks.append((sp, vel))

    # 5. Scoreboard Explosion VFX (Frames 109..150 at t2b(0, 16.0, -109.5))
    sb_hit_pos = t2b(0.0, 16.0, -109.5)
    sb_ring_gold = create_torus_ring("SB_RingGold", 1.0, 0.038, mat_gold_glow)
    sb_ring_cyan = create_torus_ring("SB_RingCyan", 1.0, 0.028, mat_cyan_glow)
    sb_fireball  = create_sphere_mesh("SB_Fireball", 1.0, mat_white_glow, subdivs=3)

    # Jagged matte-black shattered LED blast hole + glowing jagged orange-gold scorched rim!
    bm_cr = bmesh.new()
    rng_cr = random.Random(2109)
    n_jag = 24
    c_center = bm_cr.verts.new((0.0, 0.0, 0.0))
    c_ring = []
    for k in range(n_jag):
        ang = 2.0 * math.pi * k / n_jag
        rad_j = 0.72 + 0.38 * (k % 2) + rng_cr.uniform(-0.14, 0.14)
        c_ring.append(bm_cr.verts.new((rad_j * math.cos(ang), -0.05, rad_j * math.sin(ang))))
    for k in range(n_jag):
        bm_cr.faces.new((c_center, c_ring[k], c_ring[(k + 1) % n_jag]))
    bmesh.ops.recalc_face_normals(bm_cr, faces=bm_cr.faces)
    cr_mesh = bpy.data.meshes.new("SB_Crater")
    bm_cr.to_mesh(cr_mesh)
    bm_cr.free()
    sb_crater = bpy.data.objects.new("SB_Crater", cr_mesh)
    bpy.context.scene.collection.objects.link(sb_crater)
    sb_crater.data.materials.append(mat_crater)

    # Jagged glowing molten orange-red blast rim slightly behind/around crater
    bm_rim = bmesh.new()
    r_in, r_out = [], []
    for k in range(n_jag):
        ang = 2.0 * math.pi * k / n_jag
        rad_j = 0.72 + 0.38 * (k % 2) + rng_cr.uniform(-0.10, 0.10)
        r_in.append(bm_rim.verts.new((rad_j * 0.92 * math.cos(ang), 0.0, rad_j * 0.92 * math.sin(ang))))
        r_out.append(bm_rim.verts.new((rad_j * 1.16 * math.cos(ang), 0.0, rad_j * 1.16 * math.sin(ang))))
    for k in range(n_jag):
        kn = (k + 1) % n_jag
        bm_rim.faces.new((r_in[k], r_out[k], r_out[kn], r_in[kn]))
    bmesh.ops.recalc_face_normals(bm_rim, faces=bm_rim.faces)
    rim_mesh = bpy.data.meshes.new("SB_CraterRim")
    bm_rim.to_mesh(rim_mesh)
    bm_rim.free()
    sb_crater_rim = bpy.data.objects.new("SB_CraterRim", rim_mesh)
    bpy.context.scene.collection.objects.link(sb_crater_rim)
    sb_crater_rim.data.materials.append(mat_red_glow)

    sb_light_data = bpy.data.lights.new("SB_BlastLight", type="POINT")
    sb_light_data.color = (1.0, 0.78, 0.32)
    sb_light_data.energy = 0.0
    sb_light_data.shadow_soft_size = 2.5
    sb_light = bpy.data.objects.new("SB_BlastLight", sb_light_data)
    bpy.context.scene.collection.objects.link(sb_light)
    sb_light.location = t2b(0.0, 16.0, -104.0)

    # 48 Tumbling LED / Glass / Metal Shards bursting outward from Scoreboard_Target!
    rng_sh = random.Random(2199)
    sb_shards = []
    shard_mats = [mat_cyan_glow, mat_gold_glow, mat_red_glow, mat_white_glow, mat_dark_steel]
    for k in range(48):
        ox = rng_sh.uniform(-11.0, 11.0)
        oz = rng_sh.uniform(-6.0, 6.0)
        sx = rng_sh.uniform(0.75, 2.3)
        sy = rng_sh.uniform(0.18, 0.45)
        sz = rng_sh.uniform(0.65, 2.1)
        sh = create_shard_mesh(f"SB_Shard_{k}", sx, sy, sz, shard_mats[k % len(shard_mats)])
        # Burst outward toward camera (-Y in Blender = +Z Three.js) & radially!
        vel = Vector((
            ox * rng_sh.uniform(1.4, 2.8) + rng_sh.uniform(-8.0, 8.0),
            rng_sh.uniform(-46.0, -16.0),  # rockets dramatically toward viewer!
            oz * rng_sh.uniform(1.2, 2.5) + rng_sh.uniform(4.0, 18.0),
        ))
        rot_spd = Vector((rng_sh.uniform(-10, 10), rng_sh.uniform(-10, 10), rng_sh.uniform(-10, 10)))
        sb_shards.append((sh, Vector((ox, -0.3, oz)), vel, rot_spd))

    # 36 Glowing Scoreboard Electric Sparks
    sb_sparks = []
    for k in range(36):
        az = rng_sh.uniform(0.0, 2.0 * math.pi)
        vel = Vector((math.cos(az) * rng_sh.uniform(14.0, 38.0), rng_sh.uniform(-34.0, -8.0), math.sin(az) * rng_sh.uniform(12.0, 32.0)))
        sp = create_spark_mesh(f"SB_Spark_{k}", length=rng_sh.uniform(1.8, 3.6), radius=rng_sh.uniform(0.16, 0.30), mat=mat_cyan_glow if k % 2 == 0 else mat_gold_glow)
        sb_sparks.append((sp, vel))

    # 3 Celebratory Stadium Firework Starbursts blooming clearly in the upper 9:16 sky above the scoreboard!
    fw_specs = [
        (t2b(-14.0, 31.0, -116.0), 112, mat_gold_glow),
        (t2b( 13.0, 33.0, -118.0), 117, mat_cyan_glow),
        (t2b( -1.0, 38.0, -120.0), 122, mat_pink_glow),
    ]
    fw_rays = []
    rng_fw = random.Random(2177)
    for fw_idx, (center, f_start, fmat) in enumerate(fw_specs):
        for r_idx in range(18):
            phi = rng_fw.uniform(0.0, 2.0 * math.pi)
            cost = rng_fw.uniform(-0.8, 0.9)
            sint = math.sqrt(max(0.0, 1.0 - cost * cost))
            dir_v = Vector((sint * math.cos(phi), sint * math.sin(phi) * 0.4, cost)).normalized()
            ray = create_spark_mesh(f"FW_{fw_idx}_{r_idx}", length=2.4, radius=0.22, mat=fmat)
            fw_rays.append((ray, center, f_start, dir_v, rng_fw.uniform(16.0, 28.0)))

    # 6. Camera Setup (1080x1920 Vertical Cinematic)
    cam_data = bpy.data.cameras.new("HookCam")
    cam_data.lens = 22.0
    cam_data.clip_start = 0.05
    cam_data.clip_end = 500.0
    cam_obj = bpy.data.objects.new("HookCam", cam_data)
    bpy.context.scene.collection.objects.link(cam_obj)
    bpy.context.scene.camera = cam_obj

    # =========================================================================
    # CHOREOGRAPHY TIMING (Frames 1..150 @ 60fps = 2.50s)
    # =========================================================================
    F_IMPACT = 39
    F_RELEASE = 49   # 10 frames (~0.16s) dramatic GOD BARREL hitstop!
    F_SB_HIT = 109
    fps = float(args.fps)

    impact_pt = t2b(0.02, 1.26, -0.35)

    def ball_world_pos_and_vel(f: int):
        """Exact continuous ball world position & velocity vector across all 4 phases."""
        if f < F_IMPACT:
            # Phase 1: 195km/h Flaming Meteor Pitch rocketing from mound (z=-15.5) -> home plate (z=-0.35)
            p = (f - 1) / float(F_IMPACT - 1)
            # Slightly accelerating perspective rush!
            pe = p ** 1.05
            start = t2b(-0.24, 1.62, -15.5)
            pos = start.lerp(impact_pt, pe)
            # Subtle blazing late rise/drop arc
            pos.z += 0.22 * math.sin(p * math.pi)
            vel = (impact_pt - start).normalized() * 54.0
            return pos, vel
        elif f <= F_RELEASE:
            # Phase 2: GOD BARREL 0.15s Hitstop with micro-vibration right on sweet spot!
            dt = (f - F_IMPACT) / fps
            vib = Vector((0.010 * math.sin(dt * 190.0), 0.008 * math.cos(dt * 210.0), 0.010 * math.sin(dt * 165.0)))
            vel = (sb_hit_pos - impact_pt).normalized() * 60.0
            return impact_pt + vib, vel
        elif f < F_SB_HIT:
            # Phase 3: Moonshot Comet Arc rocketing from impact_pt -> dead center of Scoreboard_Target!
            p = (f - F_RELEASE) / float(F_SB_HIT - F_RELEASE)
            # Fast explosive exit slowing subtly near apex then screaming into scoreboard!
            pe = p ** 0.92
            pos = impact_pt.lerp(sb_hit_pos, pe)
            # Heroic towering home run parabola (peaks +12m above straight line!)
            arc_h = 12.5 * math.sin(pe * math.pi)
            pos.z += arc_h
            # Analytic tangent for flame tail alignment
            p2 = min(1.0, (f + 0.5 - F_RELEASE) / float(F_SB_HIT - F_RELEASE))
            pe2 = p2 ** 0.92
            pos2 = impact_pt.lerp(sb_hit_pos, pe2)
            pos2.z += 12.5 * math.sin(pe2 * math.pi)
            vel = (pos2 - pos) * fps
            if vel.length < 1e-3:
                vel = (sb_hit_pos - impact_pt).normalized() * 60.0
            return pos, vel
        else:
            return sb_hit_pos, Vector((0.0, 1.0, 0.0))

    # Keyframe every frame 1..150 cleanly!
    for f in range(1, args.frames + 1):
        t = (f - 1) / fps

        # --- A. Pitcher Follow-Through Animation on Mound ---
        p_t = min(1.0, (f - 1) / 14.0)
        if "Pitcher_ArmR" in p_by:
            p_by["Pitcher_ArmR"].rotation_euler = Euler((math.radians(-110 + 165 * p_t), math.radians(-22 * (1.0 - p_t)), 0.0), "XYZ")
            p_by["Pitcher_ArmR"].keyframe_insert("rotation_euler", frame=f)
        if "Pitcher_ArmL" in p_by:
            p_by["Pitcher_ArmL"].rotation_euler = Euler((math.radians(52 - 38 * p_t), math.radians(16), 0.0), "XYZ")
            p_by["Pitcher_ArmL"].keyframe_insert("rotation_euler", frame=f)
        if "Pitcher_LegL" in p_by:
            p_by["Pitcher_LegL"].rotation_euler = Euler((math.radians(45 * (1.0 - p_t)), 0.0, 0.0), "XYZ")
            p_by["Pitcher_LegL"].keyframe_insert("rotation_euler", frame=f)

        # --- B. Baseball + Comet Flame Tail + Trailing Embers ---
        b_pos, b_vel = ball_world_pos_and_vel(f)
        ball_rig.location = b_pos
        if f < F_IMPACT:
            b_sc = 1.18
            ball_rig.scale = Vector((b_sc, b_sc, b_sc))
            ball_obj.rotation_euler = Euler((t * 48.0, t * 22.0, t * 14.0), "XYZ")
            ball_obj.hide_render = False
        elif f <= F_RELEASE:
            # Squash-and-stretch compression right on GOD BARREL impact!
            ball_rig.scale = Vector((1.35, 0.82, 1.35))
            ball_obj.rotation_euler = Euler((t * 10.0, 0.4, 0.3), "XYZ")
            ball_obj.hide_render = False
        elif f < F_SB_HIT:
            p_m = (f - F_RELEASE) / float(F_SB_HIT - F_RELEASE)
            # Scale ball gracefully with distance so flaming comet stays crisp & unmistakable all the way to 110m!
            b_sc = 1.25 + 3.2 * (p_m ** 1.15)
            ball_rig.scale = Vector((b_sc, b_sc, b_sc))
            ball_obj.rotation_euler = Euler((t * 72.0, t * 35.0, t * 18.0), "XYZ")
            ball_obj.hide_render = False
        else:
            ball_rig.scale = Vector((0.001, 0.001, 0.001))
            ball_obj.hide_render = True

        ball_rig.keyframe_insert("location", frame=f)
        ball_rig.keyframe_insert("scale", frame=f)
        ball_obj.keyframe_insert("rotation_euler", frame=f)
        ball_obj.keyframe_insert("hide_render", frame=f)

        # Plasma Flame Cones trail strictly OPPOSITE to ball velocity (-b_vel),
        # and HIDE cleanly during the close-up GOD BARREL hitstop (F_IMPACT..F_RELEASE)
        # so the bat barrel + red-stitched baseball + shockwave rings stay 100% razor-sharp!
        trail_dir = -b_vel.normalized()
        trail_rot = orient_to_vector(trail_dir)
        if f < F_IMPACT:
            f_sc = 1.05
            for fc, mult in ((flame_outer, 1.0), (flame_inner, 0.90)):
                fc.location = b_pos + trail_dir * 0.08
                fc.rotation_euler = trail_rot
                fc.scale = Vector((f_sc * mult, f_sc * mult, f_sc))
                fc.hide_render = False
            ball_light.location = b_pos + Vector((0.0, -0.25, 0.15))
            ball_light_data.energy = 240.0
        elif f <= F_RELEASE:
            # Hide long flame cone during close-up hitstop so zero cone blocks camera!
            for fc in (flame_outer, flame_inner):
                fc.scale = Vector((0.001, 0.001, 0.001))
                fc.hide_render = True
            ball_light.location = b_pos + Vector((0.0, -0.25, 0.15))
            ball_light_data.energy = 120.0
        elif f < F_SB_HIT:
            p_m = (f - F_RELEASE) / float(F_SB_HIT - F_RELEASE)
            # Ramp flame tail in smoothly after ball clears bat (frames 50..56) so it never pokes into lens!
            ramp_in = min(1.0, (f - F_RELEASE) / 6.0)
            f_sc = (1.1 + 5.8 * (p_m ** 1.05)) * ramp_in
            for fc, mult in ((flame_outer, 1.0), (flame_inner, 0.90)):
                fc.location = b_pos + trail_dir * (0.14 * f_sc)
                fc.rotation_euler = trail_rot
                fc.scale = Vector((f_sc * mult, f_sc * mult, f_sc * 1.2))
                fc.hide_render = False
            ball_light.location = b_pos + Vector((0.0, -0.25, 0.15))
            ball_light_data.energy = 1600.0
        else:
            for fc in (flame_outer, flame_inner):
                fc.scale = Vector((0.001, 0.001, 0.001))
                fc.hide_render = True
            ball_light_data.energy = 0.0

        for fc in (flame_outer, flame_inner):
            fc.keyframe_insert("location", frame=f)
            fc.keyframe_insert("rotation_euler", frame=f)
            fc.keyframe_insert("scale", frame=f)
            fc.keyframe_insert("hide_render", frame=f)
        ball_light.keyframe_insert("location", frame=f)
        ball_light_data.keyframe_insert("energy", frame=f)

        # Trailing ember spheres peeling behind the flaming meteor!
        side_e = trail_dir.cross(Vector((0, 0, 1)))
        if side_e.length < 1e-4:
            side_e = Vector((1, 0, 0))
        side_e.normalize()
        up_e = side_e.cross(trail_dir).normalized()
        for em, lag, ang0, rad0 in embers:
            if f < F_IMPACT or (F_RELEASE + 3 <= f < F_SB_HIT):
                e_scale = 1.0 if f < F_RELEASE else (1.4 + 3.0 * ((f - F_RELEASE) / float(F_SB_HIT - F_RELEASE)))
                phase = (lag + t * 4.5) % 1.8
                ang = ang0 + t * 11.0
                r_off = rad0 * (0.4 + phase) * e_scale
                em.location = b_pos + trail_dir * (phase * 1.45 * e_scale) + (side_e * math.cos(ang) + up_e * math.sin(ang)) * r_off
                sc_em = max(0.05, (1.0 - phase / 1.8)) * e_scale
                em.scale = Vector((sc_em, sc_em, sc_em))
                em.hide_render = False
            else:
                em.scale = Vector((0.001, 0.001, 0.001))
                em.hide_render = True
            em.keyframe_insert("location", frame=f)
            em.keyframe_insert("scale", frame=f)
            em.keyframe_insert("hide_render", frame=f)

        # --- C. Pro_Bat Cocked Stance -> Explosive Whip -> GOD BARREL Impact -> Bat Flip! ---
        # Note: Pro_Bat extends along local +Z from 0.0 (knob) to 1.05 (tip), gold sweet-spot at z = 0.84!
        # At Frame 39 (impact_pt = t2b(0.02, 1.26, -0.35) = (0.02, 0.35, 1.26)), we want bat pointing
        # horizontally from right (+X) toward left (-X) so sweet-spot (local z=0.84) hits EXACTLY impact_pt!
        if f <= 30:
            # Loaded athletic ready stance in right foreground (framed cleanly without blocking mound/scoreboard!)
            p_l = (f - 1) / 29.0
            bat_rig.location = t2b(0.46 + 0.06 * p_l, 0.84 - 0.04 * p_l, 0.08 + 0.08 * p_l)
            bat_rig.rotation_euler = Euler((math.radians(-14 - 8 * p_l), math.radians(-16 - 10 * p_l), math.radians(-10)), "XYZ")
        elif f < F_IMPACT:
            # Explosive swing acceleration whip into strike zone (Frames 31..38)!
            p_w = (f - 30) / float(F_IMPACT - 30)
            pe = p_w ** 1.6
            # Start cocked right -> end horizontal across strike zone with sweet spot at impact_pt!
            p0 = t2b(0.52, 0.80, 0.16)
            p1 = impact_pt + Vector((0.83, -0.05, -0.06))  # knob on right, barrel extends -X through impact_pt!
            bat_rig.location = p0.lerp(p1, pe)
            r0 = Vector((math.radians(-22), math.radians(-26), math.radians(-10)))
            r1 = Vector((math.radians(8),   math.radians(-88), math.radians(10)))  # local +Z points along -X!
            rv = r0.lerp(r1, pe)
            bat_rig.rotation_euler = Euler((rv.x, rv.y, rv.z), "XYZ")
        elif f <= F_RELEASE:
            # GOD BARREL HITSTOP: locked squarely on the compressed flaming baseball with intense tremor!
            dt_h = (f - F_IMPACT) / fps
            bat_rig.location = impact_pt + Vector((0.83, -0.05, -0.06)) + Vector((0.0, 0.012 * math.sin(dt_h * 180), 0.008 * math.cos(dt_h * 210)))
            bat_rig.rotation_euler = Euler((math.radians(8), math.radians(-88), math.radians(10)), "XYZ")
        elif f <= 74:
            # Explosive follow-through whip & heroic GOD BARREL Bat Flip spinning out to left/bottom!
            dt_f = (f - F_RELEASE) / fps
            p1 = impact_pt + Vector((0.83, -0.05, -0.06))
            bat_rig.location = p1 + Vector((-2.6 * dt_f, -0.8 * dt_f, 1.4 * dt_f - 4.2 * dt_f * dt_f))
            bat_rig.rotation_euler = Euler((math.radians(8) + dt_f * 9.0, math.radians(-88) - dt_f * 13.0, math.radians(10) + dt_f * 6.0), "XYZ")
        else:
            bat_rig.location = t2b(5.0, -5.0, 5.0)
        bat_rig.keyframe_insert("location", frame=f)
        bat_rig.keyframe_insert("rotation_euler", frame=f)

        # --- D. GOD BARREL Impact Shockwave Rings + 40 Sparks + Flash (Frames 39..64) ---
        if f < F_IMPACT or f > 66:
            impact_ring_gold.scale = Vector((0.001, 0.001, 0.001))
            impact_ring_cyan.scale = Vector((0.001, 0.001, 0.001))
            impact_core.scale = Vector((0.001, 0.001, 0.001))
            impact_light_data.energy = 0.0
            for sp, _ in impact_sparks:
                sp.scale = Vector((0.001, 0.001, 0.001))
                sp.hide_render = True
        else:
            dt_i = (f - F_IMPACT) / fps
            ring_rot = Euler((math.radians(86), 0.0, 0.0), "XYZ")  # faces camera cleanly!
            rg_s = 0.16 + 1.95 * (dt_i ** 0.65)
            rc_s = 0.12 + 2.55 * (max(0.0, dt_i - 0.015) ** 0.68)
            impact_ring_gold.location = impact_pt + Vector((0.0, 0.04, 0.0))
            impact_ring_gold.rotation_euler = ring_rot
            impact_ring_gold.scale = Vector((rg_s, rg_s, max(0.08, 0.9 - dt_i * 1.8)))

            impact_ring_cyan.location = impact_pt + Vector((0.0, 0.10, 0.0))
            impact_ring_cyan.rotation_euler = ring_rot
            impact_ring_cyan.scale = Vector((rc_s, rc_s, max(0.06, 0.85 - dt_i * 2.0)))

            core_s = max(0.001, 1.05 * math.exp(-dt_i * 18.0))
            impact_core.location = impact_pt + Vector((0.0, 0.02, 0.0))
            impact_core.scale = Vector((core_s, core_s, core_s))

            impact_light.location = impact_pt + Vector((0.0, -0.45, 0.15))
            impact_light_data.energy = 340.0 * math.exp(-dt_i * 12.0)

            for sp, vel in impact_sparks:
                sp.location = impact_pt + vel * (dt_i * 0.65) + Vector((0.0, 0.0, -3.2 * dt_i * dt_i))
                sp.rotation_euler = orient_to_vector(vel + Vector((0.0, 0.0, -6.4 * dt_i)))
                sc_s = max(0.01, 1.05 - dt_i * 2.2)
                sp.scale = Vector((sc_s, sc_s, sc_s))
                sp.hide_render = False

        for obj_i in (impact_ring_gold, impact_ring_cyan, impact_core):
            obj_i.keyframe_insert("location", frame=f)
            obj_i.keyframe_insert("rotation_euler", frame=f)
            obj_i.keyframe_insert("scale", frame=f)
        impact_light.keyframe_insert("location", frame=f)
        impact_light_data.keyframe_insert("energy", frame=f)
        for sp, _ in impact_sparks:
            sp.keyframe_insert("location", frame=f)
            sp.keyframe_insert("rotation_euler", frame=f)
            sp.keyframe_insert("scale", frame=f)
            sp.keyframe_insert("hide_render", frame=f)

        # --- E. Explosive Scoreboard Smash + 48 LED Shards + 36 Sparks + Fireworks (Frames 109..150) ---
        if f < F_SB_HIT:
            sb_ring_gold.scale  = Vector((0.001, 0.001, 0.001))
            sb_ring_cyan.scale  = Vector((0.001, 0.001, 0.001))
            sb_fireball.scale   = Vector((0.001, 0.001, 0.001))
            sb_crater.scale     = Vector((0.001, 0.001, 0.001))
            sb_crater_rim.scale = Vector((0.001, 0.001, 0.001))
            sb_light_data.energy = 0.0
            for sh, _, _, _ in sb_shards:
                sh.scale = Vector((0.001, 0.001, 0.001))
                sh.hide_render = True
            for sp, _ in sb_sparks:
                sp.scale = Vector((0.001, 0.001, 0.001))
                sp.hide_render = True
        else:
            dt_s = (f - F_SB_HIT) / fps
            sb_rot = Euler((math.radians(90), 0.0, 0.0), "XYZ")
            srg = 2.0 + 34.0 * (dt_s ** 0.65)
            src = 1.5 + 42.0 * (max(0.0, dt_s - 0.02) ** 0.70)
            sb_ring_gold.location = sb_hit_pos + Vector((0.0, -1.2, 0.0))
            sb_ring_gold.rotation_euler = sb_rot
            sb_ring_gold.scale = Vector((srg, srg, max(0.2, 2.8 - dt_s * 3.8)))

            sb_ring_cyan.location = sb_hit_pos + Vector((0.0, -1.8, 0.0))
            sb_ring_cyan.rotation_euler = sb_rot
            sb_ring_cyan.scale = Vector((src, src, max(0.2, 2.4 - dt_s * 3.5)))

            fb_s = max(0.01, 13.5 * math.exp(-dt_s * 8.5) * (0.4 + 0.6 * min(1.0, dt_s / 0.04)))
            sb_fireball.location = sb_hit_pos + Vector((0.0, -2.0, 0.0))
            sb_fireball.scale = Vector((fb_s, fb_s * 0.6, fb_s))

            # Jagged matte-black shattered LED blast hole + molten glowing jagged rim!
            sb_crater.location = sb_hit_pos + Vector((0.0, -0.35, 0.0))
            sb_crater.scale = Vector((7.6, 1.0, 5.4))
            sb_crater_rim.location = sb_hit_pos + Vector((0.0, -0.28, 0.0))
            sb_crater_rim.scale = Vector((7.8, 1.0, 5.6))

            sb_light_data.energy = 85000.0 * math.exp(-dt_s * 5.6)

            for sh, rel_o, vel, rspd in sb_shards:
                sh.location = sb_hit_pos + rel_o + vel * dt_s + Vector((0.0, 0.0, -14.0 * dt_s * dt_s))
                sh.rotation_euler = Euler((rspd.x * dt_s, rspd.y * dt_s, rspd.z * dt_s), "XYZ")
                sh.scale = Vector((1.0, 1.0, 1.0))
                sh.hide_render = False

            for sp, vel in sb_sparks:
                sp.location = sb_hit_pos + vel * dt_s + Vector((0.0, 0.0, -11.0 * dt_s * dt_s))
                sp.rotation_euler = orient_to_vector(vel + Vector((0.0, 0.0, -22.0 * dt_s)))
                sc_p = max(0.05, 1.25 - dt_s * 1.4)
                sp.scale = Vector((sc_p, sc_p, sc_p))
                sp.hide_render = False

        for obj_s in (sb_ring_gold, sb_ring_cyan, sb_fireball, sb_crater, sb_crater_rim):
            obj_s.keyframe_insert("location", frame=f)
            obj_s.keyframe_insert("rotation_euler", frame=f)
            obj_s.keyframe_insert("scale", frame=f)
        sb_light_data.keyframe_insert("energy", frame=f)
        for sh, _, _, _ in sb_shards:
            sh.keyframe_insert("location", frame=f)
            sh.keyframe_insert("rotation_euler", frame=f)
            sh.keyframe_insert("scale", frame=f)
            sh.keyframe_insert("hide_render", frame=f)
        for sp, _ in sb_sparks:
            sp.keyframe_insert("location", frame=f)
            sp.keyframe_insert("rotation_euler", frame=f)
            sp.keyframe_insert("scale", frame=f)
            sp.keyframe_insert("hide_render", frame=f)

        # Celebratory Stadium Fireworks blooming in night sky!
        for ray, fw_c, f0, dir_v, spd in fw_rays:
            if f < f0:
                ray.scale = Vector((0.001, 0.001, 0.001))
                ray.hide_render = True
            else:
                dt_fw = (f - f0) / fps
                drag = 1.0 - math.exp(-dt_fw * 3.8)
                ray.location = fw_c + dir_v * (spd * 0.42 * drag) + Vector((0.0, 0.0, -5.0 * dt_fw * dt_fw))
                ray.rotation_euler = orient_to_vector(dir_v)
                sc_fw = max(0.05, (1.0 - dt_fw * 1.15) * (0.4 + 0.6 * min(1.0, dt_fw / 0.08)))
                ray.scale = Vector((sc_fw, sc_fw, sc_fw * 1.4))
                ray.hide_render = False
            ray.keyframe_insert("location", frame=f)
            ray.keyframe_insert("rotation_euler", frame=f)
            ray.keyframe_insert("scale", frame=f)
            ray.keyframe_insert("hide_render", frame=f)

        # --- F. Dynamic IMAX-Style Vertical 9:16 Camera Choreography ---
        if f < F_IMPACT:
            p = (f - 1) / float(F_IMPACT - 1)
            cpos = t2b(0.04 * math.sin(p * 3.0), 1.50 - 0.08 * p, 1.25 - 0.25 * p)
            ctgt = b_pos.lerp(t2b(0.0, 2.2, -32.0), 0.72)
            lens = 21.0 + 3.5 * p
        elif f <= F_RELEASE:
            # Punchy zoom-in & impact shock shake right on the GOD BARREL collision!
            dt_h = (f - F_IMPACT) / fps
            decay = math.exp(-dt_h * 11.0)
            sh_x = 0.075 * decay * math.sin(dt_h * 135.0)
            sh_z = 0.075 * decay * math.cos(dt_h * 115.0)
            cpos = t2b(0.14 + sh_x, 1.40 + sh_z, 0.88)
            ctgt = impact_pt + Vector((0.0, 0.25, -0.02))
            lens = 26.5 + 3.0 * decay
        elif f < F_SB_HIT:
            # Smooth dramatic Moonshot Tracking Shot gliding forward into the stadium toward the giant scoreboard!
            p = (f - F_RELEASE) / float(F_SB_HIT - F_RELEASE)
            pe = p * p * (3.0 - 2.0 * p)  # smoothstep
            cpos = t2b(0.14, 1.40, 0.88).lerp(t2b(2.2, 13.5, -62.0), pe)
            # Track ball smoothly while anchoring giant TARGET 122M scoreboard in center-frame!
            ctgt = b_pos.lerp(sb_hit_pos, 0.35 + 0.55 * pe)
            lens = 26.0 + 5.5 * math.sin(p * math.pi) - 2.5 * pe
        else:
            # Explosive Scoreboard Smash shockwave camera jolt + heroic pullback showing fireworks & shards!
            dt_s = (f - F_SB_HIT) / fps
            decay = math.exp(-dt_s * 7.5)
            sh_x = 1.15 * decay * math.sin(dt_s * 95.0)
            sh_z = 1.05 * decay * math.cos(dt_s * 82.0)
            cpos = t2b(2.2 + sh_x - 3.0 * dt_s, 13.5 + sh_z + 2.5 * dt_s, -62.0 + 9.0 * dt_s)
            ctgt = sb_hit_pos + Vector((0.0, 0.0, 3.2 * dt_s))
            lens = 23.5 - 1.5 * dt_s

        cam_obj.location = cpos
        cam_obj.rotation_euler = (ctgt - cpos).to_track_quat("-Z", "Y").to_euler("XYZ")
        cam_data.lens = lens
        cam_obj.keyframe_insert("location", frame=f)
        cam_obj.keyframe_insert("rotation_euler", frame=f)
        cam_data.keyframe_insert("lens", frame=f)

    return bpy.context.scene


def main():
    args = parse_args()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    scene = build_scene(args)

    if args.preview_frames.strip():
        frame_nums = [max(1, min(args.frames, int(x.strip()))) for x in args.preview_frames.split(",") if x.strip()]
    else:
        frame_nums = list(range(1, args.frames + 1))

    print(
        f"[Day 21 Blender Hook] Rendering {len(frame_nums)} frames "
        f"({args.width}x{args.height} @ {args.fps}fps, {args.samples} samples) -> {out_dir}"
    )
    for idx, f1 in enumerate(frame_nums, 1):
        scene.frame_set(f1)
        out_file = out_dir / f"frame_{f1:04d}.jpg"
        scene.render.filepath = str(out_file)
        bpy.ops.render.render(write_still=True)
        if idx % 25 == 0 or idx == len(frame_nums):
            elapsed = time.time() - t0
            print(f"  [{idx}/{len(frame_nums)}] frame_{f1:04d}.jpg ({elapsed:.1f}s elapsed)")

    total_s = time.time() - t0
    print(f"[Day 21 Blender Hook] DONE! Rendered {len(frame_nums)} frames in {total_s:.1f}s -> {out_dir}")


if __name__ == "__main__":
    main()
