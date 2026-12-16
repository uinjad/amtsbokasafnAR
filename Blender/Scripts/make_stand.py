"""Generate the exhibit stand: a marble slab with a label in a brass frame, Blender/Kit/Stand.blend.

Usage:
    blender -b --factory-startup --python-exit-code 1 -P make_stand.py [-- --force]

An existing file is never overwritten by default. --force regenerates it, including
any manual edits made in it, and only if it carries a generator marker.

All sizes are in metres. The front of the stand looks towards -Y. The origin is under
the centre of the house, at the bottom of the slab. The website relies on these numbers
(Web/src/exhibit.js): change them together. The label itself is blank paper: the drawing
of each house is a separate model (make_plaque.py) that lies on it.
"""

import argparse
import math
import sys
import tempfile
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix

STAND_BLEND = Path(__file__).resolve().parents[1] / "Kit" / "Stand.blend"

EXPORT_COLLECTION = "Export"
MARKER = "liblib_generated"
# make_placeholders.py built the first version of the stand.
ACCEPTED_MARKERS = {"make_stand.py", "make_placeholders.py"}

# Slab. It carries Laxdalshus at 1:16 with its ground (0.9125 x 0.6125); the strip in
# front of it is for the label.
WIDTH = 0.94
FRONT = 0.48
BACK = 0.32
HEIGHT = 0.04
# Second step. It lifts the house above the label, which would hide a low building (the
# library at 1:80) from a visitor who looks straight at the image on the wall.
STEP_HALF_WIDTH = 0.462
STEP_FRONT = 0.312
STEP_BACK = 0.312
STEP_TOP = 0.10  # the house stands here
CHAMFER = 0.0035
TEXTURE_PX = 1024

# Label: the sheet with the drawing, then the plate and the frame around it.
TEXT_WIDTH = 0.588
TEXT_HEIGHT = 0.133
LABEL_TILT = math.radians(25)  # from horizontal, towards the visitor
PLATE_WIDTH = 0.600
PLATE_HEIGHT = 0.145
PLATE_THICKNESS = 0.0045
CORNER = 0.006  # radius of the concave corners
RIM_WIDTH = 0.0042
RIM_HEIGHT = 0.0016
LABEL_FRONT = 0.018  # from the front edge of the slab to the lower edge of the plate
LABEL_LIFT = 0.004
PAPER = ((0.76, 0.69, 0.52), 0.85)  # colour, roughness

# Brass is only partly metallic: the AR scene has no environment to reflect, a pure
# metal would be black there.
BRASS = ((0.470, 0.295, 0.088), 0.38, 0.35)  # colour, roughness, metallic
BRASS_EDGE = ((0.660, 0.445, 0.155), 0.26, 0.35)  # frame, polished by hands


def material(name, color, roughness, metallic=0.0):
    mat = bpy.data.materials.new(name)
    rgba = (*color, 1.0)
    mat.diffuse_color = rgba
    shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = rgba
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metallic
    return mat


def link_mesh(name, bm, mat, matrix=None):
    if matrix is not None:
        bm.transform(matrix)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    bpy.data.collections[EXPORT_COLLECTION].objects.link(obj)
    return obj


# Marble ---------------------------------------------------------------------


def net_size():
    """The slab unfolded: the top with its four sides laid out around it."""
    return WIDTH + 2 * HEIGHT, FRONT + BACK + 2 * HEIGHT


def block(name, mat, half, front, back, bottom, top):
    bm = bmesh.new()
    corners = [(-half, -front), (half, -front), (half, back), (-half, back)]
    low = [bm.verts.new((x, y, bottom)) for x, y in corners]
    high = [bm.verts.new((x, y, top)) for x, y in corners]
    bm.faces.new(high)
    bm.faces.new(low[::-1])
    for i in range(4):
        bm.faces.new((low[i], low[(i + 1) % 4], high[(i + 1) % 4], high[i]))
    edges = [e for e in bm.edges if any(v.co.z > bottom for v in e.verts)]
    bmesh.ops.bevel(bm, geom=edges, offset=CHAMFER, segments=2, profile=0.6, affect="EDGES")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    # Fold the sides out, so that the veins run over the edges without a break.
    layer = bm.loops.layers.uv.new("UVMap")
    wide, deep = net_size()
    for face in bm.faces:
        n = face.normal
        for loop in face.loops:
            x, y, z = loop.vert.co
            drop = (top - z) * min(1.0, HEIGHT / (top - bottom))
            if abs(n.z) < 0.5:
                if abs(n.x) > abs(n.y):
                    x += math.copysign(drop, n.x)
                else:
                    y += math.copysign(drop, n.y)
            loop[layer].uv = (0.5 + x / wide, (y + FRONT + HEIGHT) / deep)
    return link_mesh(name, bm, mat)


def marble_image():
    """Photograph a procedural marble: white with thin grey and a few warm veins."""
    wide, deep = net_size()
    scene = bpy.data.scenes.new("TMP_Marble")
    mesh = bpy.data.meshes.new("TMP_Marble")
    mesh.from_pydata([(0, 0, 0), (wide, 0, 0), (wide, deep, 0), (0, deep, 0)], [], [(0, 1, 2, 3)])
    plane = bpy.data.objects.new("TMP_Marble", mesh)
    scene.collection.objects.link(plane)
    mat = bpy.data.materials.new("TMP_Marble")
    mesh.materials.append(mat)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()

    def node(kind, inputs=None, **properties):
        item = nodes.new(kind)
        for key, value in properties.items():
            setattr(item, key, value)
        for key, value in (inputs or {}).items():
            if isinstance(value, bpy.types.NodeSocket):
                links.new(value, item.inputs[key])
            else:
                item.inputs[key].default_value = value
        return item

    place = node("ShaderNodeNewGeometry").outputs["Position"]
    turned = node("ShaderNodeMapping", {"Vector": place, "Rotation": (0, 0, 0.62),
                                        "Scale": (1.0, 2.1, 1.0), "Location": (3.1, 1.7, 0.4)})

    def veins(scale, detail, warp, width, seed):
        """Thin lines where a warped noise crosses its middle value."""
        bend = node("ShaderNodeTexNoise", {"Vector": turned.outputs[0], "Scale": scale * 1.7,
                                           "Detail": 5.0, "Roughness": 0.6})
        centred = node("ShaderNodeVectorMath", {0: bend.outputs["Color"], 1: (0.5, 0.5, 0.5)},
                       operation="SUBTRACT")
        push = node("ShaderNodeVectorMath", {0: centred.outputs[0], "Scale": warp},
                    operation="SCALE")
        moved = node("ShaderNodeVectorMath", {0: turned.outputs[0], 1: push.outputs[0]},
                     operation="ADD")
        offset = node("ShaderNodeVectorMath", {0: moved.outputs[0], 1: (seed, seed * 0.7, seed)},
                      operation="ADD")
        field = node("ShaderNodeTexNoise", {"Vector": offset.outputs[0], "Scale": scale,
                                            "Detail": detail, "Roughness": 0.45})
        middle = node("ShaderNodeMath", {0: field.outputs[0], 1: 0.5}, operation="SUBTRACT")
        distance = node("ShaderNodeMath", {0: middle.outputs[0]}, operation="ABSOLUTE")
        line = node("ShaderNodeMapRange", {"Value": distance.outputs[0], "From Min": 0.0,
                                           "From Max": width, "To Min": 1.0, "To Max": 0.0},
                    interpolation_type="SMOOTHERSTEP")
        # Veins fade in and out along their way.
        fade = node("ShaderNodeTexNoise", {"Vector": offset.outputs[0], "Scale": scale * 0.9,
                                           "Detail": 2.0})
        strength = node("ShaderNodeMapRange", {"Value": fade.outputs[0], "From Min": 0.38,
                                               "From Max": 0.66})
        return node("ShaderNodeMath", {0: line.outputs[0], 1: strength.outputs[0]},
                    operation="MULTIPLY").outputs[0]

    def mix(below, color, factor, amount):
        scaled = node("ShaderNodeMath", {0: factor, 1: amount}, operation="MULTIPLY")
        item = node("ShaderNodeMix", data_type="RGBA")
        links.new(scaled.outputs[0], item.inputs[0])
        if isinstance(below, bpy.types.NodeSocket):
            links.new(below, item.inputs[6])
        else:
            item.inputs[6].default_value = below
        item.inputs[7].default_value = color
        return item.outputs[2]

    cloud = node("ShaderNodeTexNoise", {"Vector": turned.outputs[0], "Scale": 3.2, "Detail": 6.0})
    clouds = node("ShaderNodeMapRange", {"Value": cloud.outputs[0], "From Min": 0.38,
                                         "From Max": 0.72})
    color = mix((0.80, 0.79, 0.765, 1), (0.60, 0.605, 0.61, 1), clouds.outputs[0], 0.75)
    color = mix(color, (0.36, 0.37, 0.385, 1), veins(2.6, 3.0, 0.30, 0.070, 3.0), 0.42)  # halo
    color = mix(color, (0.17, 0.175, 0.19, 1), veins(2.6, 3.0, 0.30, 0.015, 3.0), 0.90)
    color = mix(color, (0.28, 0.285, 0.30, 1), veins(6.5, 2.0, 0.14, 0.013, 11.0), 0.70)
    color = mix(color, (0.46, 0.35, 0.20, 1), veins(3.6, 2.0, 0.24, 0.008, 23.0), 0.60)
    shine = node("ShaderNodeEmission", {"Color": color})
    links.new(shine.outputs[0], node("ShaderNodeOutputMaterial").inputs[0])

    camera = bpy.data.cameras.new("TMP_Marble")
    camera.type, camera.ortho_scale = "ORTHO", wide
    eye = bpy.data.objects.new("TMP_Camera", camera)
    eye.location = (wide / 2, deep / 2, 1.0)
    scene.collection.objects.link(eye)
    scene.camera = eye
    render = scene.render
    render.engine = "CYCLES"
    scene.cycles.samples = 24
    scene.cycles.use_denoising = False
    render.resolution_x, render.resolution_y = TEXTURE_PX, round(TEXTURE_PX * deep / wide)
    render.image_settings.file_format = "JPEG"
    render.image_settings.quality = 92
    scene.view_settings.view_transform = "Standard"
    with tempfile.TemporaryDirectory() as folder:
        render.filepath = str(Path(folder) / "marble.jpg")
        bpy.ops.render.render(write_still=True, scene=scene.name)
        image = bpy.data.images.load(render.filepath)
        image.name = "Marble"
        image.pack()
        image.filepath = ""
    bpy.data.objects.remove(plane)
    bpy.data.objects.remove(eye)
    bpy.data.scenes.remove(scene)
    bpy.data.meshes.remove(mesh)
    bpy.data.cameras.remove(camera)
    bpy.data.materials.remove(mat)
    return image


def marble():
    mat = material("Stand_Marble", (1.0, 1.0, 1.0), 0.16)
    tree = mat.node_tree
    texture = tree.nodes.new("ShaderNodeTexImage")
    texture.image = marble_image()
    shader = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
    tree.links.new(texture.outputs["Color"], shader.inputs["Base Color"])
    return mat


# Label ----------------------------------------------------------------------


def outline(inset, steps=10):
    """Plate contour with concave quarter-round corners, counter-clockwise."""
    half_w, half_h = PLATE_WIDTH / 2, PLATE_HEIGHT / 2
    radius = CORNER + inset  # arcs of all contours share the corner as their centre
    angle = math.asin(min(1.0, inset / radius))  # where the arc meets the moved side
    points = []
    for sx, sy, start in ((1, -1, 180), (1, 1, 270), (-1, 1, 0), (-1, -1, 90)):
        for i in range(steps + 1):
            a = math.radians(start) - angle - (math.pi / 2 - 2 * angle) * i / steps
            points.append((sx * half_w + radius * math.cos(a),
                           sy * half_h + radius * math.sin(a)))
    return points


def band(bm, rings):
    """Faces between contours [(points, z)] with the same number of points."""
    loops = [[bm.verts.new((x, y, z)) for x, y in points] for points, z in rings]
    n = len(loops[0])
    for a, b in zip(loops, loops[1:]):
        for i in range(n):
            bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
    return loops


def label_matrix(lift=0.0):
    """Places a flat label (Z up, centre at the origin) on the slab."""
    rise = math.sin(LABEL_TILT) * PLATE_HEIGHT / 2
    reach = math.cos(LABEL_TILT) * PLATE_HEIGHT / 2
    return (Matrix.Translation((0.0, -FRONT + LABEL_FRONT + reach,
                                HEIGHT + LABEL_LIFT + PLATE_THICKNESS + rise))
            @ Matrix.Rotation(LABEL_TILT, 4, "X") @ Matrix.Translation((0.0, 0.0, lift)))


def label(brass, edge, face_mat):
    """Everything is built flat (Z up, centre of the text at the origin), then tilted."""
    reach = math.cos(LABEL_TILT) * PLATE_HEIGHT / 2
    placed = label_matrix()

    # Plate: edge, back and the face around the text plane.
    bm = bmesh.new()
    top = band(bm, [(outline(0.0), -PLATE_THICKNESS), (outline(0.0), 0.0)])
    bm.faces.new(top[0][::-1])
    half = (TEXT_WIDTH / 2, TEXT_HEIGHT / 2)
    inner = [bm.verts.new((sx * half[0], sy * half[1], 0.0))
             for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    hole = [bm.edges.new((inner[i], inner[(i + 1) % 4])) for i in range(4)]
    contour = [bm.edges.get((top[1][i], top[1][(i + 1) % len(top[1])]))
               for i in range(len(top[1]))]
    bmesh.ops.triangle_fill(bm, edges=hole + contour, use_beauty=True, normal=(0, 0, 1))
    for face in [f for f in bm.faces if all(v in inner for v in f.verts)]:
        bm.faces.remove(face)
    for face in bm.faces:
        if all(abs(v.co.z) < 1e-9 for v in face.verts) and face.normal.z < 0:
            face.normal_flip()
    bm.normal_update()
    link_mesh("Plaque_Plate", bm, brass, placed)

    bm = bmesh.new()
    corners = [bm.verts.new((sx * half[0], sy * half[1], 0.0))
               for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    face = bm.faces.new(corners)
    layer = bm.loops.layers.uv.new("UVMap")
    for loop, coords in zip(face.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
        loop[layer].uv = coords
    link_mesh("Plaque_Face", bm, face_mat, placed)

    # Raised frame just inside the contour. It covers the corners of the sheet.
    bm = bmesh.new()
    soft = 0.0008
    start, end = 0.0012, 0.0012 + RIM_WIDTH
    band(bm, [(outline(start), 0.0), (outline(start), RIM_HEIGHT - soft),
              (outline(start + soft), RIM_HEIGHT), (outline(end - soft), RIM_HEIGHT),
              (outline(end), RIM_HEIGHT - soft), (outline(end), 0.0)])
    link_mesh("Plaque_Rim", bm, edge, placed)

    # Wedge under the plate, set back so that the plate seems to float.
    bm = bmesh.new()
    front = -FRONT + LABEL_FRONT + 0.012
    back = -FRONT + LABEL_FRONT + 2 * reach - 0.012
    slope = math.tan(LABEL_TILT)
    start_z = HEIGHT + LABEL_LIFT + 0.012 * slope
    profile = [(front, HEIGHT - 0.001), (back, HEIGHT - 0.001),
               (back, start_z + (back - front) * slope), (front, start_z)]
    sides = [[bm.verts.new((x, y, z)) for y, z in profile]
             for x in (-PLATE_WIDTH / 2 + 0.03, PLATE_WIDTH / 2 - 0.03)]
    bm.faces.new(sides[0])
    bm.faces.new(sides[1])
    for i in range(4):
        bm.faces.new((sides[0][i], sides[0][(i + 1) % 4], sides[1][(i + 1) % 4], sides[1][i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    link_mesh("Plaque_Foot", bm, brass)


def build_stand():
    stone = marble()
    block("Slab", stone, WIDTH / 2, FRONT, BACK, 0.0, HEIGHT)
    block("Step", stone, STEP_HALF_WIDTH, STEP_FRONT, STEP_BACK, HEIGHT - 0.001, STEP_TOP)
    label(material("Plaque_Brass", *BRASS), material("Plaque_Edge", *BRASS_EDGE),
          material("Plaque_Face", *PAPER))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])

    if STAND_BLEND.exists():
        if not args.force:
            print(f"SKIP {STAND_BLEND}: already exists")
            return
        bpy.ops.wm.open_mainfile(filepath=str(STAND_BLEND))
        if bpy.context.scene.get(MARKER) not in ACCEPTED_MARKERS:
            print(f"ERROR {STAND_BLEND}: not created by a generator, will not overwrite")
            sys.exit(1)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene[MARKER] = Path(__file__).name
    collection = bpy.data.collections.new(EXPORT_COLLECTION)
    scene.collection.children.link(collection)
    build_stand()

    STAND_BLEND.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(STAND_BLEND), check_existing=False)
    print(f"WROTE {STAND_BLEND}")


if __name__ == "__main__":
    main()
