"""Exports The Agent as rigid parts for a rigging engine (BoneDry): one GLB node per group of agent_3d.RIGID_GROUPS,
each mesh in its rest position (no transforms), plus the joint pivots measured on the built model.

    blender -b --factory-startup -P research/platforms/blender/agent_parts.py -- OUT_DIR [--height 2.2]

Writes OUT_DIR/agent_parts.glb and OUT_DIR/agent_parts.json ({"height", "groups": {g: {lo, hi}}, "pivots": {...}}).
tools/bonedry.py runs this and writes the matching rig header (agent_rig.bd). Coordinates: Blender, metres, Z up,
The Agent standing on z = 0 and facing -Y (the screen side).
"""
import json
import pathlib
import sys

import bpy
from mathutils import Vector

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mdna_3d  # noqa: E402
from agent_3d import RIGID_GROUPS  # noqa: E402


def world_points(o):
    return [o.matrix_world @ v.co for v in o.data.vertices]


def main(argv):
    out = pathlib.Path(argv[0]).resolve(); out.mkdir(parents=True, exist_ok=True)
    height = float(argv[argv.index("--height") + 1]) if "--height" in argv else 2.2
    spec = {"out": str(out / "_build"), "res": [64, 64], "frames": [1, 1], "camera": {"target": [0, 0, 1], "distance": 6},
            "objects": [{"name": "Agent", "type": "character", "character": "the-agent", "size": height}]}
    mdna_3d.build(spec, out)
    ob = lambda n: bpy.data.objects["Agent " + n]
    info, made = {}, []
    for g, names in RIGID_GROUPS.items():
        pts = [p for n in names for p in world_points(ob(n))]
        info[g] = {"lo": [round(min(p[i] for p in pts), 4) for i in range(3)], "hi": [round(max(p[i] for p in pts), 4) for i in range(3)]}
        copies = []
        for n in names:
            o = ob(n); c = o.copy(); c.data = o.data.copy(); bpy.context.scene.collection.objects.link(c)
            c.parent = None; c.matrix_world = o.matrix_world.copy(); copies.append(c)
        bpy.ops.object.select_all(action="DESELECT")
        for c in copies:
            c.select_set(True)
        bpy.context.view_layer.objects.active = copies[0]
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        bpy.ops.object.join()
        j = bpy.context.view_layer.objects.active; j.name = g; j.data.name = g; made.append(j)
    # pivots: the pedestal top (yaw), the antenna's root (its lowest point), the shoulder and elbow joint balls
    ant = min(world_points(ob("Antenna")), key=lambda p: p.z)
    piv = {"yaw": [0.0, 0.0, info["base"]["hi"][2] - 0.02], "antenna": list(ant)}
    for s in "LR":
        piv["shoulder_" + s] = list(ob(f"Shoulder {s}").matrix_world.translation)
        piv["elbow_" + s] = list(ob(f"Elbow {s}").matrix_world.translation)
    piv = {k: [round(float(c), 4) for c in v] for k, v in piv.items()}
    bpy.ops.object.select_all(action="DESELECT")
    for j in made:
        j.select_set(True)
    bpy.ops.export_scene.gltf(filepath=str(out / "agent_parts.glb"), export_format="GLB", use_selection=True, export_yup=True, export_apply=True)
    (out / "agent_parts.json").write_text(json.dumps({"height": height, "groups": info, "pivots": piv}, indent=1), encoding="utf-8")
    print("MDNAPARTS " + json.dumps({"glb": str(out / "agent_parts.glb"), "pivots": piv}))


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
