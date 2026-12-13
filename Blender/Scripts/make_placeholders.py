"""Generate placeholder .blend files: a house and a museum stand with a plaque.

Usage:
    blender -b --factory-startup --python-exit-code 1 -P make_placeholders.py [-- --force]

Existing files are never overwritten by default. --force regenerates only files
that carry the generator marker; any other .blend is left alone and reported.
"""

import argparse
import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

BLENDER_DIR = Path(__file__).resolve().parents[1]
HOUSE_BLEND = BLENDER_DIR / "Buildings" / "placeholder.blend"
STAND_BLEND = BLENDER_DIR / "Kit" / "Stand.blend"

EXPORT_COLLECTION = "Export"
MARKER = "liblib_generated"

# House, metres. The facade looks towards -Y, the base centre is the origin.
HOUSE_WIDTH = 8.0
HOUSE_DEPTH = 6.0
WALL_HEIGHT = 5.0
ROOF_RISE = 2.5
ROOF_OVERHANG = 0.3
ROOF_THICKNESS = 0.15

# Stand, metres.
STAND_SIZE = 0.6
STAND_HEIGHT = 0.9
PLAQUE_WIDTH = 0.45
PLAQUE_HEIGHT = 0.26
PLAQUE_THICKNESS = 0.02
PLAQUE_TILT = math.radians(30)  # top edge leans back, away from the viewer
PLAQUE_CENTER = Vector((0.0, -0.374, 0.7))
PLAQUE_TEXT = "[DRÖG]\nHeimilisfang\nÁrtal"

BOX_FACES = [
    (0, 3, 2, 1),
    (4, 5, 6, 7),
    (0, 1, 5, 4),
    (1, 2, 6, 5),
    (2, 3, 7, 6),
    (3, 0, 4, 7),
]


def material(name, color):
    mat = bpy.data.materials.new(name)
    rgba = (*color, 1.0)
    mat.diffuse_color = rgba
    shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = rgba
    shader.inputs["Roughness"].default_value = 0.8
    return mat


def add_object(name, vertices, faces, mat):
    """Create a mesh object with identity transforms (vertices in world space)."""
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(v) for v in vertices], [], faces)
    mesh.materials.append(mat)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.data.collections[EXPORT_COLLECTION].objects.link(obj)
    return obj


def box(name, x0, x1, y0, y1, z0, z1, mat):
    vertices = [
        (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
        (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),
    ]
    return add_object(name, vertices, BOX_FACES, mat)


def build_house():
    walls = material("Walls", (0.55, 0.16, 0.10))
    roof = material("Roof", (0.05, 0.07, 0.09))
    trim = material("Trim", (0.80, 0.78, 0.72))

    hx, hy = HOUSE_WIDTH / 2, HOUSE_DEPTH / 2
    ridge = WALL_HEIGHT + ROOF_RISE
    box("Walls", -hx, hx, -hy, hy, 0.0, WALL_HEIGHT, walls)

    # Gable prism between the wall tops and the roof slabs.
    add_object(
        "Gables",
        [
            (-hx, -hy, WALL_HEIGHT), (-hx, hy, WALL_HEIGHT), (-hx, 0.0, ridge),
            (hx, -hy, WALL_HEIGHT), (hx, hy, WALL_HEIGHT), (hx, 0.0, ridge),
        ],
        [(0, 2, 1), (3, 4, 5), (0, 3, 5, 2), (1, 2, 5, 4), (0, 1, 4, 3)],
        walls,
    )

    slope = ROOF_RISE / hy
    eave_y = hy + ROOF_OVERHANG
    eave_z = WALL_HEIGHT - ROOF_OVERHANG * slope
    rx = hx + ROOF_OVERHANG
    t = ROOF_THICKNESS
    for name, side in (("Roof_Front", -1.0), ("Roof_Back", 1.0)):
        eave = (side * eave_y, eave_z)
        top = (0.0, ridge)
        # Order the two YZ edges so that face normals point outwards.
        low_y, high_y = (eave, top) if side < 0 else (top, eave)
        vertices = [
            (-rx, low_y[0], low_y[1]), (rx, low_y[0], low_y[1]),
            (rx, high_y[0], high_y[1]), (-rx, high_y[0], high_y[1]),
            (-rx, low_y[0], low_y[1] + t), (rx, low_y[0], low_y[1] + t),
            (rx, high_y[0], high_y[1] + t), (-rx, high_y[0], high_y[1] + t),
        ]
        add_object(name, vertices, BOX_FACES, roof)

    box("Chimney", 1.7, 2.3, 0.5, 1.1, 6.3, 8.1, trim)

    # Door and windows make the facade direction (-Y) obvious.
    box("Door", -0.55, 0.55, -hy - 0.05, -hy, 0.0, 2.2, trim)
    box("Window_Left", -3.0, -1.8, -hy - 0.05, -hy, 1.2, 2.6, trim)
    box("Window_Right", 1.8, 3.0, -hy - 0.05, -hy, 1.2, 2.6, trim)


def plaque_axes():
    """Right, up and outward normal of the tilted plaque."""
    s, c = math.sin(PLAQUE_TILT), math.cos(PLAQUE_TILT)
    return Vector((1.0, 0.0, 0.0)), Vector((0.0, s, c)), Vector((0.0, -c, s))


def build_plaque_text(mat):
    """Text baked to a mesh so that the object keeps identity transforms."""
    curve = bpy.data.curves.new("Plaque_Text_Source", "FONT")
    curve.body = PLAQUE_TEXT
    curve.size = 0.055
    curve.align_x = "CENTER"
    curve.align_y = "CENTER"
    curve.resolution_u = 2
    source = bpy.data.objects.new("Plaque_Text_Source", curve)
    bpy.context.scene.collection.objects.link(source)

    depsgraph = bpy.context.evaluated_depsgraph_get()
    mesh = bpy.data.meshes.new_from_object(source.evaluated_get(depsgraph))
    bpy.data.objects.remove(source)
    bpy.data.curves.remove(curve)

    right, up, normal = plaque_axes()
    origin = PLAQUE_CENTER + normal * (PLAQUE_THICKNESS / 2 + 0.002)
    matrix = Matrix((right, up, normal)).transposed().to_4x4()
    matrix.translation = origin
    mesh.transform(matrix)
    mesh.name = "Plaque_Text"
    mesh.materials.clear()
    mesh.materials.append(mat)

    obj = bpy.data.objects.new("Plaque_Text", mesh)
    bpy.data.collections[EXPORT_COLLECTION].objects.link(obj)


def build_stand():
    wood = material("Stand_Body", (0.12, 0.07, 0.04))
    plate = material("Plaque", (0.75, 0.62, 0.35))
    ink = material("Plaque_Ink", (0.02, 0.02, 0.02))

    half = STAND_SIZE / 2
    box("Pedestal", -half, half, -half, half, 0.0, STAND_HEIGHT, wood)

    right, up, normal = plaque_axes()
    corners = []
    for depth in (-PLAQUE_THICKNESS / 2, PLAQUE_THICKNESS / 2):
        for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            corners.append(
                PLAQUE_CENTER
                + right * (u * PLAQUE_WIDTH / 2)
                + up * (v * PLAQUE_HEIGHT / 2)
                + normal * depth
            )
    add_object("Plaque", corners, BOX_FACES, plate)
    build_plaque_text(ink)


def generate(path, builder, force):
    if path.exists():
        if not force:
            print(f"SKIP {path}: already exists")
            return True
        bpy.ops.wm.open_mainfile(filepath=str(path))
        if MARKER not in bpy.context.scene:
            print(f"ERROR {path}: not created by this script, will not overwrite")
            return False

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene[MARKER] = Path(__file__).name
    collection = bpy.data.collections.new(EXPORT_COLLECTION)
    scene.collection.children.link(collection)
    builder()

    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(path), check_existing=False)
    print(f"WROTE {path}")
    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])

    results = [
        generate(HOUSE_BLEND, build_house, args.force),
        generate(STAND_BLEND, build_stand, args.force),
    ]
    if not all(results):
        sys.exit(1)


main()
