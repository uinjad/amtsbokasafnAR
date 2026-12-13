"""Export one collection of the opened .blend as a Draco-compressed GLB.

Usage:
    blender -b <file.blend> --factory-startup --python-exit-code 1 -P export_glb.py \
        -- --collection Export --out <model.glb>
"""

import argparse
import json
import struct
import sys
from pathlib import Path

import bpy

DRACO_EXTENSION = "KHR_draco_mesh_compression"


def glb_json(path):
    """Return the JSON chunk of a GLB file."""
    data = path.read_bytes()
    length = struct.unpack_from("<I", data, 12)[0]
    return json.loads(data[20:20 + length])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--collection", default="Export")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    out = args.out.resolve()

    collection = bpy.data.collections.get(args.collection)
    if collection is None or not collection.all_objects:
        print(f"ERROR collection '{args.collection}' is missing or empty")
        sys.exit(1)

    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(out),
        export_format="GLB",
        collection=args.collection,
        export_apply=True,
        export_yup=True,
        export_draco_mesh_compression_enable=True,
    )

    # The exporter skips compression silently if the Draco library is missing.
    if DRACO_EXTENSION not in glb_json(out).get("extensionsUsed", []):
        print("ERROR exported file is not Draco-compressed")
        sys.exit(1)
    print(f"EXPORTED {out}")


main()
