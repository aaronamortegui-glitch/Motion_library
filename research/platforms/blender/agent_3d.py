"""The Agent in 3D, built from its character file (library/characters/the-agent/character.json), never modelled apart.

Proportions come from the pixel style's parts (sprite pixels, ground at y = 83), colours from its palette, the face from
its emotions (eyes, eyes_R, mirror_R, mouth), so the 3D robot is the same character as the sheet and the pixel rig:
one cream capsule (dome head and body, one seam at chest height), a CRT screen on the upper front (dark green glass in a
lighter cream bezel), two green pixel eyes, a red dome light in a cream collar, a thin antenna leaning right with a round
tip, vent slots on the right side of the head and lower body, jointed arms on round shoulder joints with three-finger
claw hands, no legs: a round pedestal on dark wheels. Never a face on the plastic, legs, a second antenna, another
screen colour, a metallic finish or a logo.

    from agent_3d import build_agent
    root, points = build_agent(sc, name, height_m, material_fn, emotion="neutral", pose="tray", light="steady")

The root is an empty at the centre of the ground under the robot (its pedestal stands on z = 0); its children are named
"<name> <part>". `points` maps part names to points in the root's own space (metres), for anchors: dome_light,
antenna_tip, screen, eye_L, eye_R, seam, vents_head, vents_body, shoulder_L/R, claw_L/R, pedestal.
"""
import json
import math
import pathlib

import bmesh
import bpy
from mathutils import Matrix, Vector

ROOT = pathlib.Path(__file__).resolve().parents[3]
CHAR = ROOT / "library" / "characters" / "the-agent" / "character.json"
DEPTH = 0.82   # front-to-back over side-to-side: the capsule is a little flatter than round (robot_turnaround)


def _mesh(name, verts, faces, sc, parent, smooth=True):
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update()
    o = bpy.data.objects.new(name, me); sc.collection.objects.link(o); o.parent = parent
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    return o


def _lathe(name, prof, sc, parent, seg=96, depth=DEPTH, cap_top=True, cap_bottom=True):
    """A body of revolution from (radius, z) pairs, bottom to top; Y squashed by `depth`."""
    V, F = [], []
    for r, z in prof:
        for i in range(seg):
            a = 2 * math.pi * i / seg
            V.append((r * math.cos(a), depth * r * math.sin(a), z))
    for k in range(len(prof) - 1):
        for i in range(seg):
            j = (i + 1) % seg
            F.append((k * seg + i, k * seg + j, (k + 1) * seg + j, (k + 1) * seg + i))
    if cap_bottom:
        V.append((0, 0, prof[0][1])); c = len(V) - 1
        F += [(c, (i + 1) % seg, i) for i in range(seg)]
    if cap_top:
        V.append((0, 0, prof[-1][1])); c = len(V) - 1
        b = (len(prof) - 1) * seg
        F += [(c, b + i, b + (i + 1) % seg) for i in range(seg)]
    return _mesh(name, V, F, sc, parent)


def _rrect(w, h, r, n=8):
    """A rounded rectangle in the XZ plane, centred, counter-clockwise seen from the front (-Y)."""
    r = min(r, w / 2, h / 2); pts = []
    for cx, cz, a0 in ((w / 2 - r, -h / 2 + r, -90), (w / 2 - r, h / 2 - r, 0), (-w / 2 + r, h / 2 - r, 90), (-w / 2 + r, -h / 2 + r, 180)):
        for k in range(n + 1):
            a = math.radians(a0 + 90 * k / n)
            pts.append((cx + r * math.cos(a), cz + r * math.sin(a)))
    return pts


def _prism(name, w, h, r, y_front, depth, sc, parent, loc_z, bevel=0.0):
    """A rounded-rectangle slab facing the camera: front face at y_front, `depth` deep (toward +Y)."""
    pts = _rrect(w, h, r); n = len(pts)
    V = [(x, 0.0, z) for x, z in pts] + [(x, depth, z) for x, z in pts]
    # outward normals: the front cap faces -Y (the rounded rectangle runs counter-clockwise seen from the front)
    F = [tuple(range(n)), tuple(range(n, 2 * n))[::-1]] + [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
    o = _mesh(name, V, F, sc, parent, smooth=False)
    o.location = (0, y_front, loc_z)
    if bevel:
        m = o.modifiers.new("Bevel", "BEVEL"); m.width = bevel; m.segments = 4
        m.limit_method = "ANGLE"; m.angle_limit = math.radians(30); m.harden_normals = True
        for p in o.data.polygons:
            p.use_smooth = True
    return o


def _cyl(name, p0, p1, r, sc, parent, seg=32, round_ends=True):
    """A cylinder from p0 to p1 (radius r), round ends (a capsule) unless round_ends is False (a disc, a collar)."""
    p0, p1 = Vector(p0), Vector(p1); d = p1 - p0
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=d.length)
    for end in ((-d.length / 2, d.length / 2) if round_ends else ()):
        s = bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=r)
        bmesh.ops.translate(bm, verts=s["verts"], vec=(0, 0, end))
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); sc.collection.objects.link(o); o.parent = parent
    o.matrix_world = Matrix.Translation((p0 + p1) / 2) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4()
    for p in me.polygons:
        p.use_smooth = True
    if not round_ends:   # soft edges on a disc
        m = o.modifiers.new("Bevel", "BEVEL"); m.width = min(r, d.length) * 0.15; m.segments = 3
        m.limit_method = "ANGLE"; m.angle_limit = math.radians(30); m.harden_normals = True
    return o


def _sphere(name, c, r, sc, parent, seg=48):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=r)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); sc.collection.objects.link(o); o.parent = parent; o.location = c
    for p in me.polygons:
        p.use_smooth = True
    return o


def _pixels(name, rows, cx, cy, X, Z, u, y, sc, parent, mirror=False):
    """Lit pixels of an emotion grid ("#" = on) as small blocks on the glass, one sprite pixel each, stamped where the
    pixel rig stamps them (research/video_prompts/runtime/pixel_rig.js: x0 = round(cx - w/2), y0 = round(cy - h/2))."""
    V, F = [], []
    h, w = len(rows), max(len(r) for r in rows)
    x0, y0 = math.floor(cx - w / 2 + 0.5), math.floor(cy - h / 2 + 0.5)
    for ri, row in enumerate(rows):
        for ci, ch in enumerate(row):
            if ch != "#":
                continue
            c = (w - 1 - ci) if mirror else ci
            x, z = X(x0 + c + 0.5), Z(y0 + ri + 0.5)
            s, d = 0.46 * u, 0.25 * u
            b = len(V)
            V += [(x - s, y - d, z - s), (x + s, y - d, z - s), (x + s, y - d, z + s), (x - s, y - d, z + s),
                  (x - s, y, z - s), (x + s, y, z - s), (x + s, y, z + s), (x - s, y, z + s)]
            F += [(b, b + 1, b + 2, b + 3), (b + 4, b + 7, b + 6, b + 5), (b, b + 4, b + 5, b + 1),
                  (b + 1, b + 5, b + 6, b + 2), (b + 2, b + 6, b + 7, b + 3), (b + 3, b + 7, b + 4, b)]
    return _mesh(name, V, F, sc, parent, smooth=False) if V else None


# Rigid groups for rigged motion (BoneDry, research/platforms/AGENT_3D_ENGINES.md): the parts that move as one piece.
# The head and the body are one capsule (character.json), so they turn together on the pedestal.
RIGID_GROUPS = {"base": ["Pedestal", "Pedestal seam", "Wheels"],
                "body": ["Body", "Seam", "Vents body", "Vents head", "Bezel", "Glass", "Screen", "Eye L", "Eye R", "Collar", "Dome light"],
                "antenna": ["Antenna", "Antenna tip"]}
for _s in "LR":
    RIGID_GROUPS["upper_" + _s] = [f"Shoulder {_s}", f"Upper arm {_s}", f"Elbow {_s}"]
    RIGID_GROUPS["lower_" + _s] = [f"Forearm {_s}", f"Wrist {_s}"] + [f"Claw {_s}{k}{h}" for k in range(3) for h in "ab"]


def build_agent(sc, name, height, material_fn, emotion="neutral", pose="tray", light=None):
    C = json.loads(CHAR.read_text(encoding="utf-8"))
    pal = {k: v["hex"] for k, v in C["palette"].items()}
    parts = {p["id"]: p for p in C["styles"]["pixel"]["parts"]}
    arms = C["styles"]["pixel"]["arms"]; scr = C["styles"]["pixel"]["screen"]
    if emotion not in C["emotions"]:
        raise ValueError(f"emotion {emotion}: one of {', '.join(C['emotions'])}")
    if pose not in ("tray", "down"):
        raise ValueError(f"pose {pose}: tray or down")
    emo = C["emotions"][emotion]
    light = light or emo.get("light", "steady")   # the emotion's own light (sad: off) unless the scene says otherwise
    G = C["styles"]["pixel"]["sprite"]["ground_y"]; CX = C["styles"]["pixel"]["sprite"]["center_x"]
    ant, tip = parts["antenna"], parts["antenna_tip"]
    top = G - (tip["cy"] - tip["rx"])                      # sprite height, ground to the antenna tip
    u = height / top                                       # metres per sprite pixel
    X = lambda x: (x - CX) * u                             # noqa: E731
    Z = lambda y: (G - y) * u                              # noqa: E731

    def M(key, **kw):   # a material from library/3d.json in a palette colour
        return material_fn(dict(kw, color=pal[key]) if "preset" in kw else dict(preset="soft_plastic", color=pal[key], **kw), f"{name} {key}")
    plastic, plastic_lo, deep = M("cream"), M("cream_lo"), M("cream_deep", roughness=0.6)
    root = bpy.data.objects.new(name, None); sc.collection.objects.link(root)
    pts = {}

    def put(o, mat):
        o.data.materials.append(mat); return o

    # body: one capsule (r_top = a dome, r_bottom = a rounded foot), one seam at chest height
    b = parts["body"]; R = b["w"] / 2 * u; rt, rb = b["r_top"] * u, b["r_bottom"] * u
    z0, z1 = Z(b["y"] + b["h"]), Z(b["y"])
    prof = []
    for k in range(13):   # foot corner
        a = math.radians(-90 + 90 * k / 12); prof.append((R - rb + rb * math.cos(a), z0 + rb + rb * math.sin(a)))
    for k in range(1, 7):
        prof.append((R, z0 + rb + (z1 - rt - z0 - rb) * k / 6))
    for k in range(1, 25):   # dome
        a = math.radians(90 * k / 24); prof.append((R - rt + rt * math.cos(a), z1 - rt + rt * math.sin(a)))
    put(_lathe(f"{name} Body", prof[:-1] + [(0.0005, z1)], sc, root, cap_top=False), plastic)
    zs = Z(parts["seam"]["y"])
    so = _lathe(f"{name} Seam", [(R + 0.06 * u, zs - 0.35 * u), (R + 0.06 * u, zs + 0.35 * u)], sc, root, cap_top=False, cap_bottom=False)
    put(so, deep); pts["seam"] = (0, -DEPTH * R, zs)

    def r_at(z):   # body radius at height z (side to side)
        if z > z1 - rt:
            return math.sqrt(max(rt * rt - (z - (z1 - rt)) ** 2, 0)) + R - rt
        if z < z0 + rb:
            return R - rb + math.sqrt(max(rb * rb - (z0 + rb - z) ** 2, 0))
        return R

    # vents: horizontal slots on the right side of the head and of the lower body, flush on the curved surface
    def vents(part, label, half_deg):
        p = parts[part]; V, F = [], []
        for k in range(p["n"]):
            zc = Z(p["y"] + k * p["gap"]); hh = 0.42 * u
            for zz in (zc - hh, zc + hh):
                for i in range(17):
                    a = math.radians(-half_deg + 2 * half_deg * i / 16)
                    r = r_at(zz) + 0.05 * u
                    V.append((r * math.cos(a), DEPTH * r * math.sin(a), zz))
            b0 = len(V) - 34
            F += [(b0 + i, b0 + i + 1, b0 + 17 + i + 1, b0 + 17 + i) for i in range(16)]
        put(_mesh(f"{name} {label}", V, F, sc, root), deep)
        zmid = Z(p["y"] + (p["n"] - 1) * p["gap"] / 2)
        pts[label.lower().replace(" ", "_")] = (r_at(zmid), 0, zmid)
    vents("vents_head", "Vents head", 24)
    vents("vents_body", "Vents body", 26)

    # the CRT screen on the upper front: a lighter cream bezel with rounded corners around dark green glass
    bz, gl = parts["bezel"], parts["glass"]
    front = -DEPTH * R - 3.0 * u   # a CRT box that stands out of the face (robot_turnaround), its back inside the capsule
    put(_prism(f"{name} Bezel", bz["w"] * u, bz["h"] * u, bz["r"] * u, front, 11 * u, sc, root, Z(bz["y"] + bz["h"] / 2), bevel=0.8 * u),
        M("bezel", roughness=0.45))
    gz = Z(gl["y"] + gl["h"] / 2); gw, gh = gl["w"] * u, gl["h"] * u
    g = _prism(f"{name} Screen", gw, gh, gl["r"] * u, front - 0.35 * u, 1.0 * u, sc, root, gz, bevel=0.3 * u)
    put(g, material_fn({"preset": "crt", "color": pal["glass"], "glow": pal["glow"], "half_extent": [gw / 2, 0.5 * u, gh / 2],
                        "scanlines": math.pi / (20 * u)}, f"{name} glass"))
    gy = front - 0.35 * u
    eyes = M("eye", preset="pixel_glow", emission_color=pal["eye"])
    eL, eR = scr["eyes"]["L"], scr["eyes"]["R"]
    rowsL = emo["eyes"]; rowsR = emo.get("eyes_R") or rowsL
    lx, ly = (emo.get("look") or [0, 0])   # where the eyes look (thinking: up and to the side)
    for side, (ex, ey), rows, mir in (("L", eL, rowsL, False), ("R", eR, rowsR, bool(emo.get("mirror_R")))):
        o = _pixels(f"{name} Eye {side}", rows, ex + round(lx), ey + round(ly), X, Z, u, gy, sc, root, mirror=mir)
        if o:
            put(o, eyes)
        pts[f"eye_{side}"] = (X(ex), gy, Z(ey))
    if isinstance(emo.get("mouth"), list):   # only the emotions that have one
        o = _pixels(f"{name} Mouth", emo["mouth"], scr["mouth"][0] + round(lx), scr["mouth"][1] + 1 + round(ly), X, Z, u, gy, sc, root)
        if o:
            put(o, eyes)
    sheet = _prism(f"{name} Glass", gw - 0.6 * u, gh - 0.6 * u, gl["r"] * u, gy - 0.55 * u, 0.05 * u, sc, root, gz)
    put(sheet, material_fn("screen_glass", f"{name} glass sheet")); sheet.visible_shadow = False
    sheet["mdna_no_occlude"] = True   # see-through: a label on the screen behind it stays visible
    pts["screen"] = (-gw / 2 + 1.5 * u, gy, gz)   # on the glass by its left edge: a dot between the eyes would read as a nose

    # top: a small red dome light in a cream collar, and one thin antenna leaning right with a round tip
    co, li = parts["collar"], parts["light"]
    put(_cyl(f"{name} Collar", (0, 0, Z(co["y"] + co["h"]) - 1.0 * u), (0, 0, Z(co["y"])), co["w"] / 2 * u, sc, root, round_ends=False), plastic_lo)
    lz = Z(li["cy"]) - li["ry"] * u * 0.15
    put(_sphere(f"{name} Dome light", (0, 0, lz), li["rx"] * u, sc, root),
        material_fn({"preset": "gloss", "color": pal["red"], "emission_color": pal["red"],
                     "emission": {"off": 0.0, "steady": 0.35, "pulse": 0.35, "flash": 0.8}.get(light, 0.35)}, f"{name} red"))
    pts["dome_light"] = (0, 0, lz + li["rx"] * u)
    a0, a1 = (X(ant["x0"]), 2 * u, Z(ant["y0"]) - 1.0 * u), (X(ant["x1"]), 2 * u, Z(ant["y1"]))
    put(_cyl(f"{name} Antenna", a0, a1, ant["width"] / 2 * u * 0.9, sc, root, seg=24), plastic_lo)
    put(_sphere(f"{name} Antenna tip", a1, tip["rx"] * u, sc, root, seg=32), plastic)
    pts["antenna_tip"] = (a1[0], a1[1], a1[2] + tip["rx"] * u)

    # arms: round shoulder joints, two segments, three-finger claw hands
    jr, up, fo, aw = arms["joint_r"] * u, arms["upper"] * u, arms["fore"] * u, arms["width"] / 2 * u * 1.2
    for side, sx in (("L", -1), ("R", 1)):
        shx, shz = X(arms["shoulders"][side][0]), Z(arms["shoulders"][side][1])
        rs = r_at(shz); sh = Vector((sx * (rs + 0.5 * u), 0, shz))
        put(_cyl(f"{name} Shoulder {side}", sh - Vector((sx * 0.6 * u, 0, 0)), sh + Vector((sx * 0.9 * u, 0, 0)), jr, sc, root, seg=40, round_ends=False), plastic_lo)
        start = sh + Vector((sx * 1.6 * u, 0, 0))
        if pose == "down":
            elbow = start + Vector((sx * 0.15, -0.1, -1)).normalized() * up
            hand = elbow + Vector((sx * 0.1, -0.55, -0.8)).normalized() * fo
        else:   # "tray": forearms forward, ready to hold something
            elbow = start + Vector((sx * 0.12, -0.18, -1)).normalized() * up
            hand = elbow + Vector((-sx * 0.12, -1, 0.05)).normalized() * fo
        put(_cyl(f"{name} Upper arm {side}", start, elbow, aw, sc, root), plastic)
        put(_sphere(f"{name} Elbow {side}", elbow, aw * 1.25, sc, root, seg=32), plastic_lo)
        put(_cyl(f"{name} Forearm {side}", elbow, hand, aw * 0.9, sc, root), plastic)
        put(_sphere(f"{name} Wrist {side}", hand, aw * 1.05, sc, root, seg=32), plastic_lo)
        ax = (hand - elbow).normalized(); side_v = ax.cross(Vector((0, 0, 1))).normalized(); up_v = side_v.cross(ax).normalized()
        tips = []
        for k in range(3):   # three fingers around the wrist, splayed like a claw, curling in at the tips
            a = math.radians(90 + 120 * k)
            rad = (side_v * math.cos(a) + up_v * math.sin(a))
            f0 = hand + rad * aw * 0.7
            f1 = f0 + (ax * 0.85 + rad * 0.45).normalized() * 3.0 * u
            f2 = f1 + (ax * 0.8 - rad * 0.5).normalized() * 2.0 * u
            put(_cyl(f"{name} Claw {side}{k}a", f0, f1, 0.6 * u, sc, root, seg=16), plastic_lo)
            put(_cyl(f"{name} Claw {side}{k}b", f1, f2, 0.55 * u, sc, root, seg=16), plastic_lo)
            tips.append(f2)
        pts[f"shoulder_{side}"] = tuple(sh + Vector((sx * 0.9 * u, 0, 0)))
        pts[f"claw_{side}"] = tuple(sum(tips, Vector()) / 3)

    # no legs: a round pedestal (a seam around it) on dark wheels
    bs, wh = parts["base"], parts["wheels"]
    pr, pz0, pz1, pc = bs["w"] / 2 * u, Z(wh["y"]) - 0.4 * u, Z(bs["y"]), bs["r"] * u   # it rides on the wheels
    prof = [(pr - 1.2 * u, pz0)]
    for k in range(7):
        a = math.radians(-90 + 90 * k / 6); prof.append((pr - 1.2 * u + 1.2 * u * math.cos(a), pz0 + 1.2 * u + 1.2 * u * math.sin(a)))
    for k in range(13):
        a = math.radians(90 * k / 12); prof.append((pr - pc + pc * math.cos(a), pz1 - pc + pc * math.sin(a)))
    put(_lathe(f"{name} Pedestal", prof[1:], sc, root), plastic)
    bsz = Z(parts["base_seam"]["cy"])
    put(_lathe(f"{name} Pedestal seam", [(pr + 0.05 * u, bsz - 0.3 * u), (pr + 0.05 * u, bsz + 0.3 * u)], sc, root, cap_top=False, cap_bottom=False), deep)
    wr = wh["w"] / 2 * u
    put(_lathe(f"{name} Wheels", [(wr - 1.0 * u, 0.0), (wr, 1.0 * u), (wr, Z(wh["y"]) - 0.8 * u), (wr - 0.8 * u, Z(wh["y"]))], sc, root),
        material_fn({"preset": "matte", "color": pal["outline"], "roughness": 0.75, "specular": 0.3}, f"{name} wheels"))
    pts["pedestal"] = (0, -DEPTH * pr, (pz0 + pz1) / 2)
    root["mdna_points"] = {k: [float(c) for c in v] for k, v in pts.items()}
    # the meshes each point sits on: QA measures a per-part bounding-box anchor (MotionMaxxing's way) against ours
    parts_of = {"seam": ["Seam"], "vents_head": ["Vents head"], "vents_body": ["Vents body"], "eye_L": ["Eye L"], "eye_R": ["Eye R"],
                "screen": ["Screen"], "dome_light": ["Dome light"], "antenna_tip": ["Antenna tip"], "pedestal": ["Pedestal"]}
    for side in ("L", "R"):
        parts_of[f"shoulder_{side}"] = [f"Shoulder {side}"]
        parts_of[f"claw_{side}"] = [f"Claw {side}{k}{h}" for k in range(3) for h in "ab"]
    root["mdna_point_parts"] = {k: [f"{name} {p}" for p in v] for k, v in parts_of.items() if k in pts}
    return root, pts
