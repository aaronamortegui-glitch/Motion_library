"""Motion DNA 3D (phase 8): builds a scene from a JSON spec in Blender run in the background, renders it with alpha and
writes per-object anchors, so After Effects layers pin to 3D objects and stay live and editable.

    blender -b --factory-startup -P research/platforms/blender/mdna_3d.py -- scene.json [--frames 1-12] [--still 30]

(tools/blender3d.py finds Blender and runs this for you; the MCP tool render_3d calls it.)

Scene spec (metres, degrees, frames from 1, colours hex sRGB; look-dev presets from library/3d.json):
{
  "out": "renders/3d/shot1",            folder (relative to the spec file); beauty/, depth/, mask_<object>/, anchors.json
  "res": [1920, 1080], "fps": 30, "frames": [1, 90], "engine": "eevee" | "cycles", "samples": 64, "quality": "high" | "draft" | "hero" (library/3d.json qualities: hero = Cycles, Metal on a Mac or the CPU, OpenImageDenoise; for stills),
  "view": "AgX" (default; "Standard" when markers are on), "contrast": "medium" | "punchy" | "soft" | "neutral",
  "rig": "studio" | "softbox" | "dramatic" | "flat", "light_scale": 1.0, "light_distance": 1.0,
  "hdri": true (the rig's) | false | "studio_small_03_2k.hdr" (library/3d.json hdris, reflections only, never seen),
  "background": null (transparent) | "#0A211F",
  "floor": null | -1.0, "floor_color": "#0A211F"   a floor at that height: EEVEE cuts it out of the beauty and writes its
                                                   shadow + contact AO to shadow/ (white = none; AE makes it a shadow-coloured alpha layer);
                                                   Cycles makes it a shadow catcher
  "objects": [
    {"name": "Model", "type": "glb", "path": "assets/models/<your model>.glb", "size": 2.0, "material": "keep"},   (for The Agent use type "character", below)
    {"name": "Ball", "type": "sphere" | "cube" | "rounded_box" | "cylinder" | "torus" | "plane" | "text" | "empty",
     "size": 1.0, "text": "Hi", "extrude": 0.08, "material": "gloss" | {"preset": "gloss", "color": "#E2402F"},
     "loc": [0, 0, 0], "rot": [0, 0, 0], "scale": 1,
     "keys": [[1, {"loc": [0, 0, -2], "scale": 0.2}], [24, {"loc": [0, 0, 0], "scale": 1}]], "ease": "Land",
     "spin": 20 (degrees per second around Z, linear; not with rot keys), "parent": "OTHER", "bevel": 0.025},
    {"name": "Agent", "type": "character", "character": "the-agent", "size": 2.2 (height, m), "emotion": "neutral",
     "pose": "tray" | "down", "light": "steady" | "pulse" | "off" | "flash" (default: the emotion's own)}   The Agent built from its character file
                                         (research/platforms/blender/agent_3d.py): it stands on z = 0 of its "loc";
                                         anchors can name its parts: dome_light, antenna_tip, screen, eye_L, eye_R, seam,
                                         vents_head, vents_body, shoulder_L/R, claw_L/R, pedestal
     + "motion": "motion.glb" (rigged motion from tools/bonedry.py, played on our own parts; "motion_start" frame,
       "motion_speed", "motion_height" 2.2); named anchors ride on their part, so they follow the motion
  ],
  "camera": {"target": [0, 0, 0] | "OBJECT", "distance": 6, "height": 1.0, "azimuth": 0, "lens": 50,
             "fit": true | ["OBJECT", ...] (85 mm, azimuth 30, "tilt" 12 deg above, "margin" 0.25 around the bounding sphere),
             "dof": 4 (f-stop; focus on the target or "focus": "OBJECT"),
             "move": "orbit" | "push" | "dolly_in" | "dolly_out" | "truck" | "crane" | "reveal" | "static",
             "angle": 40, "amount": 0.3, "ease": "Surge", "start": 1, "frames": 60},
  "anchors": ["Ball", {"name": "tip", "object": "Head", "point": "top" | [x, y, z] (object-local), "radius": 0.3,
              "self_occlude": true}],   [x, y, z] is in the object's own units, before "size"/"scale" (a GLB: the model's
                                         units); self_occlude (default on, off for origin/center): hidden when the object
                                         itself turns in front of the point
  "passes": ["depth", "masks", "emit"],  masks = one alpha matte per anchored object (Cryptomatte), for text behind it;
                                         emit = the self-lit parts alone, glowed in AE (editable bloom)
  "export_glb": "scene.glb",             optional: the built objects as GLB (for After Effects' Advanced 3D, add_model)
  "markers_only": true                   with markers: hide everything else from the camera (pin position QA, no occlusion)
  "markers": 0.03                        optional QA: a small emissive sphere at every anchor (magenta, unlit: pin error is measured on it)
}

Why the anchors do not drift: an anchor is a point fixed in its object's own space (its origin, a bounding-box point
measured once at rest, or a given local offset), carried by the object's world matrix every frame and projected with
the render camera (sub-pixel, the same lens and sensor fit as the render). A bounding-box centre recomputed every frame
slides over a turning object; ours stays on the same spot of the surface. Each frame also records the depth, the size
on screen, whether the point is in frame and whether another object hides it (a ray cast), and the camera itself in
After Effects' space (position, point of interest, roll, zoom), so 3D text in AE can sit in the scene with real
perspective.
"""
import json
import math
import pathlib
import sys
import time

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Quaternion, Vector

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
LIB = json.loads((ROOT / "library/3d.json").read_text(encoding="utf-8"))
TOKENS = json.loads((ROOT / "tokens/superside_motion_tokens.json").read_text(encoding="utf-8"))
EASE = {e["name"].lower(): e["bezier"] for e in TOKENS["easings"]}
TWO_KEY = {e["name"].lower() for e in TOKENS["easings"] if isinstance((e.get("ae") or {}).get("out"), (dict, str))}


def log(*a):
    print("MDNA3D", *a, flush=True)


def lin(hexs):
    """sRGB hex -> linear RGBA (Blender colour sockets are linear)."""
    h = hexs.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c) + (1.0,)


def bezier(name, camera=False):
    n = (name or "Cruise").lower()
    if n not in EASE:
        raise ValueError(f"unknown ease {name}: one of {', '.join(e['name'] for e in TOKENS['easings'])}")
    if camera and n not in TWO_KEY:
        raise ValueError(f"ease {name} overshoots: camera moves take two-key tokens ({', '.join(sorted(TWO_KEY))})")
    return EASE[n]


def cycles_device(gpu=True):
    """Cycles on Apple Metal when this is a Mac with it, else the CPU. Never CUDA, OptiX or HIP: teammates use Macs and
    the plugin must give the same picture everywhere."""
    if gpu and sys.platform == "darwin":
        try:
            pr = bpy.context.preferences.addons["cycles"].preferences
            pr.compute_device_type = "METAL"; pr.get_devices()
            if any(d.type == "METAL" for d in pr.devices):
                for d in pr.devices:
                    d.use = d.type == "METAL"
                return "GPU"
        except Exception:
            pass
    return "CPU"


# ---------------------------------------------------------------- keys on token curves
def fcurves_of(idb):
    ad = idb.animation_data
    act = ad.action
    if hasattr(act, "fcurves"):
        return act.fcurves
    return act.layers[0].strips[0].channelbag(ad.action_slot).fcurves   # Blender 5: layered actions


def key_path(idb, path, index, frames_values, beziers):
    """Keys idb.path[index] at each (frame, value); segment i gets token bezier beziers[i] as free handles (exact)."""
    target = getattr(idb, path)
    for f, v in frames_values:
        target[index] = v
        idb.keyframe_insert(path, index=index, frame=f)
    fc = next(c for c in fcurves_of(idb) if c.data_path == path and c.array_index == index)
    pts = {round(k.co.x, 3): k for k in fc.keyframe_points}
    for i in range(len(frames_values) - 1):
        (f0, v0), (f1, v1) = frames_values[i], frames_values[i + 1]
        bz = beziers[min(i, len(beziers) - 1)]
        k0, k1 = pts[round(f0, 3)], pts[round(f1, 3)]
        k0.interpolation = "BEZIER" if bz != "linear" else "LINEAR"
        if bz == "linear":
            continue
        k0.handle_right_type = "FREE"; k1.handle_left_type = "FREE"
        dt, dv = f1 - f0, v1 - v0
        k0.handle_right = (f0 + bz[0] * dt, v0 + bz[1] * dv)
        k1.handle_left = (f0 + bz[2] * dt, v0 + bz[3] * dv)
    return fc


# ---------------------------------------------------------------- materials and look-dev
def material(spec, name):
    if spec in (None, "keep"):
        return None
    if isinstance(spec, str):
        spec = {"preset": spec}
    pre = dict(LIB["materials"].get(spec.get("preset", "matte"), {}))
    pre.update(spec)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    col = lin(pre.get("color", "#D9D4CC"))

    def setin(sock, val):
        if sock in b.inputs:
            b.inputs[sock].default_value = val
    setin("Base Color", col)
    setin("Roughness", pre.get("roughness", 0.5))
    setin("Metallic", pre.get("metallic", 0.0))
    setin("Specular IOR Level", pre.get("specular", 0.5))
    setin("Coat Weight", pre.get("coat", 0.0))
    setin("Coat Roughness", pre.get("coat_roughness", 0.03))
    setin("Transmission Weight", pre.get("transmission", 0.0))
    setin("IOR", pre.get("ior", 1.45))
    setin("Subsurface Weight", pre.get("subsurface", 0.0))
    setin("Subsurface Scale", pre.get("subsurface_scale", 0.015))
    if pre.get("subsurface"):
        setin("Subsurface Radius", tuple(lin(pre.get("color", "#D9D4CC"))[:3]))
    nt = m.node_tree
    if pre.get("bump"):   # a fine noise grain: soft-touch plastic reads as a real surface, not CG-smooth
        nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = float(pre.get("bump_scale", 800))
        bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = float(pre["bump"]); bp.inputs["Distance"].default_value = 0.002
        nt.links.new(nz.outputs["Fac"], bp.inputs["Height"]); nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    if pre.get("alpha") is not None:   # a thin glass layer that only catches highlights
        setin("Alpha", float(pre["alpha"]))
        try:
            m.surface_render_method = "BLENDED"
        except (AttributeError, TypeError):
            pass
    if pre.get("emission"):
        setin("Emission Color", lin(pre.get("emission_color", pre.get("color", "#FFFFFF"))))
        setin("Emission Strength", float(pre["emission"]) * 4)
    if pre.get("crt"):   # a CRT face: emissive scanlines with a dark edge vignette, in object space
        tc = nt.nodes.new("ShaderNodeTexCoord")
        mp = nt.nodes.new("ShaderNodeMapping"); he = pre.get("half_extent", [0.85, 0.05, 0.62])
        mp.inputs["Scale"].default_value = (1 / he[0], 1 / max(he[1], 1e-3), 1 / he[2])
        nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
        gr = nt.nodes.new("ShaderNodeTexGradient"); gr.gradient_type = "SPHERICAL"; nt.links.new(mp.outputs["Vector"], gr.inputs["Vector"])
        ramp = nt.nodes.new("ShaderNodeValToRGB"); ramp.color_ramp.elements[0].position = 0.0; ramp.color_ramp.elements[1].position = 0.45
        nt.links.new(gr.outputs["Fac"], ramp.inputs["Fac"])
        wv = nt.nodes.new("ShaderNodeTexWave"); wv.wave_type = "BANDS"; wv.bands_direction = "Z"
        wv.inputs["Scale"].default_value = float(pre.get("scanlines", 30)); nt.links.new(tc.outputs["Object"], wv.inputs["Vector"])
        mr = nt.nodes.new("ShaderNodeMapRange"); mr.inputs["To Min"].default_value = 0.55; nt.links.new(wv.outputs["Fac"], mr.inputs["Value"])
        mul = nt.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"
        nt.links.new(ramp.outputs["Color"], mul.inputs[0]); nt.links.new(mr.outputs["Result"], mul.inputs[1])
        st = nt.nodes.new("ShaderNodeMath"); st.operation = "MULTIPLY"; st.inputs[1].default_value = float(pre["crt"]) * 4
        nt.links.new(mul.outputs[0], st.inputs[0])
        setin("Emission Color", lin(pre.get("glow", "#2E6B4A")))
        nt.links.new(st.outputs[0], b.inputs["Emission Strength"])
    return m


def studio_hdri(name):
    """A studio HDRI: a path, one of library/3d.json "hdris" (CC0, research/platforms/assets/hdri), or one of Blender's
    bundled studio lights (datafiles/studiolights/world, e.g. "studio.exr"). None when it is not there."""
    d = bpy.utils.system_resource("DATAFILES", path="studiolights/world")
    for f in (pathlib.Path(name), ROOT / LIB.get("hdri_folder", "") / name, pathlib.Path(d or "") / name):
        if f.is_file():
            return f
    return None


def fit_points(objects, names):
    """World corners of the named objects' meshes (QA markers left out)."""
    return [ch.matrix_world @ Vector(k) for n in names for ch in mesh_children(objects[n])
            if not ch.name.startswith("MARKER ") for k in ch.bound_box]


def look(sc, spec, centre=None):
    rig = LIB["rigs"][spec.get("rig", "studio")]
    w = bpy.data.worlds.new("MDNA World"); sc.world = w; w.use_nodes = True
    nt = w.node_tree; bg = nt.nodes["Background"]; wo = nt.nodes["World Output"]
    bg.inputs[0].default_value = lin(rig["world"]); bg.inputs[1].default_value = rig["world_strength"]
    plate = spec.get("background")
    want = spec.get("hdri", True)
    name = want if isinstance(want, str) else rig.get("hdri", LIB.get("hdri_default", ""))   # a rig can say "hdri": false (flat)
    hd = studio_hdri(name) if want and name else None
    if hd:   # the HDRI only lights and reflects; the camera sees the plate colour (or nothing)
        env = nt.nodes.new("ShaderNodeTexEnvironment"); env.image = bpy.data.images.load(str(hd))
        mp = nt.nodes.new("ShaderNodeMapping"); tc = nt.nodes.new("ShaderNodeTexCoord")
        mp.inputs["Rotation"].default_value[2] = math.radians(float(rig.get("hdri_rotation", 0)))
        nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"]); nt.links.new(mp.outputs["Vector"], env.inputs["Vector"])
        nt.links.new(env.outputs["Color"], bg.inputs[0]); bg.inputs[1].default_value = float(rig.get("hdri_strength", 0.4))
        cam_bg = nt.nodes.new("ShaderNodeBackground"); cam_bg.inputs[0].default_value = lin(plate or rig["world"]); cam_bg.inputs[1].default_value = 1.0
        lp = nt.nodes.new("ShaderNodeLightPath"); mix = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs[0]); nt.links.new(bg.outputs[0], mix.inputs[1]); nt.links.new(cam_bg.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], wo.inputs["Surface"])
    elif plate:
        bg.inputs[0].default_value = lin(plate); bg.inputs[1].default_value = 1.0
    sc.render.film_transparent = not plate
    k = float(spec.get("light_scale", 1.0))
    cam = spec.get("camera") or {}
    caz = float(cam.get("azimuth", 30 if cam.get("fit") else 0))
    tgt = cam.get("target", [0, 0, 0])
    if isinstance(tgt, (list, tuple)):
        tgt = Vector(tgt)
    else:   # an object name: the lights circle that object, as the camera does
        ob = bpy.data.objects.get(str(tgt)); tgt = ob.matrix_world.translation.copy() if ob else Vector((0, 0, 0))
    if centre is not None:   # lights circle what the camera looks at
        tgt = centre
    ls = float(spec.get("light_distance", 1.0))
    for L in rig["lights"]:
        d = bpy.data.lights.new("MDNA " + L["name"], "AREA")
        d.energy = L["power"] * k; d.color = lin(L["color"])[:3]
        # EEVEE: rim and top strip cast no shadow, so the shadow pass stays the key's contact shadow. Not in Cycles: a light
        # without shadows shines through the object there (the mint rim washed the Agent's front)
        d.use_shadow = bool(L.get("shadow", True)) or sc.render.engine == "CYCLES"
        if L.get("size_y"):   # a strip
            d.shape = "RECTANGLE"; d.size = L["size"]; d.size_y = L["size_y"]
        else:
            d.size = L["size"]
        o = bpy.data.objects.new("MDNA " + L["name"], d); sc.collection.objects.link(o)
        # dir = [azimuth from the camera's side of the subject, unused, elevation]: the light sits on that sphere around
        # the camera target and aims at it, so a 3/4 camera keeps its key on the same side
        az, el = math.radians(L["dir"][0] + caz), math.radians(L["dir"][2])
        o.location = tgt + Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el))) * L["dist"] * ls
        o.rotation_euler = (tgt - o.location).to_track_quat("-Z", "Y").to_euler()   # a strip's long side: camera left-right
    if spec.get("floor") is not None:
        bpy.ops.mesh.primitive_plane_add(size=400, location=(0, 0, float(spec["floor"])))
        fl = bpy.context.active_object; fl.name = "MDNA Floor"
        if sc.render.engine == "CYCLES":
            fl.is_shadow_catcher = True   # Cycles: the floor keeps only its shadows, in the beauty's alpha
            # ...but it still bounces light: in the plate's colour, not default white (white bounced the mint rim onto the cream)
            fl.data.materials.append(material({"preset": "matte", "color": spec.get("floor_color") or plate or "#0A211F", "roughness": 0.9, "specular": 0.2}, "MDNA floor"))
        elif plate:   # on a plate the floor stays in the render (in the plate's tint): nothing to cut out
            fl.data.materials.append(material({"preset": "matte", "color": spec.get("floor_color") or plate, "roughness": 0.9, "specular": 0.2}, "MDNA floor"))
        else:   # EEVEE: the floor renders (a darkened plate tint, so bounce and edges match the plate) and is cut out of
            # the beauty by its own matte; its shadow and contact AO go to shadow/ (a shadow-coloured alpha layer in AE)
            fm = material({"preset": "matte", "color": spec.get("floor_color") or plate or "#0A211F", "roughness": 0.9, "specular": 0.2}, "MDNA floor")
            fl.data.materials.append(fm)


# ---------------------------------------------------------------- objects
def link(o, sc):
    if o.name not in sc.collection.objects:
        sc.collection.objects.link(o)


def mesh_children(o):
    return [c for c in [o] + list(o.children_recursive) if c.type in ("MESH", "CURVE", "FONT", "SURFACE", "META")]


def local_bounds(o):
    """Min/max corners of all its meshes, in o's own space (measured once, at rest)."""
    inv = o.matrix_world.inverted()
    pts = [inv @ (c.matrix_world @ Vector(corner)) for c in mesh_children(o) for corner in c.bound_box]
    if not pts:
        return Vector((-.5, -.5, -.5)), Vector((.5, .5, .5))
    return (Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
            Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))))


def find_file(p, base):
    """A path as given, else next to the spec, else from the repo root."""
    for c in (pathlib.Path(p), base / p, ROOT / p):
        if c.exists():
            return c.resolve()
    raise FileNotFoundError(p)


def make(spec, sc, base):
    t, name = spec.get("type", "cube"), spec["name"]
    size = float(spec.get("size", 1.0))
    if t == "glb":
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(find_file(spec["path"], base)))
        new = [o for o in bpy.data.objects if o not in before]
        o = bpy.data.objects.new(name, None); link(o, sc)
        for n in new:
            if n.parent is None:
                n.parent = o
        bpy.context.view_layer.update()
        lo, hi = local_bounds(o)
        dim = max(hi - lo) or 1.0
        centre = (lo + hi) / 2
        for n in new:   # centre the model on its wrapper and fit its largest side to `size`
            if n.parent is o:
                n.location -= centre
        o.scale = (size / dim,) * 3
        if spec.get("material") not in (None, "keep"):
            m = material(spec["material"], name + " material")
            for c in mesh_children(o):
                c.data.materials.clear(); c.data.materials.append(m)
    elif t == "empty":
        o = bpy.data.objects.new(name, None); link(o, sc)
    elif t == "character":   # a library character built from its character file: today The Agent
        if spec.get("character", "the-agent") != "the-agent":
            raise ValueError("character: only the-agent has a 3D build (library/characters/the-agent/character.json)")
        from agent_3d import build_agent
        o, _ = build_agent(sc, name, size, material, emotion=spec.get("emotion", "neutral"), pose=spec.get("pose", "tray"),
                           light=spec.get("light", "steady"))
    else:
        ops = {"sphere": lambda: bpy.ops.mesh.primitive_uv_sphere_add(radius=size / 2, segments=64, ring_count=32),
               "cube": lambda: bpy.ops.mesh.primitive_cube_add(size=size),
               "rounded_box": lambda: bpy.ops.mesh.primitive_cube_add(size=size),
               "cylinder": lambda: bpy.ops.mesh.primitive_cylinder_add(radius=size / 2, depth=size, vertices=64),
               "torus": lambda: bpy.ops.mesh.primitive_torus_add(major_radius=size * 0.4, minor_radius=size * 0.1, major_segments=96, minor_segments=32),
               "plane": lambda: bpy.ops.mesh.primitive_plane_add(size=size)}
        if t == "text":
            cu = bpy.data.curves.new(name, "FONT"); cu.body = spec.get("text", name); cu.align_x = "CENTER"; cu.align_y = "CENTER"
            cu.size = size; cu.extrude = float(spec.get("extrude", 0.05)); cu.bevel_depth = float(spec.get("bevel", 0.005))
            if spec.get("font"):
                cu.font = bpy.data.fonts.load(str(find_file(spec["font"], base)))
            o = bpy.data.objects.new(name, cu); link(o, sc)
            o.rotation_euler = (math.pi / 2, 0, 0)   # stands up, facing the front camera
        elif t in ops:
            ops[t]()
            o = bpy.context.active_object; o.name = name
            if t == "rounded_box":
                mod = o.modifiers.new("Bevel", "BEVEL"); mod.width = size * float(spec.get("bevel", 0.12)); mod.segments = 6
            elif t in ("cube", "cylinder", "plane") and spec.get("bevel", 0.025):   # no knife edges: real objects catch light on their edges
                mod = o.modifiers.new("Bevel", "BEVEL"); mod.width = size * float(spec.get("bevel", 0.025)); mod.segments = 4
                mod.limit_method = "ANGLE"; mod.angle_limit = math.radians(30); mod.harden_normals = True
            if t in ("sphere", "torus", "cylinder", "rounded_box"):
                for p in o.data.polygons:
                    p.use_smooth = True
        else:
            raise ValueError(f"object type {t}: glb, character, sphere, cube, rounded_box, cylinder, torus, plane, text or empty")
        m = material(spec.get("material", "matte"), name + " material")
        if m and o.type in ("MESH", "FONT"):
            o.data.materials.append(m)
    if "loc" in spec:
        o.location = spec["loc"]
    if "rot" in spec:
        o.rotation_euler = [math.radians(a) for a in spec["rot"]]
    if "scale" in spec:
        s = spec["scale"]
        s = [s] * 3 if isinstance(s, (int, float)) else s
        o.scale = [o.scale[i] * s[i] for i in range(3)]
    return o


def animate(o, spec, fps):
    keys = spec.get("keys") or []
    if spec.get("spin") and any("rot" in k[1] for k in keys):
        raise ValueError(f"{spec.get('name', 'object')}: spin and rot keys both drive the Z rotation; use one (put the spin in the rot keys)")
    if len(keys) >= 2:
        eases = spec.get("ease", "Cruise")
        eases = eases if isinstance(eases, list) else [eases] * (len(keys) - 1)
        bzs = [bezier(e) if e.lower() != "linear" else "linear" for e in eases]
        base = {"loc": list(o.location), "rot": [math.degrees(a) for a in o.rotation_euler], "scale": list(o.scale)}
        unit = list(o.scale)
        for ch, path in (("loc", "location"), ("rot", "rotation_euler"), ("scale", "scale")):
            if not any(ch in k[1] for k in keys):
                continue
            vals, last = [], base[ch]
            for f, kv in keys:
                v = kv.get(ch, last)
                if ch == "scale":   # scale keys are relative to the fitted size (1 = as built)
                    v = [v * unit[i] for i in range(3)] if isinstance(v, (int, float)) else [v[i] * unit[i] for i in range(3)]
                last = kv.get(ch, last)
                vals.append((float(f), [math.radians(a) for a in v] if ch == "rot" else list(v)))
            for i in range(3):
                key_path(o, path, i, [(f, v[i]) for f, v in vals], bzs)
    if spec.get("spin"):
        sc = bpy.context.scene
        f0, f1 = sc.frame_start, sc.frame_end
        z0 = o.rotation_euler[2]
        key_path(o, "rotation_euler", 2, [(f0, z0), (f1, z0 + math.radians(spec["spin"]) * (f1 - f0) / fps)], ["linear"])


# ---------------------------------------------------------------- rigged motion from a GLB (BoneDry)
def read_glb_motion(path):
    """Per-node animation of a GLB as {node: {"t": [s], "T": [Vector], "R": [Quaternion]}} in Blender axes (Z up).
    BoneDry writes one node per rigid part, mesh at rest and TRS = the part's motion from rest (tools/bonedry.py)."""
    import struct
    b = pathlib.Path(path).read_bytes()
    n = struct.unpack("<I", b[12:16])[0]
    j = json.loads(b[20:20 + n])
    off = 20 + n
    binlen = struct.unpack("<I", b[off:off + 4])[0]
    blob = b[off + 8:off + 8 + binlen]
    width = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}

    def acc(i):
        a = j["accessors"][i]; bv = j["bufferViews"][a["bufferView"]]
        w = width[a["type"]]; start = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        stride = bv.get("byteStride") or 4 * w
        return [struct.unpack_from("<" + "f" * w, blob, start + k * stride) for k in range(a["count"])]
    out = {}
    anims = j.get("animations") or []
    if not anims:
        raise ValueError(f"motion {path}: the GLB has no animation")
    for ch in anims[0]["channels"]:
        smp = anims[0]["samplers"][ch["sampler"]]
        node = j["nodes"][ch["target"]["node"]].get("name", str(ch["target"]["node"]))
        t, v = [x[0] for x in acc(smp["input"])], acc(smp["output"])
        d = out.setdefault(node, {"t": t})
        if ch["target"]["path"] == "translation":
            d["T"] = [Vector((x, -z, y)) for x, y, z in v]          # glTF Y up -> Blender Z up
        elif ch["target"]["path"] == "rotation":
            d["R"] = [Quaternion((w, x, -z, y)) for x, y, z, w in v]
    return out


def _sample(t, ts, vals, slerp=False):
    if t <= ts[0]:
        return vals[0]
    if t >= ts[-1]:
        return vals[-1]
    k = next(i for i in range(1, len(ts)) if ts[i] >= t)
    u = (t - ts[k - 1]) / max(ts[k] - ts[k - 1], 1e-9)
    return vals[k - 1].slerp(vals[k], u) if slerp else vals[k - 1].lerp(vals[k], u)


def play_motion(root, spec, base, fps):
    """Keys The Agent's parts with a rigged motion (spec "motion": GLB path). Each rigid group of agent_3d.RIGID_GROUPS
    gets its node's motion, applied in the character's own space; our meshes, materials and anchors stay ours.
    "motion_start": first frame (default the scene's), "motion_speed": 1.0, "motion_height": the height the parts were
    exported at (2.2 m, tools/bonedry.py parts)."""
    from agent_3d import RIGID_GROUPS
    mot = read_glb_motion(find_file(spec["motion"], base))
    sc = bpy.context.scene
    f0 = int(spec.get("motion_start", sc.frame_start)); speed = float(spec.get("motion_speed", 1.0))
    k = float(spec.get("size", 2.2)) / float(spec.get("motion_height", 2.2))
    missing = [g for g in RIGID_GROUPS if g not in mot]
    if missing:
        raise ValueError(f"motion {spec['motion']}: no track for {', '.join(missing)} (nodes: {', '.join(mot)})")
    for g, names in RIGID_GROUPS.items():
        m = mot[g]; ts = m["t"]
        T = m.get("T") or [Vector()] * len(ts); R = m.get("R") or [Quaternion()] * len(ts)
        for i in range(1, len(R)):   # keep quaternions on one side, no flips between samples
            R[i].make_compatible(R[i - 1])
        for nm in names:
            o = bpy.data.objects.get(f"{root.name} {nm}")
            if o is None:
                continue
            rest = o.matrix_basis.copy()
            o.rotation_mode = "QUATERNION"
            prev = None
            for f in range(sc.frame_start, sc.frame_end + 1):
                t = max(0.0, (f - f0) / fps * speed)
                D = Matrix.Translation(_sample(t, ts, T) * k) @ _sample(t, ts, R, slerp=True).to_matrix().to_4x4()
                loc, q, scl = (D @ rest).decompose()
                if prev is not None:
                    q.make_compatible(prev)
                prev = q
                o.location, o.rotation_quaternion, o.scale = loc, q, scl
                o.keyframe_insert("location", frame=f); o.keyframe_insert("rotation_quaternion", frame=f)
            for fc in fcurves_of(o):
                for kp in fc.keyframe_points:
                    kp.interpolation = "LINEAR"


# ---------------------------------------------------------------- camera rig on token curves
def camera_rig(sc, spec, objects):
    c = dict(spec.get("camera") or {})
    mv = c.get("move", "static")
    if mv not in LIB["camera_moves"]:
        raise ValueError(f"camera move {mv}: one of {', '.join(LIB['camera_moves'])}")
    pre = dict(LIB["camera_moves"][mv]); pre.update(c)
    tgt = c.get("target", [0, 0, 0])
    T = objects[tgt].matrix_world.translation.copy() if isinstance(tgt, str) else Vector(tgt)
    d, h, az = float(c.get("distance", 6)), float(c.get("height", 1.0)), float(c.get("azimuth", 0))
    if c.get("fit"):   # product framing: 85 mm, a 3/4 view, a little above the eye line, the subject's bounding sphere
        # fitted with a margin (default 15 % + 10 % room for labels) at the hero position
        names = c["fit"] if isinstance(c["fit"], list) else list(objects)
        pts = fit_points(objects, names)
        if not pts:
            raise ValueError("camera fit: no mesh among " + ", ".join(names))
        lo = Vector([min(p[i] for p in pts) for i in range(3)]); hi = Vector([max(p[i] for p in pts) for i in range(3)])
        T = (lo + hi) / 2 if "target" not in c else T
        R = max((p - T).length for p in pts)
        c.setdefault("lens", 85); az = float(c.get("azimuth", 30))
        W, H = sc.render.resolution_x, sc.render.resolution_y
        half = min(math.atan(18 / float(c["lens"])), math.atan(18 * H / W / float(c["lens"])))
        tilt = math.radians(float(c.get("tilt", 12)))
        D = R * (1 + float(c.get("margin", 0.25))) / math.sin(half)
        d, h = D * math.cos(tilt), D * math.sin(tilt)
    rig = bpy.data.objects.new("CAM RIG", None); link(rig, sc); rig.location = T; rig.rotation_euler = (0, 0, math.radians(az))
    cam = bpy.data.objects.new("CAMERA", bpy.data.cameras.new("CAMERA")); link(cam, sc); sc.camera = cam
    cam.parent = rig; cam.location = (0, -d, h)
    cam.data.lens = float(c.get("lens", 50)); cam.data.sensor_fit = "HORIZONTAL"; cam.data.sensor_width = 36
    cam.data.clip_start, cam.data.clip_end = 0.05, 500
    aim = cam.constraints.new("TRACK_TO"); aim.target = rig; aim.track_axis = "TRACK_NEGATIVE_Z"; aim.up_axis = "UP_Y"
    if c.get("dof"):   # focus on the target (or "focus": an object), a 7-blade iris; keep labels on what is sharp
        cam.data.dof.use_dof = True; cam.data.dof.aperture_fstop = float(c["dof"]); cam.data.dof.aperture_blades = 7
        fo = objects[c["focus"]] if c.get("focus") in objects else rig
        pts = fo.get("mdna_points") if fo is not rig else None
        if pts and "screen" in pts:   # a character: focus on its face, not on its feet (the root sits on the ground)
            fe = bpy.data.objects.new("MDNA focus", None); link(fe, sc); fe.parent = fo; fe.location = tuple(pts["screen"]); fo = fe
        cam.data.dof.focus_object = fo
    f0 = float(c.get("start", sc.frame_start))
    f1 = f0 + float(c.get("frames", sc.frame_end - f0)) if pre.get("duration") != "whole shot" or "frames" in c else float(sc.frame_end)
    bz = [bezier(pre.get("ease", "Cruise"), camera=True)]
    amt, ang = float(pre.get("amount", 0)), float(pre.get("angle", 0))
    if mv in ("push", "dolly_in"):
        key_path(cam, "location", 1, [(f0, -d), (f1, -d * (1 - amt))], bz)
    elif mv == "dolly_out":
        key_path(cam, "location", 1, [(f0, -d), (f1, -d * (1 + amt))], bz)
    elif mv == "orbit":
        key_path(rig, "rotation_euler", 2, [(f0, math.radians(az)), (f1, math.radians(az + ang))], bz)
    elif mv == "truck":
        r = Vector((math.cos(math.radians(az)), math.sin(math.radians(az)), 0))
        for i in range(3):
            key_path(rig, "location", i, [(f0, T[i]), (f1, T[i] + r[i] * amt)], bz)
    elif mv == "crane":
        key_path(cam, "location", 2, [(f0, h), (f1, h + amt)], bz)
    elif mv == "reveal":
        key_path(rig, "rotation_euler", 2, [(f0, math.radians(az - ang)), (f1, math.radians(az))], bz)
        key_path(cam, "location", 1, [(f0, -d * (1 + amt)), (f1, -d)], bz)
    return cam, rig, {"move": mv, "ease": pre.get("ease"), "frames": [f0, f1], "target": list(T)}


# ---------------------------------------------------------------- anchors
POINTS = {"center": lambda lo, hi: (lo + hi) / 2,
          "top": lambda lo, hi: Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, hi.z)),
          "bottom": lambda lo, hi: Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z)),
          "front": lambda lo, hi: Vector(((lo.x + hi.x) / 2, lo.y, (lo.z + hi.z) / 2)),
          "left": lambda lo, hi: Vector((lo.x, (lo.y + hi.y) / 2, (lo.z + hi.z) / 2)),
          "right": lambda lo, hi: Vector((hi.x, (lo.y + hi.y) / 2, (lo.z + hi.z) / 2))}


def anchor_specs(spec, objects):
    out = []
    for a in spec.get("anchors", []):
        a = {"name": a, "object": a} if isinstance(a, str) else dict(a)
        a.setdefault("object", a["name"])
        o = objects.get(a["object"])
        if o is None:
            raise ValueError(f"anchor {a['name']}: no object {a['object']}")
        lo, hi = local_bounds(o)
        pt = a.get("point", "origin")
        named = dict(o.get("mdna_points", {}))   # a character's own parts (dome_light, antenna_tip, screen, ...)
        if isinstance(pt, (list, tuple)):
            a["local"] = Vector(pt)
        elif pt == "origin":
            a["local"] = Vector((0, 0, 0))
        elif pt in named:
            a["local"] = Vector(named[pt])
            part = ((o.get("mdna_point_parts") or {}).get(pt) or [None])[0]
            if part and part in bpy.data.objects:   # the point rides on its own part, so it follows rigged motion
                bpy.context.view_layer.update()
                a["carrier"] = bpy.data.objects[part]
                a["local"] = a["carrier"].matrix_world.inverted() @ (o.matrix_world @ a["local"])
        elif pt in POINTS:
            a["local"] = POINTS[pt](lo, hi)
        else:
            raise ValueError(f"anchor {a['name']}: point {pt} is not origin, {', '.join(POINTS)}{', ' + ', '.join(named) if named else ''} or [x, y, z]")
        # radius in world metres at rest: the bounding sphere (object scale included)
        a["radius_m"] = float(a.get("radius", ((hi - lo).length / 2) * max(o.matrix_world.to_scale())))
        a["self_occlude"] = bool(a.get("self_occlude", pt not in ("origin", "center")))   # inside points would always hit their own mesh
        a["obj"], a["lo"], a["hi"] = o, lo, hi
        a.setdefault("carrier", o)
        out.append(a)
    return out


def to_ae(v, W, H, s):
    """Blender world (Z up, metres) -> After Effects world (Y down, Z away from the default camera, px; origin at comp centre)."""
    return [W / 2 + s * v.x, H / 2 - s * v.z, s * v.y]


def dir_ae(v):
    return Vector((v.x, -v.z, v.y))


def camera_ae(sc, cam, W, H, s, aim_dist):
    """The render camera as an After Effects two-node camera: position, point of interest, Z rotation (roll), zoom (px)."""
    M = cam.matrix_world
    R = M.to_3x3().normalized()
    pos = M.translation
    fwd, up = dir_ae(R @ Vector((0, 0, -1))).normalized(), dir_ae(R @ Vector((0, 1, 0))).normalized()
    # After Effects aims a two-node camera with world up = -Y; roll is the turn from that up to the real one, about fwd
    r0 = fwd.cross(Vector((0, -1, 0)))
    if r0.length < 1e-6:
        r0 = Vector((1, 0, 0))
    r0.normalize()
    u0 = r0.cross(fwd)
    roll = math.degrees(math.atan2(u0.cross(up).dot(fwd), u0.dot(up)))
    p_cam = M @ Vector((1, 0, -1))   # a point 1 m right at 1 m depth gives the zoom (px from centre at unit depth)
    zoom = (world_to_camera_view(sc, cam, p_cam).x - 0.5) * W
    pae = to_ae(pos, W, H, s)
    return pae, [pae[i] + fwd[i] * aim_dist * s for i in range(3)], roll, zoom


def is_occluded(sc, dg, cam_pos, p, own, self_occlude=True):
    """True when geometry lies between the camera and the point. Another object always hides it; the anchor's own object
    hides it only when it is crossed well before the point (a point on its far side once it turns), and only for
    points on or outside its surface (self_occlude; off for origin/center, which sit inside). QA markers never hide."""
    d = p - cam_pos
    dist = d.length
    if dist < 1e-6:
        return False
    # own-mesh hits closer than tol to the point are the surface it sits on (facets, bevels); 8 cm (the old 1 %) let a
    # point on the far side of a thin part (the Agent's CRT lip, 8 cm deep) show through, so keep it to millimetres
    u, tol, start, left = d.normalized(), max(0.006, 0.0015 * dist), cam_pos.copy(), dist - 1e-3
    for _ in range(64):
        hit, loc, _n, _i, ob, _m = sc.ray_cast(dg, start, u, distance=left)
        if not hit or ob is None:
            return False
        travelled = (loc - cam_pos).length
        if travelled >= dist - 1e-3:
            return False
        name = ob.original.name
        if not name.startswith("MARKER ") and not ob.original.get("mdna_no_occlude"):   # glass sheets never hide a point
            if ob.original not in own:
                return True
            if self_occlude and travelled < dist - tol:
                return True
        start = loc + u * 1e-4
        left = dist - 1e-3 - (start - cam_pos).length
        if left <= 0:
            return False
    return False


def write_anchors(sc, cam, anchors, frames, out, W, H, s, rig_info, qa=False):
    dg = bpy.context.evaluated_depsgraph_get()
    A = {a["name"]: {"object": a["object"], "point": list(a["local"]), "radius_m": a["radius_m"],
                     "x": [], "y": [], "depth": [], "radius": [], "in_frame": [], "occluded": [], "visible": [], "world": []} for a in anchors}
    C = {"position": [], "poi": [], "roll": [], "zoom": []}
    shift = abs(cam.data.shift_x) > 1e-6 or abs(cam.data.shift_y) > 1e-6
    for fr in range(frames[0], frames[1] + 1):
        sc.frame_set(fr)
        dg = bpy.context.evaluated_depsgraph_get()
        cpos = cam.matrix_world.translation.copy()
        right = (cam.matrix_world.to_3x3() @ Vector((1, 0, 0))).normalized()
        tgt = Vector(rig_info["target"]) if rig_info else Vector((0, 0, 0))
        pae, poi, roll, zoom = camera_ae(sc, cam, W, H, s, max((tgt - cpos).length, 0.1))
        for k, v in (("position", pae), ("poi", poi), ("roll", roll), ("zoom", zoom)):
            C[k].append([round(x, 4) for x in v] if isinstance(v, list) else round(v, 5))
        for a in anchors:
            o, R = a["obj"], A[a["name"]]
            p = a["carrier"].matrix_world @ a["local"]
            v = world_to_camera_view(sc, cam, p)
            e = world_to_camera_view(sc, cam, p + right * a["radius_m"])
            x, y = v.x * W, (1 - v.y) * H
            inside = v.z > 0 and 0 <= v.x <= 1 and 0 <= v.y <= 1
            occ = is_occluded(sc, dg, cpos, p, set(mesh_children(o)) | {o}, a["self_occlude"])
            shown = not o.hide_render
            R["x"].append(round(x, 4)); R["y"].append(round(y, 4)); R["depth"].append(round(v.z, 5))
            R["radius"].append(round(math.hypot((e.x - v.x) * W, (e.y - v.y) * H), 3))
            R["in_frame"].append(int(inside)); R["occluded"].append(int(occ)); R["visible"].append(int(inside and shown and not occ))
            R["world"].append([round(c, 4) for c in to_ae(p, W, H, s)])
            if qa:   # the other way to anchor (a bounding-box centre recomputed each frame), kept only to measure its drift
                pts = [c.matrix_world @ Vector(k) for c in mesh_children(o) if not c.name.startswith("MARKER ") for k in c.bound_box]
                bc = (Vector([min(q[i] for q in pts) for i in range(3)]) + Vector([max(q[i] for q in pts) for i in range(3)])) / 2
                cv, oc = world_to_camera_view(sc, cam, bc), world_to_camera_view(sc, cam, o.matrix_world @ ((a["lo"] + a["hi"]) / 2))
                R.setdefault("qa_bbox_center", []).append([round(cv.x * W, 3), round((1 - cv.y) * H, 3)])
                R.setdefault("qa_rest_center", []).append([round(oc.x * W, 3), round((1 - oc.y) * H, 3)])
                pn = (o.get("mdna_point_parts") or {}).get(a.get("point")) if isinstance(a.get("point"), str) else None
                pp = [bpy.data.objects[n].matrix_world @ Vector(k) for n in (pn or []) if n in bpy.data.objects for k in bpy.data.objects[n].bound_box]
                if pp:   # the part's own meshes, world bounding-box centre (how MotionMaxxing X anchors an object)
                    pc = world_to_camera_view(sc, cam, (Vector([min(q[i] for q in pp) for i in range(3)]) + Vector([max(q[i] for q in pp) for i in range(3)])) / 2)
                    R.setdefault("qa_part_bbox", []).append([round(pc.x * W, 3), round((1 - pc.y) * H, 3)])
    data = {"version": 1, "fps": sc.render.fps, "frames": list(frames), "res": [W, H], "px_per_m": s,
            "conventions": "x, y: render pixels from the top left (sub-pixel); depth: metres along the view; radius: px on screen; "
                           "world and camera: After Effects 3D space (px, origin at the comp centre, Y down)",
            "camera": dict(C, lens_shift=shift, ortho=cam.data.type == "ORTHO", rig=rig_info), "anchors": A}
    (out / "anchors.json").write_text(json.dumps(data), encoding="utf-8")
    return data


# ---------------------------------------------------------------- passes
def passes(sc, spec, out, anchors):
    want = set(spec.get("passes") or [])
    floor = bpy.data.objects.get("MDNA Floor") if sc.render.engine != "CYCLES" and sc.render.film_transparent else None
    if not want and not floor:
        return {}
    vl = sc.view_layers[0]
    tree = bpy.data.node_groups.new("MDNA passes", "CompositorNodeTree"); sc.compositing_node_group = tree
    rl = tree.nodes.new("CompositorNodeRLayers")
    go = tree.nodes.new("NodeGroupOutput")
    tree.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    tree.links.new(rl.outputs["Image"], go.inputs[0])   # the beauty still goes to the render output
    made = {}

    def output(folder, prefix, sock, exr=False, rgb=False, view="Raw"):   # one File Output node per pass: its own folder
        fo = tree.nodes.new("CompositorNodeOutputFile")
        fo.directory = str(out / folder) + "/"; fo.file_name = ""
        fo.format.media_type = "IMAGE"
        if exr:
            fo.format.file_format = "OPEN_EXR"; fo.format.color_depth = "32"
        else:
            fo.format.file_format = "PNG"; fo.format.color_mode = "RGB" if rgb else "BW"; fo.format.color_depth = "16"
            if not rgb:   # data, never through the AgX view: mattes as coverage (Raw); the shadow sRGB-encoded (Standard),
                # because AE darkens its 8/16-bpc plate in display space, where a linear light ratio r reads as r^(1/2.2)
                fo.format.color_management = "OVERRIDE"; fo.format.view_settings.view_transform = view
                fo.format.view_settings.look = "None"
        it = fo.file_output_items.new("RGBA" if rgb else "FLOAT", prefix)
        tree.links.new(sock, fo.inputs[it.name])
        return f"{folder}/{prefix}####.{'exr' if exr else 'png'}"

    def mnode(op, a, b=None, val=None):
        n = tree.nodes.new("ShaderNodeMath"); n.operation = op
        tree.links.new(a, n.inputs[0])
        if b is not None:
            tree.links.new(b, n.inputs[1])
        elif val is not None:
            n.inputs[1].default_value = val
        return n.outputs[0]
    if floor:   # cut the floor out of the beauty; its shadow (with contact AO) goes to shadow/
        vl.use_pass_cryptomatte_object = True; vl.use_pass_shadow = True; vl.use_pass_ambient_occlusion = True
        fm = tree.nodes.new("CompositorNodeCryptomatteV2"); fm.matte_id = floor.name
        inv = tree.nodes.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1.0
        tree.links.new(fm.outputs["Matte"], inv.inputs[1])
        sa = tree.nodes.new("CompositorNodeSetAlpha")   # "Apply Mask": colour and alpha times the mask (premultiplied)
        tree.links.new(rl.outputs["Image"], sa.inputs["Image"]); tree.links.new(inv.outputs[0], sa.inputs["Alpha"])
        tree.links.new(sa.outputs["Image"], go.inputs[0])
        sh = tree.nodes.new("CompositorNodeRGBToBW"); tree.links.new(rl.outputs["Shadow"], sh.inputs[0])
        ao = tree.nodes.new("CompositorNodeRGBToBW"); tree.links.new(rl.outputs["Ambient Occlusion"], ao.inputs[0])
        lit = mnode("MULTIPLY", sh.outputs[0], ao.outputs[0])   # 1 = fully lit floor, 0 = full shadow
        dark = tree.nodes.new("ShaderNodeMath"); dark.operation = "SUBTRACT"; dark.inputs[0].default_value = 1.0
        tree.links.new(lit, dark.inputs[1])
        amount = mnode("MULTIPLY", dark.outputs[0], fm.outputs["Matte"])   # only on the floor
        white = tree.nodes.new("ShaderNodeMath"); white.operation = "SUBTRACT"; white.inputs[0].default_value = 1.0
        tree.links.new(amount, white.inputs[1])
        made["shadow"] = output("shadow", "shadow_", white.outputs[0], view="Standard")
    if "emit" in want:   # self-lit parts (screens, eyes) on their own: AE glows them, editable
        vl.use_pass_emit = True
        made["emit"] = output("emit", "emit_", rl.outputs["Emission"], rgb=True)
    if "depth" in want:
        vl.use_pass_z = True
        made["depth"] = output("depth", "depth_", rl.outputs["Depth"], exr=True)
    if "masks" in want and anchors:
        vl.use_pass_cryptomatte_object = True
        for a in anchors:
            o = a["obj"]
            if o.name in made.get("masks", {}):
                continue
            cm = tree.nodes.new("CompositorNodeCryptomatteV2")
            cm.matte_id = ",".join(c.name for c in mesh_children(o) if not c.name.startswith("MARKER "))
            safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in o.name)
            made.setdefault("masks", {})[o.name] = output(f"mask_{safe}", "mask_", cm.outputs["Matte"])
    return made


# ---------------------------------------------------------------- main
def build(spec, base):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    W, H = spec.get("res", [1920, 1080])
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = int(W), int(H), 100
    sc.render.pixel_aspect_x = sc.render.pixel_aspect_y = 1
    fps = int(spec.get("fps", 30)); sc.render.fps = fps
    f0, f1 = spec.get("frames", [1, 60]); sc.frame_start, sc.frame_end = int(f0), int(f1)
    q = spec.get("quality", "high")
    qd = LIB.get("qualities", {}).get(q, {})   # "hero": Cycles for stills; EEVEE stays the default for motion
    if spec.get("engine", qd.get("engine", "eevee")) == "cycles":
        sc.render.engine = "CYCLES"; cy = sc.cycles
        cy.samples = int(spec.get("samples", qd.get("samples", 64)))
        cy.device = cycles_device(spec.get("gpu", True))
        cy.use_denoising = bool(spec.get("denoise", qd.get("denoise", True)))
        if cy.use_denoising and hasattr(cy, "denoiser"):
            cy.denoiser = "OPENIMAGEDENOISE"   # CPU denoiser, the same result on every machine (no OptiX)
            if hasattr(cy, "denoising_use_gpu"):
                cy.denoising_use_gpu = False
        if hasattr(cy, "use_adaptive_sampling"):
            cy.use_adaptive_sampling = True; cy.adaptive_threshold = float(spec.get("noise_threshold", qd.get("noise_threshold", 0.01)))
        for k in ("max_bounces", "glossy_bounces", "diffuse_bounces", "transmission_bounces"):
            if k in qd and hasattr(cy, k):
                setattr(cy, k, int(qd[k]))
        sc.render.use_persistent_data = True
        try:
            cy.film_transparent_glass = True
        except AttributeError:
            pass
    else:
        sc.render.engine = "BLENDER_EEVEE"   # Blender 5 id (4.2-4.5 called it BLENDER_EEVEE_NEXT; main() needs 5.0+)
        e = sc.eevee; e.taa_render_samples = int(spec.get("samples", qd.get("samples", 64)))
        for k, v in (("use_raytracing", q != "draft"), ("shadow_ray_count", 2 if q != "draft" else 1),
                     ("shadow_step_count", 8 if q != "draft" else 4), ("use_fast_gi", q != "draft"), ("use_shadow_jitter_viewport", False)):
            if hasattr(e, k):
                setattr(e, k, v)
    # AgX: highlights roll off like a camera, not clipped to white. The brand's exact hexes live on the AE layers, not
    # in the render. QA renders with markers keep Standard: AgX turns a bright magenta marker white.
    view = spec.get("view") or ("Standard" if spec.get("markers") else "AgX")
    sc.view_settings.view_transform = view
    if view == "AgX":
        sc.view_settings.look = {"neutral": "None", "medium": "AgX - Medium High Contrast", "punchy": "AgX - Punchy",
                                 "soft": "AgX - Medium Low Contrast"}.get(spec.get("contrast", "medium"), "AgX - Medium High Contrast")
    sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGBA"
    sc.render.image_settings.color_depth = str(spec.get("depth", 8))
    sc.render.use_motion_blur = bool(spec.get("motion_blur", False))
    objects = {}
    for o in spec.get("objects", []):
        objects[o["name"]] = make(o, sc, base)
    for o in spec.get("objects", []):
        if o.get("parent"):
            objects[o["name"]].parent = objects[o["parent"]]
    bpy.context.view_layer.update()
    cs, centre = spec.get("camera") or {}, None
    if cs.get("fit") and "target" not in cs:   # the lights circle the framed subject, like the camera
        fp = fit_points(objects, cs["fit"] if isinstance(cs["fit"], list) else list(objects))
        if fp:
            centre = (Vector([min(q[i] for q in fp) for i in range(3)]) + Vector([max(q[i] for q in fp) for i in range(3)])) / 2
    look(sc, spec, centre)
    anchors = anchor_specs(spec, objects)   # measured at rest, before any key moves or shrinks the objects
    for o in spec.get("objects", []):
        animate(objects[o["name"]], o, fps)
    for o in spec.get("objects", []):
        if o.get("motion"):
            if o.get("type") != "character":
                raise ValueError(f"{o['name']}: motion plays on a character (The Agent's rigid parts)")
            play_motion(objects[o["name"]], o, base, fps)
    cam, rig, rig_info = camera_rig(sc, spec, objects)
    if spec.get("markers"):
        mk = material({"preset": "emissive", "color": "#000000", "emission_color": "#FF00FF", "roughness": 1, "specular": 0}, "MDNA marker")   # unlit magenta
        for a in anchors:
            bpy.ops.mesh.primitive_uv_sphere_add(radius=float(spec["markers"]), segments=24, ring_count=12)
            m = bpy.context.active_object; m.name = "MARKER " + a["name"]; m.data.materials.append(mk)
            m.parent = a["carrier"]; m.matrix_parent_inverse = Matrix.Identity(4)
            m.location = a["local"]
            m.scale = [1 / max(x, 1e-6) for x in a["carrier"].matrix_world.to_scale()]   # constant world size whatever the object's scale
        if spec.get("markers_only"):   # position QA: only the markers reach the camera, so a marker on a convex tip is never
            # half buried in its own surface; visibility is checked on a normal markers render
            for ob in sc.objects:
                if ob.type == "MESH" and not ob.name.startswith("MARKER "):
                    ob.visible_camera = False
    return sc, cam, objects, anchors, rig_info, (W, H)


MIN_BLENDER = (5, 0, 0)   # the compositor node groups (passes) and the EEVEE id are Blender 5 API


def main(argv):
    if bpy.app.version < MIN_BLENDER:
        sys.exit(f"Motion DNA 3D needs Blender {'.'.join(map(str, MIN_BLENDER))} or newer; this is {bpy.app.version_string}. "
                 "Install a newer Blender (blender.org) or point MDNA_BLENDER at it.")
    import argparse
    ap = argparse.ArgumentParser(prog="mdna_3d")
    ap.add_argument("spec"); ap.add_argument("--frames", default=""); ap.add_argument("--still", type=int, default=None)
    ap.add_argument("--no-render", action="store_true", help="anchors and GLB only")
    o = ap.parse_args(argv)
    sp = pathlib.Path(o.spec).resolve()
    spec = json.loads(sp.read_text(encoding="utf-8"))
    out = (sp.parent / spec.get("out", "out")).resolve(); out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    sc, cam, objects, anchors, rig_info, (W, H) = build(spec, sp.parent)
    if o.frames:
        a, _, b = o.frames.partition("-"); sc.frame_start, sc.frame_end = int(a), int(b or a)
    made = passes(sc, spec, out, anchors)
    if spec.get("export_glb"):
        g = (out / spec["export_glb"]).resolve()
        bpy.ops.object.select_all(action="DESELECT")
        for ob in objects.values():
            for c in [ob] + list(ob.children_recursive):
                if not c.name.startswith("MARKER "):
                    c.select_set(True)
        bpy.ops.export_scene.gltf(filepath=str(g), export_format="GLB", use_selection=True, export_animations=False, export_yup=True)
        made["glb"] = g.name
    sc.render.filepath = str(out / "beauty" / "frame_")
    n = 0
    if not o.no_render:
        if o.still is not None:
            sc.frame_set(o.still); sc.render.filepath = str(out / "beauty" / f"still_{o.still:04d}.png")
            bpy.ops.render.render(write_still=True); n = 1
        else:   # frames of an earlier, longer render would play on after this one: clear the sequences first
            for pat in ("beauty/frame_*.png", "depth/depth_*.exr", "mask_*/mask_*.png", "shadow/shadow_*.png", "emit/emit_*.png"):
                for f in out.glob(pat):
                    f.unlink()
            bpy.ops.render.render(animation=True); n = sc.frame_end - sc.frame_start + 1
    t1 = time.time()
    data = write_anchors(sc, cam, anchors, (sc.frame_start, sc.frame_end), out, W, H, float(spec.get("px_per_m", LIB["px_per_m"])), rig_info,
                         qa=bool(spec.get("markers")))
    data["passes"] = dict(made, beauty=f"beauty/still_{o.still:04d}.png" if o.still is not None else "beauty/frame_####.png")
    if o.still is not None:
        data["still"] = o.still   # a look-dev still: import_3d needs the frames rendered
    data["render"] = {"engine": sc.render.engine, "frames": n, "seconds": round(t1 - t0, 1), "blender": bpy.app.version_string}
    (out / "anchors.json").write_text(json.dumps(data), encoding="utf-8")
    (out / "scene_used.json").write_text(json.dumps(spec, indent=1), encoding="utf-8")
    log(json.dumps({"out": str(out), "frames": n, "seconds": round(t1 - t0, 1), "anchors": list(data["anchors"]), "passes": data["passes"]}))


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
