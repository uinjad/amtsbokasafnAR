"""Small piece of ground around a house, cut like a museum diorama.

It fills the top of the stand. Nothing here is measured: turf, trodden paths to the doors
and a few stones are a neutral setting, so every object has the prefix ENV_ and lives in
the collection `Surroundings`, which can be hidden or removed as a whole.

Turf and gravel are one texture on a low relief. Real blades would shimmer on a phone and
eat the triangle budget, so they are modelled only for a moment, photographed from above
with the contact shadow of the house, and deleted. No foreign images are used.
"""

import math
import tempfile
from pathlib import Path

import bpy
from mathutils import Vector, noise

import make_kit
from finish_house import ATTRIBUTE

CELL = 0.20
GROUND = "Kit_Ground"
EDGE = "Kit_Iron"
STONE = "Kit_Stone"

TEXTURE_WIDTH = 2048
TEXTURE_SAMPLES = 48
BLADES = 5200  # per square metre of the photographed turf
GREEN = (0.150, 0.200, 0.056)
GRAVEL = (0.30, 0.285, 0.265)


class Plot:
    def __init__(self, spec, body):
        self.size = (spec["length"], spec["width"])
        self.front, self.back = spec["ground_front"], spec["ground_back"]
        self.body = body
        self.paths = []
        self.steps = []  # (side, centre, half width, depth): nothing grows through them
        for path in spec["paths"]:
            x = body["length"] / 2 - path["from_right"]
            side = -1 if path["side"] == "front" else 1
            self.paths.append((side, x, path["width"]))
            self.steps.append((side, x, path["steps_width"] / 2, path["steps_depth"]))

    def height(self, x, y):
        """Ground level: a gentle slope up to the back, calmer near the house."""
        t = min(1.0, max(0.0, 0.5 + y / self.size[1]))
        z = self.front + (self.back - self.front) * t
        away = max(abs(x) - self.body["length"] / 2, abs(y) - self.body["width"] / 2, 0.0)
        bumps = (noise.noise(Vector((x * 0.8, y * 0.8, 4.0))) * 0.035
                 + noise.noise(Vector((x * 2.7, y * 2.7, 9.0))) * 0.012)
        return max(0.02, z + bumps * min(1.0, 0.25 + away))

    def path(self, x, y):
        """1 on a trodden path, 0 on grass, with ragged edges."""
        ragged = 0.16 * noise.noise(Vector((x * 2.2, y * 2.2, 1.0)))
        ragged += 0.07 * noise.noise(Vector((x * 7.0, y * 7.0, 2.0)))
        half = self.body["width"] / 2
        best = -1.0
        for side, centre, width in self.paths:
            if y * side > half - 0.2:
                run = (y * side - half) / (self.size[1] / 2 - half)
                bend = 0.18 * math.sin(run * 2.5) * run
                best = max(best, width * (0.5 + 0.12 * run) - abs(x - centre - bend))
        # Drip line under the eaves: gravel along the walls.
        out = max(abs(x) - self.body["length"] / 2, abs(y) - half)
        best = max(best, 0.24 - out)
        return min(1.0, max(0.0, (best + ragged) / 0.16 + 0.5))

    def inside(self, x, y, margin):
        """Under the house or, for a positive margin, under the steps."""
        half = self.body["width"] / 2
        return (abs(x) < self.body["length"] / 2 + margin and abs(y) < half + margin
                or margin > 0 and any(
                    abs(x - centre) < reach + margin and 0 < y * side < half + depth + margin
                    for side, centre, reach, depth in self.steps))


def get_material(name):
    if name in make_kit.MATERIALS:
        return make_kit.material(name)
    return bpy.data.materials.get(name) or bpy.data.materials.new(name)


def new_object(name, vertices, faces, materials, indices, collection):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    for mat in materials:
        mesh.materials.append(mat)
    mesh.polygons.foreach_set("material_index", indices)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    return obj


def set_colors(obj, color):
    """color(vertex index) is stored per corner."""
    mesh = obj.data
    layer = mesh.color_attributes.new(ATTRIBUTE, "FLOAT_COLOR", "CORNER")
    values = []
    for loop in mesh.loops:
        values.extend((*(min(1.0, max(0.0, c)) for c in color(loop.vertex_index)), 1.0))
    layer.data.foreach_set("color", values)
    mesh.color_attributes.active_color = layer


def ground(plot, collection):
    """Relief with the texture on top and a clean dark edge down to the stand."""
    length, width = plot.size
    nx, ny = round(length / CELL), round(width / CELL)
    vertices, index = [], {}
    for j in range(ny + 1):
        for i in range(nx + 1):
            x, y = -length / 2 + length * i / nx, -width / 2 + width * j / ny
            index[i, j] = len(vertices)
            vertices.append((x, y, plot.height(x, y)))
    under = plot.body["length"] / 2 - 2 * CELL, plot.body["width"] / 2 - 2 * CELL
    faces = []
    for j in range(ny):
        for i in range(nx):
            face = (index[i, j], index[i + 1, j], index[i + 1, j + 1], index[i, j + 1])
            if any(abs(vertices[v][0]) > under[0] or abs(vertices[v][1]) > under[1]
                   for v in face):  # nobody sees the ground inside the house
                faces.append(face)
    top = len(faces)
    rim = ([(i, 0) for i in range(nx)] + [(nx, j) for j in range(ny)]
           + [(i, ny) for i in range(nx, 0, -1)] + [(0, j) for j in range(ny, 0, -1)])
    above = len(vertices)
    vertices.extend([vertices[index[c]] for c in rim])
    below = len(vertices)
    vertices.extend([(*vertices[index[c]][:2], 0.0) for c in rim])
    n = len(rim)
    faces += [(below + k, below + (k + 1) % n, above + (k + 1) % n, above + k) for k in range(n)]
    obj = new_object("ENV_Ground", vertices, faces, [get_material(GROUND), get_material(EDGE)],
                     [0] * top + [1] * n, collection)
    layer = obj.data.uv_layers.new(name="UVMap")
    for loop in obj.data.loops:
        x, y, _ = vertices[loop.vertex_index]
        layer.data[loop.index].uv = (0.5 + x / length, 0.5 + y / width)
    for polygon in obj.data.polygons:
        polygon.use_smooth = polygon.index < top
    return obj


def pebble(vertices, faces, centre, radius, random):
    """Irregular flattened octahedron; larger stones are subdivided once."""
    points = [Vector(p) for p in ((1, 0, 0), (0, 1, 0), (-1, 0, 0), (0, -1, 0),
                                  (0, 0, 1), (0, 0, -1))]
    triangles = [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4),
                 (1, 0, 5), (2, 1, 5), (3, 2, 5), (0, 3, 5)]
    if radius > 0.06:
        middle, finer = {}, []
        for a, b, c in triangles:
            mids = []
            for p, q in ((a, b), (b, c), (c, a)):
                key = (min(p, q), max(p, q))
                if key not in middle:
                    middle[key] = len(points)
                    points.append((points[p] + points[q]).normalized())
                mids.append(middle[key])
            finer += [(a, mids[0], mids[2]), (b, mids[1], mids[0]), (c, mids[2], mids[1]),
                      tuple(mids)]
        triangles = finer
    angle = random.uniform(0, math.tau)
    cos, sin = math.cos(angle), math.sin(angle)
    stretch, flat = random.uniform(1.0, 1.5), random.uniform(0.45, 0.7)
    start = len(vertices)
    for point in points:
        p = point * radius * random.uniform(0.82, 1.12)
        x = p.x * stretch
        vertices.append((centre[0] + x * cos - p.y * sin, centre[1] + x * sin + p.y * cos,
                         max(0.0, centre[2] + p.z * flat)))
    faces += [tuple(start + i for i in t) for t in triangles]
    return len(points)


def stones(plot, collection):
    """A few real field stones along the paths."""
    random = make_kit.rng("stones")
    vertices, faces = [], []
    half_y = plot.size[1] / 2 - 0.2
    for side, centre, width in plot.paths:
        for edge in (-1, 1):
            y = plot.body["width"] / 2 + 0.75
            while y < half_y:
                x = centre + edge * (width / 2 + random.uniform(0.10, 0.22))
                if random.random() < 0.72 and not plot.inside(x, side * y, 0.10):
                    pebble(vertices, faces, (x, side * y, plot.height(x, side * y) + 0.01),
                           random.uniform(0.07, 0.14), random)
                y += random.uniform(0.26, 0.50)
    return new_object("ENV_Stones", vertices, faces, [get_material(STONE)], [0] * len(faces),
                      collection)


# Texture --------------------------------------------------------------------


def turf(x, y, shade=1.0):
    """Patches of fresh and dry grass."""
    dry = 0.5 + 0.5 * noise.noise(Vector((x * 0.55, y * 0.55, 20.0)))
    fine = 0.5 + 0.5 * noise.noise(Vector((x * 4.0, y * 4.0, 30.0)))
    value = shade * (0.65 + 0.45 * fine)
    return (GREEN[0] * value * (0.75 + 0.75 * dry), GREEN[1] * value * (0.95 + 0.15 * dry),
            GREEN[2] * value * (1.05 - 0.25 * dry))


def blades(plot, material, collection):
    random = make_kit.rng("grass")
    vertices, faces, colors = [], [], []
    half_x, half_y = plot.size[0] / 2 + 0.05, plot.size[1] / 2 + 0.05
    for _ in range(int(4 * half_x * half_y * BLADES)):
        x, y = random.uniform(-half_x, half_x), random.uniform(-half_y, half_y)
        if plot.inside(x, y, -0.05) or random.random() < plot.path(x, y) * 1.06:
            continue
        angle = random.uniform(0, math.tau)
        dx, dy = math.cos(angle), math.sin(angle)
        wide, tall = random.uniform(0.004, 0.009), random.uniform(0.03, 0.08)
        lean = tall * random.uniform(0.4, 1.3)
        z = plot.height(x, y)
        start = len(vertices)
        vertices += [(x - dy * wide, y + dx * wide, z), (x + dy * wide, y - dx * wide, z),
                     (x + dx * lean, y + dy * lean, z + tall)]
        faces.append((start, start + 1, start + 2))
        shade = random.uniform(0.75, 1.35)
        root, tip = turf(x, y, 0.8 * shade), turf(x, y, 1.6 * shade)
        colors += [root, root, tip]
    obj = new_object("TMP_Blades", vertices, faces, [material], [0] * len(faces), collection)
    set_colors(obj, colors.__getitem__)
    return obj


def soil(plot, material, collection):
    """Fine relief under the blades: gravel on the paths, dark earth elsewhere."""
    length, width = plot.size
    step = 0.05
    nx, ny = round(length / step), round(width / step)
    random = make_kit.rng("soil")
    vertices, colors = [], []
    for j in range(ny + 1):
        for i in range(nx + 1):
            x, y = -length / 2 + length * i / nx, -width / 2 + width * j / ny
            cover = plot.path(x, y)
            vertices.append((x, y, plot.height(x, y) + 0.008 * cover * random.random()))
            grain = random.uniform(0.55, 0.9)
            grass = turf(x, y, 0.45)
            colors.append(tuple(g * (1 - cover) + s * grain * cover
                                for g, s in zip(grass, GRAVEL)))
    row = nx + 1
    faces = [(j * row + i, j * row + i + 1, (j + 1) * row + i + 1, (j + 1) * row + i)
             for j in range(ny) for i in range(nx)]
    obj = new_object("TMP_Soil", vertices, faces, [material], [0] * len(faces), collection)
    set_colors(obj, colors.__getitem__)
    return obj


def pebbles(plot, count, material, collection):
    random = make_kit.rng("pebbles")
    vertices, faces, colors = [], [], []
    half_x, half_y = plot.size[0] / 2, plot.size[1] / 2
    placed = 0
    while placed < count:
        x, y = random.uniform(-half_x, half_x), random.uniform(-half_y, half_y)
        if plot.inside(x, y, -0.05) or random.random() > plot.path(x, y):
            continue
        placed += 1
        points = pebble(vertices, faces, (x, y, plot.height(x, y) + 0.004),
                        0.010 + 0.030 * random.random() ** 2.5, random)
        value, warm = random.uniform(0.5, 1.35), random.uniform(-0.10, 0.10)
        tone = (GRAVEL[0] * value * (1 + warm), GRAVEL[1] * value, GRAVEL[2] * value * (1 - warm))
        colors += [tone] * points
    obj = new_object("TMP_Pebbles", vertices, faces, [material], [0] * len(faces), collection)
    set_colors(obj, colors.__getitem__)
    return obj


def photograph(plot, spec, house_objects):
    """Render turf and gravel from above in even light; returns the packed image."""
    material = bpy.data.materials.new("TMP_Colors")
    tree = material.node_tree
    shader = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Roughness"].default_value = 1.0
    attribute = tree.nodes.new("ShaderNodeVertexColor")
    attribute.layer_name = ATTRIBUTE
    tree.links.new(attribute.outputs["Color"], shader.inputs["Base Color"])
    shader.inputs["Specular IOR Level"].default_value = 0.0

    scene = bpy.data.scenes.new("TMP_Photo")
    temporary = bpy.data.collections.new("TMP_Photo")
    scene.collection.children.link(temporary)
    objects = [soil(plot, material, temporary), blades(plot, material, temporary),
               pebbles(plot, spec["pebbles"], material, temporary)]
    for obj in house_objects:  # only its shadow
        temporary.objects.link(obj)
        obj.visible_camera = False

    world = bpy.data.worlds.new("TMP_Light")
    background = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    background.inputs["Color"].default_value = (1, 1, 1, 1)
    background.inputs["Strength"].default_value = 1.15
    scene.world = world
    camera = bpy.data.cameras.new("TMP_Camera")
    camera.type = "ORTHO"
    camera.ortho_scale = plot.size[0]
    camera_object = bpy.data.objects.new("TMP_Camera", camera)
    camera_object.location = (0, 0, 20)
    temporary.objects.link(camera_object)
    scene.camera = camera_object

    render = scene.render
    render.engine = "CYCLES"
    render.resolution_x = TEXTURE_WIDTH
    render.resolution_y = round(TEXTURE_WIDTH * plot.size[1] / plot.size[0])
    render.image_settings.file_format = "JPEG"
    render.image_settings.quality = 88
    scene.cycles.samples = TEXTURE_SAMPLES
    scene.cycles.use_denoising = False
    scene.view_settings.view_transform = "Standard"
    with tempfile.TemporaryDirectory() as folder:
        render.filepath = str(Path(folder) / "ground.jpg")
        bpy.ops.render.render(write_still=True, scene=scene.name)
        image = bpy.data.images.load(render.filepath)
        image.name = "Ground"
        image.pack()
        image.filepath = ""

    for obj in house_objects:
        obj.visible_camera = True
        temporary.objects.unlink(obj)
    for obj in [*objects, camera_object]:
        bpy.data.objects.remove(obj)
    bpy.data.scenes.remove(scene)
    bpy.data.collections.remove(temporary)
    bpy.data.worlds.remove(world)
    bpy.data.cameras.remove(camera)
    bpy.data.materials.remove(material)
    return image


def apply_texture(image):
    material = get_material(GROUND)
    tree = material.node_tree
    shader = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Roughness"].default_value = 1.0
    node = tree.nodes.new("ShaderNodeTexImage")
    node.image = image
    node.location = (-320, 300)
    tree.links.new(node.outputs["Color"], shader.inputs["Base Color"])


def build(spec, body, collection):
    plot = Plot(spec, body)
    return [ground(plot, collection), stones(plot, collection)]


def texture(spec, body, house_objects):
    """Call when the house is complete: its contact shadow is part of the texture."""
    apply_texture(photograph(Plot(spec, body), spec, house_objects))
