"""Render a finished house in a landscape: the picture that visitors point the phone at.

Usage:
    blender -b --factory-startup --python-exit-code 1 -P render_poster.py \
        -- --spec <spec.json> --blend <house.blend> --out <picture.jpg> [--width 3200]

The picture is also the image target of the AR tracker, so it must have contrast and
detail in every part: stones and grass in front, patches of snow on the hills, clouds.
The landscape is invented and procedural; it is not a view of Akureyri.
"""

import argparse
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector, noise

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_kit  # noqa: E402
import make_meshy_kit  # noqa: E402
import surroundings  # noqa: E402

SUN = (-9.0, -12.0, 9.5)  # direction towards the sun
RATIO = 4 / 3

# How the picture is taken. A building of another size overrides these in the `poster`
# block of its spec; `plot` is then the size of its own site, which replaces the paths.
DEFAULTS = {
    "camera": (-12.6, -19.0, 3.1), "target": (-0.7, 0.0, 2.75), "lens": 34,
    "calm": 10.0,  # flat ground up to this distance from the centre
    "reach": 46.0,  # grass is drawn blade by blade up to this distance from the camera
    "trim": (7.4, 3.9),  # short grass around this half length and half width
}

GRASS = 430_000
BOULDERS = 420


class Land(surroundings.Plot):
    """The plot of the house that goes on as a meadow, and the view of it."""

    def __init__(self, spec):
        view = {**DEFAULTS, **spec.get("poster", {})}
        self.camera, self.target, self.lens = view["camera"], view["target"], view["lens"]
        self.calm, self.trim, self.reach = view["calm"], view["trim"], view["reach"]
        if "plot" in view:
            length, width = view["plot"]
            setting = {"ground_front": 0.0, "ground_back": 0.0, "paths": []}
            body = {"length": length, "width": width}
        else:
            setting, body = spec["surroundings"], spec["body"]
        super().__init__({**setting, "length": 60.0, "width": 60.0}, body)

    def look(self):
        """Direction of the view on the ground."""
        return math.atan2(self.target[1] - self.camera[1], self.target[0] - self.camera[0])

    def height(self, x, y):
        near = super().height(x, y)
        away = max(0.0, math.hypot(x, y) - self.calm)
        k = min(1.0, away / 18.0)
        swell = (noise.noise(Vector((x * 0.045, y * 0.045, 60.0))) * 1.5
                 + noise.noise(Vector((x * 0.16, y * 0.16, 61.0))) * 0.35)
        return near + k * swell - 0.02 * away * (y < 0)


def color_material(name, roughness=1.0, bump=0.0):
    mat = bpy.data.materials.new(name)
    tree = mat.node_tree
    shader = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Specular IOR Level"].default_value = 0.2
    attribute = tree.nodes.new("ShaderNodeVertexColor")
    attribute.layer_name = surroundings.ATTRIBUTE
    tree.links.new(attribute.outputs["Color"], shader.inputs["Base Color"])
    if bump:
        grain = tree.nodes.new("ShaderNodeTexNoise")
        grain.inputs["Scale"].default_value = 14.0
        grain.inputs["Detail"].default_value = 10.0
        position = tree.nodes.new("ShaderNodeNewGeometry")
        tree.links.new(position.outputs["Position"], grain.inputs["Vector"])
        relief = tree.nodes.new("ShaderNodeBump")
        relief.inputs["Strength"].default_value = bump
        relief.inputs["Distance"].default_value = 0.03
        tree.links.new(grain.outputs[0], relief.inputs["Height"])
        tree.links.new(relief.outputs["Normal"], shader.inputs["Normal"])
    return mat


def add(name, vertices, faces, colors, mat):
    collection = bpy.context.scene.collection
    obj = surroundings.new_object(name, vertices, faces, [mat], [0] * len(faces), collection)
    surroundings.set_colors(obj, colors.__getitem__)
    return obj


def meadow(land, mat):
    """Ground: fine around the house, coarse further away."""
    def steps(limit, near):
        values, v, step = [0.0], 0.0, 0.12
        while v < limit:
            if v > near:
                step *= 1.12
            v += step
            values.append(v)
        return [-u for u in values[:0:-1]] + values

    xs, ys = steps(260.0, 16.0), steps(260.0, 18.0)
    random = make_kit.rng("meadow")
    vertices, colors = [], []
    for y in ys:
        for x in xs:
            cover = land.path(x, y)
            vertices.append((x, y, land.height(x, y) + 0.02 * cover * random.random()))
            far = min(1.0, math.hypot(x, y) / 60.0)
            grass = surroundings.turf(x, y, 0.50 + 0.75 * far)
            grain = random.uniform(0.45, 0.9)
            colors.append(tuple(g * (1 - cover) + s * grain * cover
                                for g, s in zip(grass, surroundings.GRAVEL)))
    row = len(xs)
    faces = [(j * row + i, j * row + i + 1, (j + 1) * row + i + 1, (j + 1) * row + i)
             for j in range(len(ys) - 1) for i in range(row - 1)]
    return add("Meadow", vertices, faces, colors, mat)


def grass(land, mat):
    """Blades, dense near the camera and thinner with the distance."""
    random = make_kit.rng("poster grass")
    look = land.look()
    spread = math.atan(18.0 / land.lens) + 0.1
    vertices, faces, colors = [], [], []
    while len(faces) < GRASS:
        distance = 2.2 + land.reach * random.random() ** 1.5
        angle = look + random.uniform(-spread, spread)
        x = land.camera[0] + distance * math.cos(angle)
        y = land.camera[1] + distance * math.sin(angle)
        if land.inside(x, y, 0.04) or random.random() < land.path(x, y) * 1.03:
            continue
        wild = 0.5 + 0.5 * noise.noise(Vector((x * 0.6, y * 0.6, 40.0)))
        near_house = max(abs(x) - land.trim[0], abs(y) - land.trim[1], 0.0)
        tall = (0.05 + 0.20 * wild * wild * min(1.0, 0.35 + near_house / 4))
        tall *= random.uniform(0.6, 1.4)
        wide = random.uniform(0.004, 0.008) * (1 + distance * 0.09)
        turn = random.uniform(0, math.tau)
        dx, dy, lean = math.cos(turn), math.sin(turn), tall * random.uniform(0.2, 0.9)
        z = land.height(x, y) - 0.01
        start = len(vertices)
        vertices += [(x - dy * wide, y + dx * wide, z), (x + dy * wide, y - dx * wide, z),
                     (x + dx * lean, y + dy * lean, z + tall)]
        faces.append((start, start + 1, start + 2))
        shade = random.uniform(0.75, 1.35)
        if random.random() < 0.10:  # dry straw
            tip = (0.46 * shade, 0.38 * shade, 0.17 * shade)
            root = tuple(0.5 * c for c in tip)
        else:
            root = surroundings.turf(x, y, 0.7 * shade)
            tip = surroundings.turf(x, y, 1.75 * shade)
        colors += [root, root, tip]
    return add("Grass", vertices, faces, colors, mat)


def rock(vertices, faces, centre, radius, random):
    """Boulder: a subdivided sphere pushed by noise, half sunk."""
    import bmesh

    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=4 if radius > 0.12 else 2, radius=1.0)
    seed = random.uniform(0, 100)
    stretch = (random.uniform(0.9, 1.5), random.uniform(0.8, 1.2), random.uniform(0.5, 0.8))
    turn = random.uniform(0, math.tau)
    cos, sin = math.cos(turn), math.sin(turn)
    start = len(vertices)
    for vert in bm.verts:
        p = vert.co
        # Flat facets: quantised cells of noise, then small roughness.
        push = (0.80 + 0.45 * noise.cell(p * 1.6 + Vector((seed, 0, 0)))
                * noise.noise(p * 1.3 + Vector((0, seed, 0)))
                + 0.30 * noise.noise(p * 1.7 + Vector((seed, seed, 0)))
                + 0.05 * noise.noise(p * 7.0 + Vector((0, 0, seed))))
        q = Vector((p.x * stretch[0], p.y * stretch[1], p.z * stretch[2])) * push * radius
        vertices.append((centre[0] + q.x * cos - q.y * sin, centre[1] + q.x * sin + q.y * cos,
                         centre[2] + q.z))
    faces += [tuple(start + v.index for v in f.verts) for f in bm.faces]
    count = len(bm.verts)
    bm.free()
    return count


def rocks(land, mat):
    """Boulders in the meadow, edging of the paths and pebbles."""
    random = make_kit.rng("poster rocks")
    vertices, faces, colors = [], [], []

    def put(x, y, radius, sink=0.25):
        value, warm = random.choice((0.40, 0.9, 1.7, 2.1)) * random.uniform(0.85, 1.15), random.uniform(-0.10, 0.14)
        tone = (0.185 * value * (1 + warm), 0.18 * value, 0.17 * value * (1 - warm))
        z = land.height(x, y) - radius * sink * 0.5
        start = len(vertices)
        count = rock(vertices, faces, (x, y, z), radius, random)
        for v in vertices[start:]:
            lichen = noise.noise(Vector((v[0] * 9, v[1] * 9, v[2] * 9))) > 0.42
            colors.append((0.36, 0.35, 0.27) if lichen and radius > 0.1 else tone)
        return count

    placed = 0
    while placed < BOULDERS:
        distance = 4.5 + 36.0 * random.random() ** 0.9
        angle = (land.look()
                 + random.uniform(-0.62, 0.62))
        x = land.camera[0] + distance * math.cos(angle)
        y = land.camera[1] + distance * math.sin(angle)
        if land.inside(x, y, 0.6) or land.path(x, y) > 0.0:
            continue
        placed += 1
        put(x, y, 0.10 + 0.50 * random.random() ** 2.6)
    for side, centre, width in land.paths:
        for edge in (-1, 1):
            y = land.body["width"] / 2 + 0.8
            while y < 26.0:
                run = (y - land.body["width"] / 2) / (land.size[1] / 2 - land.body["width"] / 2)
                bend = 0.18 * math.sin(run * 2.5) * run
                half = width * (0.5 + 0.12 * run)
                put(centre + bend + edge * (half + random.uniform(0.05, 0.25)), side * y,
                    random.uniform(0.07, 0.19))
                y += random.uniform(0.22, 0.60)
    placed = 0
    while land.paths and placed < 1500:
        x, y = random.uniform(-9, 9), random.uniform(-22, 5)
        if land.inside(x, y, 0.07) or random.random() > land.path(x, y):
            continue
        placed += 1
        put(x, y, random.uniform(0.012, 0.05), 0.1)
    return add("Rocks", vertices, faces, colors, mat)


def hills(land, mat):
    """Two ranges with gullies and patches of snow."""
    look = land.look()
    for index, (near, far, high, seed) in enumerate(((230, 620, 62, 3.0), (700, 1900, 330, 17.0))):
        columns, rows = 620, 190
        vertices, colors, faces = [], [], []
        for j in range(rows + 1):
            t = j / rows
            distance = near + (far - near) * t
            for i in range(columns + 1):
                angle = look + (0.5 - i / columns) * 1.9
                x = land.camera[0] + distance * math.cos(angle)
                y = land.camera[1] + distance * math.sin(angle)
                p = Vector((x, y, 0)) / (far * 0.30)
                crest = 0.62 + 0.38 * noise.noise(Vector((angle * 2.2, seed, 0)))
                ridge = noise.ridged_multi_fractal(p + Vector((seed, seed, 0)), 0.9, 2.1, 7, 1.0, 2.0)
                rise = math.sin(min(1.0, t * 1.15) * math.pi / 2) ** 1.4
                z = high * rise * crest * (0.45 + 0.30 * ridge) - 6.0
                vertices.append((x, y, z))
                level = z / high
                patch = noise.fractal(p * 9.0 + Vector((seed, 0, 5)), 1.0, 2.0, 5)
                rough = 0.5 + 0.5 * noise.fractal(p * 26.0, 1.0, 2.0, 4)
                if index and level + 0.75 * patch + 0.10 * ridge > 0.56:
                    tone = (0.88, 0.90, 0.94)
                elif level + 0.20 * patch < 0.28:
                    g = 0.55 + 0.75 * rough
                    tone = (0.115 * g, 0.135 * g, 0.060 * g)
                else:
                    g = 0.50 + 0.90 * rough
                    tone = (0.135 * g, 0.118 * g, 0.100 * g)
                haze = 0.05 if not index else 0.12
                colors.append(tuple(c * (1 - haze) + h * haze
                                    for c, h in zip(tone, (0.42, 0.52, 0.66))))
        row = columns + 1
        faces = [(j * row + i, j * row + i + 1, (j + 1) * row + i + 1, (j + 1) * row + i)
                 for j in range(rows) for i in range(columns)]
        add(f"Hills_{index}", vertices, faces, colors, mat)


def sky(scene):
    """Blue sky with broken clouds."""
    world = bpy.data.worlds.new("Sky")
    scene.world = world
    nodes, links = world.node_tree.nodes, world.node_tree.links
    background = next(n for n in nodes if n.type == "BACKGROUND")
    place = nodes.new("ShaderNodeTexCoord")
    split = nodes.new("ShaderNodeSeparateXYZ")
    links.new(place.outputs["Generated"], split.inputs[0])
    blue = nodes.new("ShaderNodeValToRGB")
    blue.color_ramp.elements[0].color = (0.34, 0.48, 0.68, 1)
    blue.color_ramp.elements[1].color = (0.06, 0.17, 0.44, 1)
    blue.color_ramp.elements[1].position = 0.55
    links.new(split.outputs[2], blue.inputs[0])
    # Project on a flat layer: clouds get smaller towards the horizon.
    lift = nodes.new("ShaderNodeMath")
    lift.operation, lift.inputs[1].default_value = "ADD", 0.16
    links.new(split.outputs[2], lift.inputs[0])
    flat = nodes.new("ShaderNodeVectorMath")
    flat.operation = "DIVIDE"
    links.new(place.outputs["Generated"], flat.inputs[0])
    links.new(lift.outputs[0], flat.inputs[1])

    def layer(scale, low, high, offset):
        shift = nodes.new("ShaderNodeVectorMath")
        shift.operation, shift.inputs[1].default_value = "ADD", offset
        links.new(flat.outputs[0], shift.inputs[0])
        cloud = nodes.new("ShaderNodeTexNoise")
        cloud.inputs["Scale"].default_value = scale
        cloud.inputs["Detail"].default_value = 12.0
        cloud.inputs["Roughness"].default_value = 0.58
        cloud.inputs["Distortion"].default_value = 0.35
        links.new(shift.outputs[0], cloud.inputs["Vector"])
        ramp = nodes.new("ShaderNodeMapRange")
        ramp.interpolation_type = "SMOOTHSTEP"
        ramp.inputs["From Min"].default_value, ramp.inputs["From Max"].default_value = low, high
        links.new(cloud.outputs[0], ramp.inputs["Value"])
        return ramp.outputs[0]

    cover = layer(2.3, 0.50, 0.57, (2.0, 5.0, 0.0))
    body = layer(2.3, 0.54, 0.74, (2.06, 5.05, 0.0))  # the same clouds, moved: their shade
    tone = nodes.new("ShaderNodeMix")
    tone.data_type = "RGBA"
    tone.inputs[6].default_value = (0.98, 0.97, 0.95, 1)
    tone.inputs[7].default_value = (0.36, 0.40, 0.47, 1)
    links.new(body, tone.inputs[0])
    mix = nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    links.new(cover, mix.inputs[0])
    links.new(blue.outputs[0], mix.inputs[6])
    links.new(tone.outputs[2], mix.inputs[7])
    links.new(mix.outputs[2], background.inputs["Color"])
    background.inputs["Strength"].default_value = 0.70


def load_house(blend):
    with bpy.data.libraries.load(str(blend), link=False) as (_, target):
        target.collections = ["Export"]
    collection = target.collections[0]
    bpy.context.scene.collection.children.link(collection)
    for obj in list(collection.all_objects):
        if obj.name.startswith("ENV_"):
            bpy.data.objects.remove(obj)
    if "Kit_Cladding" not in bpy.data.materials:
        return
    make_meshy_kit.procedural("Kit_Cladding", (46, 46, 1.6), 0.55, 0.55)
    make_meshy_kit.procedural("Kit_Roof", (46, 1.6, 1.6), 0.60, 0.60)
    make_meshy_kit.procedural("Kit_Trim", (30, 30, 3), 0.07, 0.12)
    make_meshy_kit.procedural("Kit_Stone", (9, 9, 9), 0.50, 0.80)
    make_meshy_kit.procedural("Kit_Chimney", (22, 22, 22), 0.35, 0.60)


def use_gpu(scene):
    preferences = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA", "HIP", "ONEAPI"):
        try:
            preferences.compute_device_type = kind
        except TypeError:
            continue
        preferences.get_devices()
        devices = [d for d in preferences.devices if d.type == kind]
        for device in preferences.devices:
            device.use = device.type == kind
        if devices:
            scene.cycles.device = "GPU"
            return kind
    return "CPU"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--blend", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--width", type=int, default=3200)
    parser.add_argument("--samples", type=int, default=160)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    spec = json.loads(args.spec.read_text(encoding="utf-8"))

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    load_house(args.blend.resolve())
    land = Land(spec)
    earth = color_material("Earth")
    meadow(land, earth)
    grass(land, color_material("Blades", 0.75))
    rocks(land, color_material("Rock", 0.95, 0.7))
    hills(land, color_material("Hills"))
    sky(scene)

    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    sun.data.energy, sun.data.angle, sun.data.color = 5.2, 0.01, (1.0, 0.93, 0.82)
    sun.rotation_euler = (-Vector(SUN)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(sun)
    camera = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    camera.location = land.camera
    camera.rotation_euler = (Vector(land.target) - Vector(land.camera)).to_track_quat("-Z", "Y").to_euler()
    camera.data.lens, camera.data.clip_end = land.lens, 5000
    scene.collection.objects.link(camera)
    scene.camera = camera

    render = scene.render
    render.engine = "CYCLES"
    print(f"POSTER device {use_gpu(scene)}")
    scene.cycles.samples = args.samples
    scene.cycles.use_denoising = True
    render.resolution_x, render.resolution_y = args.width, round(args.width / RATIO)
    render.image_settings.file_format = "JPEG"
    render.image_settings.quality = 93
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = 0.55
    args.out.parent.mkdir(parents=True, exist_ok=True)
    render.filepath = str(args.out.resolve())
    bpy.ops.render.render(write_still=True)
    print(f"POSTER {args.out}")


if __name__ == "__main__":
    main()
