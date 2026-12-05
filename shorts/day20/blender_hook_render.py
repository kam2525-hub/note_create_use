#!/usr/bin/env python3
"""
Day 20 — SWIRL MASTER 3D: Commercial-Grade 3D Cinematic Opening Hook (0.00s - 2.60s)
Runs headlessly in Blender 4.5 LTS using EEVEE Next + NVIDIA RTX GPU:
  - Imports real GLB assets from games/day20-soft-swirl-3d/assets/
  - Generates a lush, solid-core 11-tier 8-ridge star-nozzle rainbow/berry-matcha soft-serve mega-tower
  - Animates dramatic elastic wobble -> shear collapse -> flying toppings -> explosive glossy 3D camera-lens splat & drips
  - Outputs 1080x1920 @ 60fps JPEG frames for seamless compositing in generate_shorts.py
"""

import argparse
import math
import random
import sys
from pathlib import Path

import bpy
import bmesh
from mathutils import Euler, Vector


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    parser = argparse.ArgumentParser(description="Render Day 20 Blender 4.5 3D opening hook")
    root = Path(__file__).resolve().parents[2]
    parser.add_argument("--assets-dir", type=str, default=str(root / "games" / "day20-soft-swirl-3d" / "assets"))
    parser.add_argument("--out-dir", type=str, default=str(root / "shorts" / "day20" / "render_cache" / "hook_frames"))
    parser.add_argument("--fps", type=int, default=60)
    parser.add_argument("--frames", type=int, default=156)
    parser.add_argument("--width", type=int, default=1080)
    parser.add_argument("--height", type=int, default=1920)
    parser.add_argument("--samples", type=int, default=20)
    parser.add_argument("--preview-frames", type=str, default="", help="Optional comma-separated 0-based frames to render")
    return parser.parse_args(argv)


def find_node_by_type(nodes, node_type: str):
    for n in nodes:
        if n.type == node_type:
            return n
    return None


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
    scene.render.motion_blur_shutter = 0.30
    if hasattr(eevee, "motion_blur_steps"):
        eevee.motion_blur_steps = 1

    # Filmic / AgX rich commercial food photography color management
    scene.view_settings.view_transform = "AgX"
    for look_cand in ("AgX - Punchy", "AgX - Medium High Contrast", "None"):
        try:
            scene.view_settings.look = look_cand
            break
        except Exception:
            pass
    scene.view_settings.exposure = 0.08
    scene.view_settings.gamma = 1.0

    scene.render.image_settings.file_format = "JPEG"
    scene.render.image_settings.quality = 95

    # Compositor subtle filmic specular bloom (FOG_GLOW)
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
            inp.default_value = 1.45
        elif inp.identifier == "Strength":
            inp.default_value = 0.18
        elif inp.identifier == "Size" and inp.type == "VALUE":
            inp.default_value = 0.60
    tree.links.new(rl.outputs["Image"], glare.inputs["Image"])
    tree.links.new(glare.outputs["Image"], comp.inputs["Image"])


def setup_world_and_lighting():
    scene = bpy.context.scene
    world = bpy.data.worlds.new("PatisserieWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.42, 0.24, 0.16, 1.0)  # warm caramel floor glow
    e1 = ramp.color_ramp.elements.new(0.46)
    e1.color = (1.00, 0.85, 0.74, 1.0)  # warm sunlit patisserie horizon
    ramp.color_ramp.elements[-1].position = 1.0
    ramp.color_ramp.elements[-1].color = (0.76, 0.89, 1.0, 1.0)  # airy morning pastel sky

    nt.links.new(tex_coord.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 0.70
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    def add_area_light(name, loc, rot_deg, energy, size, color):
        ldata = bpy.data.lights.new(name=name, type="AREA")
        ldata.energy = energy
        ldata.color = color
        ldata.shape = "DISK"
        ldata.size = size
        lobj = bpy.data.objects.new(name=name, object_data=ldata)
        scene.collection.objects.link(lobj)
        lobj.location = Vector(loc)
        lobj.rotation_euler = Euler([math.radians(a) for a in rot_deg], "XYZ")
        return lobj

    # 1. Warm morning sunlight key light (upper front-left)
    add_area_light("KeyLight_Sun", (-3.4, -4.4, 5.0), (52, 0, -36), energy=460, size=2.4, color=(1.0, 0.94, 0.84))
    # 2. Crisp specular studio rim light (back-right, traces wet 8-ridge cream silhouette & chrome)
    add_area_light("RimLight_Gloss", (3.2, 2.2, 3.8), (68, 0, 136), energy=580, size=1.8, color=(0.90, 0.96, 1.0))
    # 3. Left warm-berry rim kicker (separates waffle cone & left silhouette)
    add_area_light("RimLight_Pink", (-3.4, 1.8, 2.0), (76, 0, -118), energy=290, size=2.2, color=(1.0, 0.78, 0.88))
    # 4. Gentle front-bottom bounce fill so waffle diamond-grid stays crisp & toasted
    add_area_light("FillLight_Warm", (1.4, -4.2, -0.2), (102, 0, 16), energy=150, size=3.4, color=(1.0, 0.90, 0.80))


def import_glb_group(filepath: Path, group_name: str):
    if not filepath.exists():
        print(f"[WARN] GLB not found: {filepath}")
        return None, []
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(filepath))
    after = set(bpy.data.objects)
    new_objs = list(after - before)

    root = bpy.data.objects.new(group_name, None)
    bpy.context.scene.collection.objects.link(root)
    for obj in new_objs:
        if obj.parent is None:
            obj.parent = root
    return root, new_objs


def create_cream_material(name="SoftServeCreamMat", use_vcol=True):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = find_node_by_type(nt.nodes, "BSDF_PRINCIPLED")

    if use_vcol:
        attr = nt.nodes.new("ShaderNodeAttribute")
        attr.attribute_name = "Col"
        nt.links.new(attr.outputs["Color"], bsdf.inputs["Base Color"])
    else:
        # Rich vibrant pastel marble swirl for glossy 3D lens splat & droplets
        tc = nt.nodes.new("ShaderNodeTexCoord")
        wave = nt.nodes.new("ShaderNodeTexWave")
        wave.wave_type = "BANDS"
        wave.bands_direction = "DIAGONAL"
        wave.inputs["Scale"].default_value = 3.2
        wave.inputs["Distortion"].default_value = 4.2
        wave.inputs["Detail"].default_value = 2.5
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.08
        ramp.color_ramp.elements[0].color = (1.0, 0.95, 0.84, 1.0)  # lush milk vanilla
        e1 = ramp.color_ramp.elements.new(0.40)
        e1.color = (1.0, 0.28, 0.52, 1.0)  # vivid strawberry cream
        e2 = ramp.color_ramp.elements.new(0.72)
        e2.color = (0.34, 0.78, 0.34, 1.0)  # Uji matcha green
        ramp.color_ramp.elements[-1].position = 0.95
        ramp.color_ramp.elements[-1].color = (1.0, 0.70, 0.12, 1.0)  # rich golden mango
        nt.links.new(tc.outputs["Object"], wave.inputs["Vector"])
        nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bsdf.inputs["Roughness"].default_value = 0.15
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.62
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.88
    if "Coat Roughness" in bsdf.inputs:
        bsdf.inputs["Coat Roughness"].default_value = 0.055
    if "Subsurface Weight" in bsdf.inputs:
        bsdf.inputs["Subsurface Weight"].default_value = 0.22
    if "Subsurface Scale" in bsdf.inputs:
        bsdf.inputs["Subsurface Scale"].default_value = 0.03
    if "Subsurface Radius" in bsdf.inputs:
        bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.52, 0.44)

    tc2 = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 30.0
    noise.inputs["Detail"].default_value = 5.0
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.03
    bump.inputs["Distance"].default_value = 0.008
    nt.links.new(tc2.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def flavor_ribbon_color(u_frac: float, phi: float):
    """Rich multi-flavor vibrant patisserie soft-serve ribbon (Matcha -> Berry -> Mango -> Blue Vanilla)."""
    stripe = (phi + u_frac * 20.0) % (2.0 * math.pi)
    s_norm = stripe / (2.0 * math.pi)

    vanilla = Vector((1.00, 0.95, 0.83))
    matcha = Vector((0.30, 0.78, 0.32))
    strawberry = Vector((1.00, 0.26, 0.50))
    mango = Vector((1.00, 0.68, 0.08))
    berry_blue = Vector((0.36, 0.56, 1.00))

    if u_frac < 0.28:
        accent = matcha.lerp(strawberry, u_frac / 0.28)
    elif u_frac < 0.62:
        accent = strawberry.lerp(mango, (u_frac - 0.28) / 0.34)
    else:
        accent = mango.lerp(berry_blue, (u_frac - 0.62) / 0.38)

    blend = 0.5 + 0.5 * math.sin(s_norm * 2.0 * math.pi * 2.0)
    col = vanilla.lerp(accent, 0.28 + 0.72 * (blend ** 1.1))
    return (col.x, col.y, col.z, 1.0)


def build_star_nozzle_swirl_segment(
    name: str,
    u_start: float,
    u_end: float,
    z_offset: float,
    total_height: float,
    turns: float,
    steps: int,
    radial_segs: int,
    mat,
    cap_top_peak: bool = False,
):
    """
    Constructs a lush, solid-core sculpted 8-point star-nozzle soft-serve spiral tube mesh
    with origin at (0, 0, z_offset) so upper tower can pivot & shear cleanly with zero hollow gaps.
    """
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    col_layer = bm.loops.layers.color.new("Col")

    def helix_point(u: float) -> Vector:
        taper = max(0.0, 1.0 - u)
        # Tuck bottom entry cleanly inside the waffle cone rim (radius ~0.44)
        base_tuck = 0.78 + 0.22 * min(1.0, u / 0.08)
        orbit_r = (0.295 * (taper ** 0.76) + 0.022 * math.sin(u * math.pi)) * base_tuck
        if u > 0.91:
            pk = (u - 0.91) / 0.09
            orbit_r *= (1.0 - pk) ** 1.5
            ang = u * turns * 2.0 * math.pi
            x = orbit_r * math.cos(ang) + 0.11 * (pk ** 1.7)
            y = orbit_r * math.sin(ang) - 0.06 * (pk ** 1.5)
            z = u * total_height + 0.24 * (pk ** 1.2) - z_offset
            return Vector((x, y, z))
        ang = u * turns * 2.0 * math.pi
        z = -0.02 + u * total_height - z_offset
        return Vector((orbit_r * math.cos(ang), orbit_r * math.sin(ang), z))

    rings = []
    ring_colors = []
    eps = 0.0015
    for i in range(steps + 1):
        frac = i / steps
        u = u_start + (u_end - u_start) * frac
        p = helix_point(u)
        p_next = helix_point(min(1.0, u + eps))
        p_prev = helix_point(max(0.0, u - eps))
        tangent = (p_next - p_prev).normalized()
        if tangent.length < 1e-5:
            tangent = Vector((0, 0, 1))
        up_ref = Vector((0, 0, 1)) if abs(tangent.z) < 0.94 else Vector((1, 0, 0))
        binorm = tangent.cross(up_ref).normalized()
        norm = binorm.cross(tangent).normalized()

        # Plump, creamy cross-section that overlaps tightly (zero gaps & clean cone entry!)
        entry_taper = 0.62 + 0.38 * min(1.0, u / 0.06)
        base_r = 0.215 * (1.0 - 0.30 * u) * entry_taper
        if cap_top_peak and u > 0.87:
            pk = (u - 0.87) / 0.13
            base_r *= max(0.025, (1.0 - pk) ** 0.88)
        elif not cap_top_peak and i == steps:
            base_r *= 0.88
        elif i == 0 and u_start == 0.0:
            base_r *= 0.92

        ring = []
        rcols = []
        twist = u * 16.0
        for j in range(radial_segs):
            phi = (j / radial_segs) * 2.0 * math.pi
            # Lush soft-serve 8-point star flutes (rounded & delicious, never sharp/spiky!)
            flute = 1.0 + 0.125 * math.cos(8.0 * phi + twist) + 0.022 * math.cos(16.0 * phi + 2.0 * twist)
            r_local = base_r * flute
            offset = norm * (math.cos(phi) * r_local) + binorm * (math.sin(phi) * r_local)
            v = bm.verts.new(p + offset)
            ring.append(v)
            rcols.append(flavor_ribbon_color(u, phi))
        rings.append(ring)
        ring_colors.append(rcols)

    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        c0, c1 = ring_colors[i], ring_colors[i + 1]
        for j in range(radial_segs):
            jn = (j + 1) % radial_segs
            f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
            f.smooth = True
            loops = f.loops
            loops[0][col_layer] = c0[j]
            loops[1][col_layer] = c0[jn]
            loops[2][col_layer] = c1[jn]
            loops[3][col_layer] = c1[j]

    for ring, cols, flip in ((rings[0], ring_colors[0], True), (rings[-1], ring_colors[-1], False)):
        center_pos = sum((v.co for v in ring), Vector((0, 0, 0))) / len(ring)
        if not flip and cap_top_peak:
            center_pos += Vector((0.02, -0.01, 0.04))
        cv = bm.verts.new(center_pos)
        avg_col = tuple(sum(c[k] for c in cols) / len(cols) for k in range(4))
        for j in range(radial_segs):
            jn = (j + 1) % radial_segs
            verts = (ring[jn], ring[j], cv) if flip else (ring[j], ring[jn], cv)
            f = bm.faces.new(verts)
            f.smooth = True
            for lp in f.loops:
                lp[col_layer] = avg_col

    # Add creamy solid inner filler core so shear cross-section never looks hollow!
    core_segs = 20
    core_steps = 16
    c_rings = []
    c_cols = []
    for i in range(core_steps + 1):
        frac = i / core_steps
        u = u_start + (min(0.90, u_end) - u_start) * frac
        taper = max(0.0, 1.0 - u)
        crad = max(0.03, 0.29 * (taper ** 0.78))
        cz = -0.04 + u * total_height - z_offset
        c_ring = []
        for j in range(core_segs):
            phi = (j / core_segs) * 2.0 * math.pi
            c_ring.append(bm.verts.new(Vector((math.cos(phi) * crad, math.sin(phi) * crad, cz))))
        c_rings.append(c_ring)
        c_cols.append(flavor_ribbon_color(u, 0.6))
    for i in range(len(c_rings) - 1):
        r0, r1 = c_rings[i], c_rings[i + 1]
        for j in range(core_segs):
            jn = (j + 1) % core_segs
            f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
            f.smooth = True
            for lp in f.loops:
                lp[col_layer] = c_cols[i]
    for ring, col, flip in ((c_rings[0], c_cols[0], True), (c_rings[-1], c_cols[-1], False)):
        center = sum((v.co for v in ring), Vector((0, 0, 0))) / len(ring)
        cv = bm.verts.new(center)
        for j in range(core_segs):
            jn = (j + 1) % core_segs
            f = bm.faces.new((ring[jn], ring[j], cv) if flip else (ring[j], ring[jn], cv))
            f.smooth = True
            for lp in f.loops:
                lp[col_layer] = col

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj


def build_creamy_puddle_blob(name: str, radius: float, seed: int, mat, flatten_z: float = 0.32):
    """Creates a smooth, plump, organic glossy cream puddle flattened gently onto the camera glass (zero sharp spikes!)."""
    rng = random.Random(seed)
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=4, radius=radius)
    p1 = rng.uniform(0, 6.28)
    p2 = rng.uniform(0, 6.28)
    for v in bm.verts:
        ang = math.atan2(v.co.y, v.co.x)
        r_xy = math.hypot(v.co.x, v.co.y) / max(radius, 1e-4)
        # Soft round organic cream edge wobble (smooth, never jagged!)
        lobe_mod = (
            1.0
            + 0.11 * math.sin(3.0 * ang + p1)
            + 0.08 * math.cos(5.0 * ang + p2)
            + 0.04 * math.sin(7.0 * ang - p1)
        )
        v.co.x *= lobe_mod
        v.co.y *= lobe_mod
        # Plump rounded pillow profile facing camera so rim lighting makes it shine!
        v.co.z *= flatten_z * (1.0 + 0.45 * (1.0 - min(1.0, r_xy ** 1.6)))
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj


def build_drip_streak(name: str, width: float, length: float, mat):
    """Creates a plump glossy teardrop cream drip that oozes slowly downward on the lens."""
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    segs_y = 16
    segs_r = 20
    rings = []
    for i in range(segs_y + 1):
        t = i / segs_y
        y = -t * length
        if t < 0.14:
            # Smoothly taper top anchor into the puddle underside so zero flat cap ever shows!
            rad = width * (0.20 + 0.52 * (t / 0.14))
        elif t < 0.70:
            rad = width * (0.72 - 0.18 * math.sin(t * math.pi))
        else:
            dt = (t - 0.70) / 0.30
            rad = width * (0.64 + 0.56 * math.sin(dt * math.pi))
            if t > 0.96:
                rad *= max(0.12, (1.0 - t) / 0.04)
        ring = []
        for j in range(segs_r):
            phi = (j / segs_r) * 2.0 * math.pi
            vx = math.cos(phi) * rad
            vz = math.sin(phi) * rad * 0.52
            ring.append(bm.verts.new(Vector((vx, y, vz))))
        rings.append(ring)

    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for j in range(segs_r):
            jn = (j + 1) % segs_r
            f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
            f.smooth = True
    for ring, flip in ((rings[0], True), (rings[-1], False)):
        c = sum((v.co for v in ring), Vector((0, 0, 0))) / len(ring)
        cv = bm.verts.new(c)
        for j in range(segs_r):
            jn = (j + 1) % segs_r
            f = bm.faces.new((ring[jn], ring[j], cv) if flip else (ring[j], ring[jn], cv))
            f.smooth = True

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj


def build_fallback_backdrop():
    mat_oak = bpy.data.materials.new("WarmOakCounterFallback")
    mat_oak.use_nodes = True
    bsdf = find_node_by_type(mat_oak.node_tree.nodes, "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (0.50, 0.32, 0.18, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.36

    bpy.ops.mesh.primitive_plane_add(size=18.0, location=(0.0, 2.0, -2.60))
    floor = bpy.context.active_object
    floor.name = "WarmTableFallback"
    floor.data.materials.append(mat_oak)


def build_scene(args):
    clear_scene()
    setup_render_engine(args.width, args.height, args.fps, args.frames, args.samples)
    setup_world_and_lighting()
    build_fallback_backdrop()

    assets_dir = Path(args.assets_dir).resolve()

    # 1. Import real @blender-artist GLB assets
    cone_root, cone_objs = import_glb_group(assets_dir / "waffle_cone.glb", "WaffleConeRoot")
    machine_root, machine_objs = import_glb_group(assets_dir / "soft_machine.glb", "SoftMachineRoot")
    counter_root, counter_objs = import_glb_group(assets_dir / "cafe_counter.glb", "CafeCounterRoot")
    toppings_root, topping_objs = import_glb_group(assets_dir / "toppings.glb", "ToppingsRoot")

    if cone_root:
        cone_root.location = Vector((0.0, 0.0, 0.0))
        cone_root.scale = Vector((1.05, 1.05, 1.05))
    else:
        cone_root = bpy.data.objects.new("WaffleConeRoot", None)
        bpy.context.scene.collection.objects.link(cone_root)

    if machine_root:
        # Flush-aligned with cafe_counter.glb (both share nozzle-tip origin & countertop at z=-1.85!)
        machine_root.location = Vector((0.0, 1.08, 0.62))
        machine_root.scale = Vector((1.12, 1.12, 1.12))

    if counter_root:
        # Sunlit artisanal patisserie backdrop aligned identically with soft_machine.glb!
        counter_root.location = Vector((0.0, 1.08, 0.62))
        counter_root.scale = Vector((1.12, 1.12, 1.12))

    # 2. Hero 11-Tier Solid-Core 8-Point Star-Nozzle Mega-Tower
    cream_mat = create_cream_material("SoftServeCreamMat", use_vcol=True)
    splat_mat = create_cream_material("LensSplatCreamMat", use_vcol=False)

    total_h = 3.18
    split_u = 0.35
    z_split = -0.05 + split_u * total_h

    base_cream = build_star_nozzle_swirl_segment(
        "CreamTower_Base",
        u_start=0.0,
        u_end=split_u + 0.03,
        z_offset=0.0,
        total_height=total_h,
        turns=10.5,
        steps=160,
        radial_segs=48,
        mat=cream_mat,
        cap_top_peak=False,
    )
    base_cream.parent = cone_root

    upper_pivot = bpy.data.objects.new("TowerUpperPivot", None)
    bpy.context.scene.collection.objects.link(upper_pivot)
    upper_pivot.location = Vector((0.0, 0.0, z_split))

    upper_cream = build_star_nozzle_swirl_segment(
        "CreamTower_Upper",
        u_start=split_u,
        u_end=1.0,
        z_offset=z_split,
        total_height=total_h,
        turns=10.5,
        steps=280,
        radial_segs=48,
        mat=cream_mat,
        cap_top_peak=True,
    )
    upper_cream.parent = upper_pivot

    # 3. Attach real Blender toppings onto the upper mega-tower
    detached_toppings = []
    topping_placements = {
        "strawberry": (Vector((0.20, -0.24, 1.50)), Euler((0.25, 0.35, -0.4)), 1.55),
        "macaron": (Vector((-0.26, -0.20, 1.00)), Euler((0.45, -0.35, 0.6)), 1.45),
        "wafer": (Vector((0.24, -0.14, 0.60)), Euler((-0.35, 0.55, 0.2)), 1.25),
        "choco": (Vector((-0.22, -0.16, 0.36)), Euler((0.30, -0.50, -0.3)), 1.20),
        "gold": (Vector((0.05, -0.16, 1.82)), Euler((0.15, 0.1, 0.4)), 1.65),
    }

    if topping_objs:
        top_nodes = [o for o in topping_objs if o.parent == toppings_root]
        if not top_nodes:
            top_nodes = [o for o in topping_objs if o.type == "MESH"]
        for node in top_nodes:
            lname = node.name.lower()
            placed = False
            for key, (pos, rot, sc) in topping_placements.items():
                if key in lname:
                    mover = bpy.data.objects.new(f"Mover_{node.name}", None)
                    bpy.context.scene.collection.objects.link(mover)
                    node.parent = mover
                    node.location = Vector((0, 0, 0))
                    node.rotation_euler = Euler((0, 0, 0))
                    node.scale = Vector((sc, sc, sc))
                    detached_toppings.append((key, mover, pos, rot))
                    placed = True
                    break
            if not placed:
                node.hide_render = True
                node.hide_viewport = True

    # 4. Studio Camera (9:16 Vertical Commercial Hero Portrait Framing!)
    cam_data = bpy.data.cameras.new("MainCamera")
    cam_data.lens = 35.0
    cam_data.clip_start = 0.05
    cam_data.clip_end = 100.0
    cam_data.dof.use_dof = True
    cam_data.dof.focus_distance = 5.15
    cam_data.dof.aperture_fstop = 2.8

    cam_obj = bpy.data.objects.new("MainCamera", cam_data)
    bpy.context.scene.collection.objects.link(cam_obj)
    bpy.context.scene.camera = cam_obj

    # 5. Glossy Plump 3D Camera-Lens Splat Rig (parented to MainCamera!)
    splat_rig = bpy.data.objects.new("LensSplatRig", None)
    bpy.context.scene.collection.objects.link(splat_rig)
    splat_rig.parent = cam_obj
    splat_rig.location = Vector((0.0, -0.01, -0.44))

    # Balanced side-angled glossy light so 3D lens cream shows luscious pink/matcha/vanilla sheen without blowing out!
    splat_ldata = bpy.data.lights.new("SplatGlossLight", type="AREA")
    splat_ldata.energy = 0.0
    splat_ldata.color = (1.0, 0.94, 0.88)
    splat_ldata.size = 0.38
    splat_lobj = bpy.data.objects.new("SplatGlossLight", splat_ldata)
    bpy.context.scene.collection.objects.link(splat_lobj)
    splat_lobj.parent = cam_obj
    splat_lobj.location = Vector((-0.34, 0.28, -0.14))
    splat_lobj.rotation_euler = Euler((math.radians(-30), math.radians(-42), 0.0), "XYZ")

    # Seamless silky-smooth single-surface liquid-cream splat puddle (ZERO facets, ZERO blob seams, instant build!)
    splat_mesh = bpy.data.meshes.new("LensSplatCreamBody")
    bm_sp = bmesh.new()
    bmesh.ops.create_icosphere(bm_sp, subdivisions=5, radius=0.115)
    for v in bm_sp.verts:
        ang = math.atan2(v.co.y, v.co.x)
        r_xy = math.hypot(v.co.x, v.co.y) / 0.115
        # Smooth organic splashed-cream silhouette with plump glossy lobes (no sharp spikes!)
        lobe = (
            1.0
            + 0.22 * math.sin(3.0 * ang + 0.5)
            + 0.16 * math.cos(5.0 * ang - 0.8)
            + 0.09 * math.sin(7.0 * ang + 1.4)
        )
        v.co.x *= lobe
        v.co.y *= lobe * 0.94
        # Plump rounded pillow thickness with dimpled cream swirl ripples
        ripple = 1.0 + 0.18 * math.cos(r_xy * 9.0 + ang * 2.0) * (1.0 - min(1.0, r_xy))
        v.co.z *= 0.26 * (1.0 + 0.55 * (1.0 - min(1.0, r_xy ** 1.5))) * ripple
    for f in bm_sp.faces:
        f.smooth = True
    bmesh.ops.recalc_face_normals(bm_sp, faces=bm_sp.faces)
    bm_sp.to_mesh(splat_mesh)
    bm_sp.free()

    mb_obj = bpy.data.objects.new("LensSplatCreamBody", splat_mesh)
    bpy.context.scene.collection.objects.link(mb_obj)
    mb_obj.parent = splat_rig
    mb_obj.location = Vector((0.0, 0.01, 0.0))
    mb_obj.data.materials.append(splat_mat)

    # 20 juicy round splash droplets radiating outward across the glass
    rng_sp = random.Random(2020)
    droplets = []
    for k in range(20):
        ang = (k / 20.0) * 2.0 * math.pi + rng_sp.uniform(-0.14, 0.14)
        dist_start = rng_sp.uniform(0.03, 0.06)
        dist_end = rng_sp.uniform(0.095, 0.175)
        rad = rng_sp.uniform(0.009, 0.022)
        d = build_creamy_puddle_blob(f"LensDrop_{k}", rad, 100 + k * 7, splat_mat, flatten_z=0.48)
        d.parent = splat_rig
        droplets.append((d, ang, dist_start, dist_end))

    # 5 plump gravity-dripping cream trails emerging seamlessly from inside the puddle underside!
    drips = []
    drip_specs = [
        (-0.056, -0.025, 0.016, 0.13),
        (-0.028, -0.042, 0.020, 0.18),
        (0.004, -0.035, 0.022, 0.21),
        (0.036, -0.042, 0.018, 0.17),
        (0.060, -0.025, 0.015, 0.13),
    ]
    for idx, (dx, dy, dw, dlen) in enumerate(drip_specs):
        dr = build_drip_streak(f"LensDrip_{idx}", dw, dlen, splat_mat)
        dr.parent = splat_rig
        dr.location = Vector((dx, dy, -0.014))
        drips.append((dr, dx, dy, dlen))

    # 12 airborne 3D cream globules exploding outward around the impact
    rng_air = random.Random(8820)
    air_globs = []
    for k in range(12):
        g = build_creamy_puddle_blob(f"AirCreamGlob_{k}", rng_air.uniform(0.045, 0.085), 300 + k, splat_mat, flatten_z=0.80)
        vx = rng_air.uniform(-2.8, 2.8)
        vy = rng_air.uniform(-1.8, 0.5)
        vz = rng_air.uniform(0.4, 2.8)
        air_globs.append((g, Vector((vx, vy, vz)), rng_air.uniform(0.75, 1.25)))

    # =========================================================================
    # CHOREOGRAPHY (Frames 1..156 @ 60fps = 2.60s)
    # =========================================================================
    f_shear = 66
    f_impact = 98
    fps = float(args.fps)

    def cam_base_pose(frame: int):
        if frame < f_impact:
            p = (frame - 1) / float(f_impact - 1)
            # Full heroic portrait framing of cone + towering 11-tier swirl + machine nozzle!
            cx = 0.28 * math.cos(p * 1.35) - 0.06
            cy = -5.45 + 0.65 * (1.0 - (1.0 - p) ** 2)
            cz = 1.15 + 0.24 * p
            rx = math.radians(89.5 + 2.2 * p)
            ry = math.radians(0.0)
            rz = math.radians(3.2 * math.cos(p * 1.35))
        else:
            dt = (frame - f_impact) / fps
            decay = math.exp(-dt * 9.5)
            shake_x = 0.075 * decay * math.sin(dt * 82.0)
            shake_z = 0.085 * decay * math.cos(dt * 68.0)
            recoil_y = -0.18 * math.exp(-dt * 6.0)
            cx = 0.02 + shake_x
            cy = -4.80 + recoil_y
            cz = 1.39 + shake_z
            rx = math.radians(91.7 + 4.0 * decay * math.sin(dt * 55.0))
            ry = math.radians(3.4 * decay * math.cos(dt * 62.0))
            rz = math.radians(1.1 * decay * math.sin(dt * 74.0))
        return Vector((cx, cy, cz)), Euler((rx, ry, rz), "XYZ")

    impact_cam_pos, _ = cam_base_pose(f_impact)

    for f in range(1, args.frames + 1):
        t = (f - 1) / fps

        cpos, crot = cam_base_pose(f)
        cam_obj.location = cpos
        cam_obj.rotation_euler = crot
        cam_obj.keyframe_insert("location", frame=f)
        cam_obj.keyframe_insert("rotation_euler", frame=f)

        if f < f_shear:
            cam_data.dof.focus_distance = (cpos - Vector((0.0, 0.0, 1.35))).length
        elif f < f_impact:
            p = (f - f_shear) / float(f_impact - f_shear)
            cam_data.dof.focus_distance = 4.8 * (1.0 - p) + 0.48 * p
        else:
            cam_data.dof.focus_distance = 0.45
        cam_data.dof.keyframe_insert("focus_distance", frame=f)

        # Waffle cone subtle hand-held tremor
        if f < f_shear:
            p = (f - 1) / float(f_shear - 1)
            tremor = (0.015 + 0.055 * (p ** 1.8)) * math.sin(t * 14.5)
            cone_root.rotation_euler = Euler((0.025 * p * math.sin(t * 10.0), tremor, 0.0), "XYZ")
        else:
            dt = (f - f_shear) / fps
            recoil = 0.08 * math.exp(-dt * 4.5) * math.sin(dt * 18.0)
            cone_root.rotation_euler = Euler((-0.045 * math.exp(-dt * 3.0), recoil, 0.0), "XYZ")
        cone_root.keyframe_insert("rotation_euler", frame=f)

        # Upper Mega-Tower wobble -> shear -> camera lens smash!
        if f < f_shear:
            p = (f - 1) / float(f_shear - 1)
            amp_y = math.radians(5.5 + 22.0 * (p ** 1.65))
            amp_x = math.radians(4.0 + 24.0 * (p ** 1.85))
            wob_y = amp_y * math.sin(t * 11.2)
            wob_x = -math.radians(2.0 + 22.0 * (p ** 2.1)) + amp_x * 0.40 * math.cos(t * 11.2)
            upper_pivot.location = Vector((0.0, 0.0, z_split))
            upper_pivot.rotation_euler = Euler((wob_x, wob_y, 0.08 * math.sin(t * 8.0)), "XYZ")
            upper_pivot.scale = Vector((1.0, 1.0, 1.0 + 0.03 * abs(math.sin(t * 11.2)) * p))
            upper_cream.hide_render = False
            upper_cream.hide_viewport = False
        elif f <= f_impact + 1:
            p = (f - f_shear) / float(f_impact - f_shear)
            eased = p ** 1.65
            start_pos = Vector((0.0, 0.0, z_split))
            target_pos = impact_cam_pos + Vector((0.0, 0.25, -0.15))
            arc_z = 0.55 * math.sin(p * math.pi)
            pos = start_pos.lerp(target_pos, eased) + Vector((0.0, 0.0, arc_z))
            upper_pivot.location = pos
            upper_pivot.rotation_euler = Euler(
                (math.radians(-24.0 - 92.0 * eased), math.radians(18.0 * math.sin(p * 4.0)), math.radians(38.0 * p)),
                "XYZ",
            )
            stretch = 1.0 + 0.20 * math.sin(p * math.pi)
            upper_pivot.scale = Vector((1.0 / math.sqrt(stretch), 1.0 / math.sqrt(stretch), stretch))
            is_hidden = f > f_impact
            upper_cream.hide_render = is_hidden
            upper_cream.hide_viewport = is_hidden
        else:
            upper_pivot.location = Vector((0.0, 10.0, -5.0))
            upper_cream.hide_render = True
            upper_cream.hide_viewport = True

        upper_pivot.keyframe_insert("location", frame=f)
        upper_pivot.keyframe_insert("rotation_euler", frame=f)
        upper_pivot.keyframe_insert("scale", frame=f)
        upper_cream.keyframe_insert("hide_render", frame=f)

        # Real Blender Toppings
        up_mat = Euler(upper_pivot.rotation_euler, "XYZ").to_matrix().to_4x4()
        for idx_t, (tkey, mover, rel_pos, rel_rot) in enumerate(detached_toppings):
            if f < f_shear + 2:
                mover.location = upper_pivot.location + (up_mat @ rel_pos)
                mover.rotation_euler = Euler(
                    (
                        upper_pivot.rotation_euler.x + rel_rot.x,
                        upper_pivot.rotation_euler.y + rel_rot.y,
                        upper_pivot.rotation_euler.z + rel_rot.z,
                    ),
                    "XYZ",
                )
            else:
                dt = (f - (f_shear + 2)) / fps
                side = 1.0 if idx_t % 2 == 0 else -1.0
                start_w = Vector((0.0, 0.0, z_split)) + rel_pos
                vx = side * (0.85 + 0.35 * idx_t)
                vy = -6.8 - 0.6 * idx_t
                vz = 1.55 + 0.25 * idx_t
                mover.location = start_w + Vector((vx * dt, vy * dt, vz * dt - 4.4 * dt * dt))
                mover.rotation_euler = Euler(
                    (rel_rot.x + dt * 9.5, rel_rot.y + dt * 7.2 * side, rel_rot.z + dt * 6.0),
                    "XYZ",
                )
            mover.keyframe_insert("location", frame=f)
            mover.keyframe_insert("rotation_euler", frame=f)

        # 3D Lens Splat Rig
        if f < f_impact:
            splat_rig.scale = Vector((0.0001, 0.0001, 0.0001))
            splat_ldata.energy = 0.0
        else:
            dt = (f - f_impact) / fps
            if dt < 0.14:
                u_pop = dt / 0.14
                sc_xy = 1.0 + 0.14 * math.sin(u_pop * math.pi) if u_pop > 0.35 else (u_pop / 0.35) ** 0.55
            else:
                sc_xy = 1.0 + 0.025 * (dt - 0.14)
            splat_rig.scale = Vector((sc_xy, sc_xy, 1.0))
            splat_rig.location = Vector((0.0, -0.01 - 0.020 * dt, -0.44))
            splat_ldata.energy = 3.2
        splat_rig.keyframe_insert("scale", frame=f)
        splat_rig.keyframe_insert("location", frame=f)
        splat_ldata.keyframe_insert("energy", frame=f)

        for d, ang, d0, d1 in droplets:
            if f < f_impact:
                d.location = Vector((0.0, 0.0, 0.0))
                d.scale = Vector((0.001, 0.001, 0.001))
            else:
                dt = (f - f_impact) / fps
                e = 1.0 - math.exp(-dt * 24.0)
                dist = d0 + (d1 - d0) * e
                d.location = Vector((math.cos(ang) * dist, math.sin(ang) * dist - 0.032 * (dt ** 1.3), 0.004))
                sc = min(1.0, dt / 0.04)
                d.scale = Vector((sc, sc, sc))
            d.keyframe_insert("location", frame=f)
            d.keyframe_insert("scale", frame=f)

        for idx_d, (dr, dx, dy, dlen) in enumerate(drips):
            if f < f_impact + 2:
                dr.scale = Vector((0.001, 0.001, 0.001))
            else:
                dt = (f - (f_impact + 2)) / fps
                visc = 0.85 + 0.12 * (idx_d % 4)
                grow_y = min(1.35, 0.14 + 1.15 * (1.0 - math.exp(-dt * 1.45 * visc)))
                grow_x = min(1.0, 0.48 + 0.52 * (1.0 - math.exp(-dt * 8.0)))
                dr.scale = Vector((grow_x, grow_y, 1.0))
                dr.location = Vector((dx, dy - 0.015 * dt * visc, -0.014))
            dr.keyframe_insert("scale", frame=f)
            dr.keyframe_insert("location", frame=f)

        for idx_g, (g, vel, sp_sc) in enumerate(air_globs):
            if f < f_impact - 1:
                g.location = Vector((0.0, 10.0, -5.0))
                g.scale = Vector((0.001, 0.001, 0.001))
            else:
                dt = (f - (f_impact - 1)) / fps
                origin = impact_cam_pos + Vector((0.0, 0.70, -0.05))
                g.location = origin + Vector((vel.x * dt, vel.y * dt, vel.z * dt - 5.2 * dt * dt))
                sc = sp_sc * max(0.01, 1.0 - dt * 0.7)
                g.scale = Vector((sc, sc, sc))
            g.keyframe_insert("location", frame=f)
            g.keyframe_insert("scale", frame=f)

    return bpy.context.scene


def main():
    args = parse_args()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    scene = build_scene(args)

    if args.preview_frames.strip():
        frame_indices = [int(x.strip()) for x in args.preview_frames.split(",") if x.strip()]
    else:
        frame_indices = list(range(args.frames))

    print(f"[Blender Hook] Rendering {len(frame_indices)} frames ({args.width}x{args.height} @ {args.fps}fps, {args.samples} samples) -> {out_dir}")
    for f0 in frame_indices:
        scene.frame_set(f0 + 1)
        out_file = out_dir / f"frame_{f0:04d}.jpg"
        scene.render.filepath = str(out_file)
        bpy.ops.render.render(write_still=True)
    print(f"[Blender Hook] DONE! Rendered {len(frame_indices)} frames to {out_dir}")


if __name__ == "__main__":
    main()
