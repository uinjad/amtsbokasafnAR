"""Check the Export collection of the opened .blend and its GLB against the budget.

Usage:
    blender -b <file.blend> --factory-startup --python-exit-code 1 -P check_budget.py \
        -- --kind building|stand --glb <model.glb>

Exit code 0 means within budget, 1 means over budget.
The limits mirror the budget table in Docs/Technical/ModelPipeline.md.
"""

import argparse
import sys
from pathlib import Path

import bpy

MB = 1024 * 1024

BUDGETS = {
    "building": {"triangles": 100_000, "glb_bytes": 5 * MB, "materials": 8, "texture_px": 2048},
    "stand": {"triangles": 10_000, "glb_bytes": 1 * MB, "materials": 8, "texture_px": 2048},
}

LABELS = {
    "triangles": "triangles",
    "glb_bytes": "glb size, bytes",
    "materials": "materials",
    "texture_px": "largest texture, px",
}


def node_tree_images(tree, seen):
    if tree is None or tree in seen:
        return
    seen.add(tree)
    for node in tree.nodes:
        if getattr(node, "image", None) is not None:
            yield node.image
        if node.type == "GROUP":
            yield from node_tree_images(node.node_tree, seen)


def measure(collection_name, glb):
    collection = bpy.data.collections[collection_name]
    depsgraph = bpy.context.evaluated_depsgraph_get()
    triangles = 0
    materials = set()
    for obj in collection.all_objects:
        if obj.type not in {"MESH", "CURVE", "SURFACE", "FONT", "META"}:
            continue
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        mesh.calc_loop_triangles()
        triangles += len(mesh.loop_triangles)
        evaluated.to_mesh_clear()
        materials.update(slot.material for slot in obj.material_slots if slot.material)

    seen = set()
    sizes = [
        max(image.size)
        for mat in materials
        for image in node_tree_images(mat.node_tree, seen)
    ]
    return {
        "triangles": triangles,
        "glb_bytes": glb.stat().st_size,
        "materials": len(materials),
        "texture_px": max(sizes, default=0),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--kind", choices=sorted(BUDGETS), required=True)
    parser.add_argument("--collection", default="Export")
    parser.add_argument("--glb", required=True, type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])

    values = measure(args.collection, args.glb)
    limits = BUDGETS[args.kind]
    exceeded = [key for key in limits if values[key] > limits[key]]

    print(f"BUDGET ({args.kind})")
    for key, limit in limits.items():
        status = "OVER" if key in exceeded else "ok"
        print(f"BUDGET   {LABELS[key]:<22} {values[key]:>9} / {limit:<9} {status}")
    print(f"BUDGET   glb size: {values['glb_bytes'] / 1024:.1f} KB")

    if exceeded:
        print("ERROR over budget: " + ", ".join(LABELS[key] for key in exceeded))
        sys.exit(1)


main()
