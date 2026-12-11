"""Motion DNA look (Blender): a four-view check of the scene and the geometry faults a render hides, so Claude looks
before it calls a 3D piece done (the Blender side of render_frame + check_layout in After Effects).

    import mdna_look; result = mdna_look.look(out_dir, objects=None, size=512)      # inside Blender (bridge or -b)
    blender -b scene.blend -P research/platforms/blender/mdna_look.py -- out_dir     # headless

look() renders front, side, top and the scene camera (or a 3/4 view) with EEVEE at low samples into out_dir and
returns {"views": {name: png}, "metrics": {...}, "issues": [plain-language lines]}. Nothing in the scene changes:
temporary cameras are removed and every render setting is restored, even on failure.

Metrics (the checks are ideas from open projects, rebuilt here: blender-use-mcp, MIT, four views + transform
metrics; VIGA, MIT, render -> compare -> fix loop; see docs/OPEN_SOURCE.md):
- unapplied_scale: mesh objects scaled non-uniformly or negatively (bevels, modifiers and normals go wrong);
- floating: objects whose lowest point sits above the lowest object of the scene by more than `gap` (m) and touch nothing;
- below_floor: objects that go under an "MDNA Floor" plane, if there is one;
- off_camera: objects whose bounds fall fully outside the scene camera's frame;
- tiny / huge: objects under 1 cm or over 100 m (a unit mistake);
- overlapping: pairs whose bounds coincide almost exactly (z-fighting duplicates).
Shot checks on the scene camera (idea from Jolteon's render oracle, MIT, rebuilt here; research/platforms/AGENT_3D_ENGINES.md):
- camera_inside: the camera sits inside an object's bounds or closer than its clip start (a wall cutting the frame);
- hero_hidden: the hero (named, or every character) is covered by another object: the share of its sample points
  hidden from the camera and the object that hides them;
- hero_fill: the hero's share of the frame (under 2 % lost, over 90 % or touching two edges cropped);
- exposure on the camera render: median luminance, % near black, % blown.
"""
import math
import pathlib
import sys

import bpy
from mathutils import Vector

VIEWS = {"front": (0, -1, 0), "side": (1, 0, 0), "top": (0, 0, 1)}


def _bounds(o):
    pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def _touch(a, b, gap):
    return all(a[0][i] - gap <= b[1][i] and b[0][i] - gap <= a[1][i] for i in range(3))


def metrics(objs, scene, gap=0.02):
    meshes = [o for o in objs if o.type in ("MESH", "CURVE", "FONT", "SURFACE", "META") and o.visible_get()]
    B = {o.name: _bounds(o) for o in meshes}
    m = {"objects": len(meshes), "unapplied_scale": [], "floating": [], "below_floor": [], "off_camera": [], "tiny": [],
         "huge": [], "overlapping": []}
    floor = scene.objects.get("MDNA Floor")
    solids = [o for o in meshes if o is not floor]
    ground = min((B[o.name][0].z for o in solids), default=0.0)
    if floor:
        ground = B[floor.name][1].z
    for o in solids:
        s = o.scale
        if min(s) < 0 or max(s) - min(s) > 1e-3:
            m["unapplied_scale"].append(o.name)
        lo, hi = B[o.name]
        size = max(hi - lo)
        if size < 0.01:
            m["tiny"].append(o.name)
        elif size > 100:
            m["huge"].append(o.name)
        if floor and lo.z < ground - gap:
            m["below_floor"].append(o.name)
        touching = any(_touch(B[o.name], B[p.name], gap) for p in meshes if p is not o and p is not o.parent and p.parent is not o)
        if lo.z > ground + gap and not touching and o.parent is None:
            m["floating"].append(o.name)
    for i, a in enumerate(solids):
        for b in solids[i + 1:]:
            da, db = B[a.name], B[b.name]
            if max((da[0] - db[0]).length, (da[1] - db[1]).length) < 1e-4 and max(da[1] - da[0]) > 0:
                m["overlapping"].append([a.name, b.name])
    cam = scene.camera
    if cam:
        from bpy_extras.object_utils import world_to_camera_view
        for o in solids:
            lo, hi = B[o.name]
            corners = [Vector((x, y, z)) for x in (lo.x, hi.x) for y in (lo.y, hi.y) for z in (lo.z, hi.z)]
            uv = [world_to_camera_view(scene, cam, c) for c in corners]
            if all(p.z <= 0 for p in uv):
                m["off_camera"].append(o.name)
            elif all(p.z > 0 for p in uv) and (max(p.x for p in uv) < 0 or min(p.x for p in uv) > 1 or
                                               max(p.y for p in uv) < 0 or min(p.y for p in uv) > 1):
                m["off_camera"].append(o.name)   # (corners behind the camera project mirrored: a big wall that crosses
                                                 # the camera plane is not judged from its corners)
    return m


def issues(m):
    say = {"unapplied_scale": "scaled non-uniformly or negatively (apply the scale: bevels and normals go wrong)",
           "floating": "float above the ground touching nothing", "below_floor": "go under the floor",
           "off_camera": "are outside the camera frame", "tiny": "are under 1 cm (a unit mistake?)",
           "huge": "are over 100 m (a unit mistake?)", "overlapping": "are exact duplicates in the same place (z-fighting)"}
    out = []
    for k, text in say.items():
        if m.get(k):
            names = [" + ".join(x) if isinstance(x, list) else x for x in m[k]]
            out.append(f"{len(names)} object(s) {text}: {', '.join(names[:8])}" + (" …" if len(names) > 8 else ""))
    return out


def shot_checks(scene, hero_names=None, gap=0.02):
    """Camera-side faults a still hides: camera inside geometry, the hero covered or badly framed."""
    from bpy_extras.object_utils import world_to_camera_view
    cam = scene.camera
    out = {"camera_inside": [], "hero_hidden": [], "hero_fill": {}}
    if not cam:
        return out
    meshes = [o for o in scene.objects if o.type in ("MESH", "CURVE", "FONT") and o.visible_get() and not o.name.startswith("MDNA look")]
    cpos = cam.matrix_world.translation
    near = cam.data.clip_start + 0.01
    for o in meshes:
        lo, hi = _bounds(o)
        if all(lo[i] - near <= cpos[i] <= hi[i] + near for i in range(3)):
            out["camera_inside"].append(o.name)
    roots = [scene.objects[n] for n in (hero_names or []) if n in scene.objects] or \
        [o for o in scene.objects if o.get("mdna_points") is not None]
    dg = bpy.context.evaluated_depsgraph_get()
    for h in roots:
        own = {h} | set(h.children_recursive)
        parts = [o for o in own if o in meshes] or [h]
        pts = []
        for o in parts:
            lo, hi = _bounds(o)
            c = (lo + hi) / 2
            pts += [c] + [c + (Vector((x, y, z)) - c) * 0.6 for x in (lo.x, hi.x) for y in (lo.y, hi.y) for z in (lo.z, hi.z)]
        hidden, by = 0, {}
        for p in pts:
            d = p - cpos; dist = d.length
            hit, loc, _n, _i, ob, _m = scene.ray_cast(dg, cpos, d.normalized(), distance=max(dist - 1e-3, 0))
            if hit and ob is not None and ob.original not in own and not ob.original.name.startswith("MDNA look"):
                hidden += 1; by[ob.original.name] = by.get(ob.original.name, 0) + 1
        share = hidden / max(len(pts), 1)
        if share > 0.25:
            out["hero_hidden"].append({"hero": h.name, "hidden": round(share, 2), "by": max(by, key=by.get)})
        uv = [world_to_camera_view(scene, cam, p) for p in pts if world_to_camera_view(scene, cam, p).z > 0]
        if uv:
            x0, x1 = max(0, min(u.x for u in uv)), min(1, max(u.x for u in uv))
            y0, y1 = max(0, min(u.y for u in uv)), min(1, max(u.y for u in uv))
            edges = sum((min(u.x for u in uv) < 0, max(u.x for u in uv) > 1, min(u.y for u in uv) < 0, max(u.y for u in uv) > 1))
            out["hero_fill"][h.name] = {"fill": round(max(0, x1 - x0) * max(0, y1 - y0), 3), "cut_edges": edges}
    return out


def exposure(png):
    """Median luminance, % near black and % blown of a rendered PNG (Rec. 709 luma on display values)."""
    img = bpy.data.images.load(str(png), check_existing=False)
    try:
        px = list(img.pixels); n = len(px) // 4
        step = max(1, n // 40000)
        Y = sorted(0.2126 * px[i * 4] + 0.7152 * px[i * 4 + 1] + 0.0722 * px[i * 4 + 2] for i in range(0, n, step))
    finally:
        bpy.data.images.remove(img)
    k = len(Y)
    return {"median": round(Y[k // 2], 3), "black_pct": round(100 * sum(y < 0.02 for y in Y) / k, 1),
            "blown_pct": round(100 * sum(y > 0.98 for y in Y) / k, 1)}


def shot_issues(sh, ex):
    out = []
    if sh.get("camera_inside"):
        out.append(f"the camera is inside or touching {', '.join(sh['camera_inside'][:5])}: it cuts the frame (move it out or hide those from the camera)")
    for h in sh.get("hero_hidden", []):
        out.append(f"{h['hero']} is {int(h['hidden'] * 100)} % hidden from the camera, mostly by {h['by']}")
    for name, f in sh.get("hero_fill", {}).items():
        if f["fill"] < 0.02:
            out.append(f"{name} fills only {f['fill'] * 100:.1f} % of the frame (lost in the shot)")
        elif f["fill"] > 0.9 or f["cut_edges"] >= 2:
            out.append(f"{name} is cropped (fills {f['fill'] * 100:.0f} %, cut on {f['cut_edges']} edges)")
    if ex:
        if ex["median"] < 0.06:
            out.append(f"the shot is very dark (median luminance {ex['median']})")
        if ex["blown_pct"] > 5:
            out.append(f"{ex['blown_pct']} % of the shot is blown to white")
        if ex["black_pct"] > 60:
            out.append(f"{ex['black_pct']} % of the shot is near black")
    return out


def _frame_cam(cam, direction, lo, hi, ortho):
    c = (lo + hi) / 2
    r = max((hi - lo).length / 2, 0.05)
    d = Vector(direction).normalized()
    cam.location = c + d * r * 4
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y" if abs(d.z) < 0.99 else "Z").to_euler()
    if ortho:
        cam.data.type = "ORTHO"; cam.data.ortho_scale = r * 2.3
    else:
        cam.data.lens = 50
        cam.location = c + d * r / math.tan(math.atan(18 / 50)) * 1.25
    cam.data.clip_end = r * 20 + 100


def look(out_dir, objects=None, size=512, gap=0.02, camera=True, hero=None):
    sc = bpy.context.scene
    out = pathlib.Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    objs = [sc.objects[n] for n in objects if n in sc.objects] if objects else list(sc.objects)
    m = metrics(objs, sc, gap)
    shot = shot_checks(sc, hero, gap) if (camera and sc.camera) else {}
    shown = [o for o in objs if o.type in ("MESH", "CURVE", "FONT", "SURFACE", "META") and o.visible_get()]
    r = sc.render
    keep = dict(engine=r.engine, x=r.resolution_x, y=r.resolution_y, pct=r.resolution_percentage, fp=r.filepath,
                cam=sc.camera, fmt=r.image_settings.file_format, transp=r.film_transparent)
    eevee_samples = getattr(sc.eevee, "taa_render_samples", None)
    tmp_cams, views = [], {}
    try:
        r.engine = "BLENDER_EEVEE" if bpy.app.version >= (5, 0, 0) else "BLENDER_EEVEE_NEXT"
        if eevee_samples is not None:
            sc.eevee.taa_render_samples = 8
        r.resolution_x = r.resolution_y = int(size); r.resolution_percentage = 100
        r.image_settings.file_format = "PNG"; r.film_transparent = False
        if shown:
            los, his = zip(*(_bounds(o) for o in shown))
            lo = Vector((min(v.x for v in los), min(v.y for v in los), min(v.z for v in los)))
            hi = Vector((max(v.x for v in his), max(v.y for v in his), max(v.z for v in his)))
        else:
            lo, hi = Vector((-1, -1, -1)), Vector((1, 1, 1))
        plan = [(k, d, True) for k, d in VIEWS.items()]
        if not (camera and keep["cam"]):
            plan.append(("three_quarter", (1, -1.2, 0.8), False))
        for name, d, ortho in plan:
            cd = bpy.data.cameras.new("MDNA look " + name)
            co = bpy.data.objects.new("MDNA look " + name, cd); sc.collection.objects.link(co); tmp_cams.append(co)
            _frame_cam(co, d, lo, hi, ortho)
            sc.camera = co; r.filepath = str(out / f"{name}.png")
            bpy.ops.render.render(write_still=True)
            views[name] = r.filepath
        if camera and keep["cam"]:
            sc.camera = keep["cam"]
            r.resolution_x, r.resolution_y = keep["x"], keep["y"]
            r.resolution_percentage = max(1, int(100 * size / max(keep["x"], keep["y"])))
            r.filepath = str(out / "camera.png")
            bpy.ops.render.render(write_still=True)
            views["camera"] = r.filepath
    finally:
        for co in tmp_cams:
            cd = co.data; bpy.data.objects.remove(co, do_unlink=True); bpy.data.cameras.remove(cd)
        r.engine = keep["engine"]; r.resolution_x, r.resolution_y = keep["x"], keep["y"]
        r.resolution_percentage = keep["pct"]; r.filepath = keep["fp"]; sc.camera = keep["cam"]
        r.image_settings.file_format = keep["fmt"]; r.film_transparent = keep["transp"]
        if eevee_samples is not None:
            sc.eevee.taa_render_samples = eevee_samples
    ex = exposure(views["camera"]) if views.get("camera") else None
    if shot or ex:
        m["shot"] = dict(shot, exposure=ex)
    return {"views": views, "metrics": m, "issues": issues(m) + shot_issues(shot, ex)}


if __name__ == "__main__":
    import json
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    print("MDNALOOK " + json.dumps(look(a[0] if a else "look_out")))
