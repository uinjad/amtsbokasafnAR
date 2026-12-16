"""Prepare a house for AI texturing in Meshy: an unwrapped model and reference pictures.

Usage:
    blender -b --factory-startup --python-exit-code 1 -P make_meshy_kit.py \
        -- --spec <spec.json> --blend <house.blend> --out <folder>

The model is the house alone, at real size: one mesh, one material, only the faces that
can be seen, no overlapping UVs. Every board is unfolded flat without stretching, so the
texel density is the same everywhere. The GLB is not Draco-compressed on purpose.

The pictures show the finished .blend with procedural timber, stone and brick; they are
our own renders and contain no foreign images.
"""

import argparse
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_house  # noqa: E402
import make_kit  # noqa: E402

RAYS = 96
MARGIN = 0.0006  # of the texture: 2.5 px at 4096
MODEL_FILE = "1_model_for_meshy.glb"
PICTURES = {  # name: (camera, target, focal length)
    "2_reference.png": ((-17.5, -21.5, 7.0), (-0.1, 0.0, 2.75), 48),
    "extra_reference_back.png": ((17.5, 21.5, 7.0), (0.1, 0.0, 2.75), 48),
}


# Model ----------------------------------------------------------------------


def split_lower_layer(bm, spec, name):
    """Cut the sheet under the upper boards into the strips that show between them.

    Otherwise it is one face, mostly hidden, that would waste a third of the texture.
    """
    body, roof, pitch = spec["body"], spec["roof"], spec["cladding_pitch"]
    if name == "Roof":
        length = body["length"] + 2 * roof["gable_overhang"]
        seeds = [("roof", length, pitch, side) for side in (-1, 1)]
    elif name.startswith("Wall_"):
        gables = [spec["compass"][side] for side in build_house.GABLES]
        length = body["width" if name[5:] in gables else "length"]
        seeds = [("wall", length, pitch)]
    else:
        return
    # The boards of both slopes lie at the same places: only their depth is random.
    boards = list(make_kit.upper_boards(length, pitch, make_kit.rng(*seeds[0])))
    left = set(bm.faces)
    sheets = []
    while left:
        stack, solid = [left.pop()], []
        while stack:
            face = stack.pop()
            solid.append(face)
            for edge in face.edges:
                for other in edge.link_faces:
                    if other in left:
                        left.discard(other)
                        stack.append(other)
        xs = [v.co.x for f in solid for v in f.verts]
        if max(xs) - min(xs) > pitch:
            sheets += solid
    geometry = list({*sheets, *(e for f in sheets for e in f.edges),
                     *(v for f in sheets for v in f.verts)})
    for x0, x1, _ in boards:
        for x in (x0 + 0.004, x1 - 0.004):
            geometry = bmesh.ops.bisect_plane(bm, geom=geometry, plane_co=(x, 0, 0),
                                              plane_no=(1, 0, 0))["geom"]


def joined_house(spec, kit):
    house = build_house.House(spec, kit)
    house.build()
    bpy.context.view_layer.update()
    bm = bmesh.new()
    for obj in list(bpy.data.collections[build_house.EXPORT_COLLECTION].all_objects):
        part = bmesh.new()
        part.from_mesh(obj.data)
        split_lower_layer(part, spec, obj.name)
        part.transform(obj.matrix_world)
        mesh = bpy.data.meshes.new("part")
        part.to_mesh(mesh)
        part.free()
        bm.from_mesh(mesh)
        bpy.data.objects.remove(obj)
    return bm


def sphere():
    out = []
    for i in range(RAYS):
        z = 1 - 2 * (i + 0.5) / RAYS
        r, a = math.sqrt(1 - z * z), i * math.pi * (3 - math.sqrt(5))
        out.append(Vector((r * math.cos(a), r * math.sin(a), z)))
    return out


def samples(face, spacing=0.12):
    """Points spread over a face, slightly inside it."""
    middle = face.calc_center_median()
    yield middle
    corners = [v.co.lerp(middle, 0.05) for v in face.verts]
    for i, corner in enumerate(corners):
        yield corner
        following = corners[(i + 1) % len(corners)]
        along = min(60, int((following - corner).length / spacing) + 1)
        inward = min(12, int((middle - corner).length / spacing) + 1)
        for a in range(along):
            edge = corner.lerp(following, (a + 0.5) / along)
            for k in range(inward):
                yield edge.lerp(middle, k / inward)


def drop_hidden(bm):
    """Delete faces that no outside viewer can see; the ground hides what is below."""
    bm.normal_update()
    tree = BVHTree.FromBMesh(bm)
    rays = sphere()
    hidden = []
    for face in bm.faces:
        outward = [r for r in rays if r.z > -0.02 and r.dot(face.normal) > 0.02]
        if not any(tree.ray_cast(p + face.normal * 0.0008, ray)[0] is None
                   for p in samples(face) for ray in outward):
            hidden.append(face)
    bmesh.ops.delete(bm, geom=hidden, context="FACES")
    return len(hidden)


def overlap(a, b):
    """Separating axis test of two convex polygons; touching does not count."""
    for polygon in (a, b):
        for i, p in enumerate(polygon):
            q = polygon[i - 1]
            axis = Vector((p.y - q.y, q.x - p.x))
            if axis.length_squared < 1e-14:
                continue
            axis.normalize()
            pa, pb = [axis.dot(v) for v in a], [axis.dot(v) for v in b]
            if max(pa) <= min(pb) + 1e-5 or max(pb) <= min(pa) + 1e-5:
                return False
    return True


def flat(face):
    """The face in its own plane: {vertex: 2D position}."""
    origin = face.verts[0].co
    edge = max(face.edges, key=lambda e: e.calc_length())
    u = (edge.verts[1].co - edge.verts[0].co).normalized()
    v = face.normal.cross(u)
    return {w: Vector(((w.co - origin).dot(u), (w.co - origin).dot(v))) for w in face.verts}


def unfold(bm):
    """Lay every connected piece flat, hinged on its longest edges. Returns the islands."""
    layer = bm.loops.layers.uv.new("UVMap")
    placed = set()
    islands = 0
    for seed in sorted(bm.faces, key=lambda f: -f.calc_area()):
        if seed in placed:
            continue
        islands += 1
        shift = Vector((islands * 50.0, 0.0))  # apart from each other until packed
        net = [(seed, flat(seed))]
        placed.add(seed)
        queue = [(e, seed, net[0][1]) for e in seed.edges]
        while queue:
            queue.sort(key=lambda item: item[0].calc_length())
            edge, face, position = queue.pop()
            for other in edge.link_faces:
                if other in placed or face.normal.dot(other.normal) < -0.2:
                    continue
                local = flat(other)
                a, b = edge.verts
                source, target = local[b] - local[a], position[b] - position[a]
                if source.length < 1e-6:
                    continue
                angle = math.atan2(target.y, target.x) - math.atan2(source.y, source.x)
                turn = Matrix.Rotation(angle, 2)
                moved = {w: turn @ (p - local[a]) + position[a] for w, p in local.items()}
                shape = [moved[w] for w in other.verts]
                if any(overlap(shape, [p[w] for w in f.verts]) for f, p in net):
                    continue
                placed.add(other)
                net.append((other, moved))
                queue += [(e, other, moved) for e in other.edges if e is not edge]
        for face, position in net:
            for loop in face.loops:
                loop[layer].uv = position[loop.vert] + shift
    return islands


def pack(obj):
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(rotate=True, rotate_method="CARDINAL", margin_method="FRACTION",
                            margin=MARGIN, shape_method="AABB")
    bpy.ops.object.mode_set(mode="OBJECT")


def count_holes(mesh):
    """Look at the house from outside; every ray that enters must first hit a front side."""
    bm = bmesh.new()
    bm.from_mesh(mesh)
    tree = BVHTree.FromBMesh(bm)
    bm.free()
    centre = Vector((0.0, 0.0, 2.6))
    radius, holes, hits = 30.0, 0, 0
    random = make_kit.rng("holes")
    for direction in sphere():
        if direction.z < 0.03:
            continue
        for _ in range(1500):
            target = centre + Vector((random.uniform(-6.7, 6.7), random.uniform(-3.1, 3.1),
                                      random.uniform(-2.2, 3.4)))
            start = target + direction * radius
            place, normal, _, _ = tree.ray_cast(start, -direction)
            if place is not None:
                hits += 1
                holes += normal.dot(direction) < -0.001
    return holes, hits


def uv_report(mesh):
    """Coverage, overlap (both by rasterising at 2048) and pixels per metre at 4096."""
    import numpy as np

    size = 2048
    count = np.zeros((size, size), dtype=np.uint8)
    layer = mesh.uv_layers.active.data
    mesh.calc_loop_triangles()
    uv_area = world_area = 0.0
    low, high = 1.0, 0.0
    for triangle in mesh.loop_triangles:
        points = [layer[i].uv for i in triangle.loops]
        low = min(low, *(c for p in points for c in p))
        high = max(high, *(c for p in points for c in p))
        world_area += triangle.area
        (ax, ay), (bx, by), (cx, cy) = [(p.x * size, p.y * size) for p in points]
        area = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
        uv_area += abs(area) / 2
        if abs(area) < 1e-9:
            continue
        x0, x1 = int(min(ax, bx, cx)), int(max(ax, bx, cx)) + 1
        y0, y1 = int(min(ay, by, cy)), int(max(ay, by, cy)) + 1
        xs, ys = np.meshgrid(np.arange(x0, min(x1, size)) + 0.5, np.arange(y0, min(y1, size)) + 0.5)
        s = ((xs - ax) * (cy - ay) - (cx - ax) * (ys - ay)) / area
        t = ((bx - ax) * (ys - ay) - (xs - ax) * (by - ay)) / area
        inside = (s > 1e-6) & (t > 1e-6) & (s + t < 1 - 1e-6)
        count[y0:y0 + inside.shape[0], x0:x0 + inside.shape[1]] += inside.astype(np.uint8)
    density = math.sqrt(uv_area / size ** 2 / world_area) * 4096
    return (count > 0).mean(), int((count > 1).sum()), density, low, high


def make_model(spec, kit, path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    bm = joined_house(spec, kit)
    total = len(bm.faces)
    hidden = drop_hidden(bm)
    islands = unfold(bm)
    mesh = bpy.data.meshes.new(spec["id"])
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.clear()
    material = bpy.data.materials.new("House")
    shader = next(n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = (0.5, 0.5, 0.5, 1.0)
    shader.inputs["Roughness"].default_value = 0.8
    mesh.materials.append(material)
    mesh.polygons.foreach_set("material_index", [0] * len(mesh.polygons))
    obj = bpy.data.objects.new(spec["id"], mesh)
    bpy.context.scene.collection.objects.link(obj)
    pack(obj)

    coverage, overlapping, density, low, high = uv_report(mesh)
    print(f"MESHY faces {total}, hidden removed {hidden}, triangles {len(mesh.loop_triangles)}")
    holes, hits = count_holes(mesh)
    print(f"MESHY back sides visible from outside: {holes} of {hits} rays")
    print(f"MESHY UV islands {islands}, coverage {coverage:.0%}, range {low:.3f}..{high:.3f}, "
          f"overlapping pixels {overlapping}, {density:.0f} px/m at 4096")
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", use_selection=True,
                              export_yup=True, export_draco_mesh_compression_enable=False)
    print(f"MESHY {path.name} {path.stat().st_size / 1024 ** 2:.2f} MB")
    if holes > hits * 0.0005 or overlapping > 200 or low < -1e-4 or high > 1 + 1e-4:
        print("ERROR bad UV layout")
        sys.exit(1)


# Pictures -------------------------------------------------------------------


def procedural(name, stretch, contrast, bump):
    """Add grain to a material of the finished house. stretch scales the object axes."""
    material = bpy.data.materials.get(name)
    if material is None:
        return
    nodes, links = material.node_tree.nodes, material.node_tree.links
    shader = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    source = shader.inputs["Base Color"].links[0].from_socket
    position = nodes.new("ShaderNodeNewGeometry")
    mapping = nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = stretch
    links.new(position.outputs["Position"], mapping.inputs["Vector"])
    grain = nodes.new("ShaderNodeTexNoise")
    grain.inputs["Scale"].default_value = 1.0
    grain.inputs["Detail"].default_value = 9.0
    grain.inputs["Roughness"].default_value = 0.68
    links.new(mapping.outputs["Vector"], grain.inputs["Vector"])
    spread = nodes.new("ShaderNodeMapRange")
    spread.inputs["From Min"].default_value, spread.inputs["From Max"].default_value = 0.3, 0.72
    spread.inputs["To Min"].default_value = 1.0 - contrast
    spread.inputs["To Max"].default_value = 1.0 + contrast
    links.new(grain.outputs[0], spread.inputs["Value"])
    mix = nodes.new("ShaderNodeVectorMath")
    mix.operation = "SCALE"
    links.new(source, mix.inputs[0])
    links.new(spread.outputs[0], mix.inputs["Scale"])
    links.new(mix.outputs[0], shader.inputs["Base Color"])
    relief = nodes.new("ShaderNodeBump")
    relief.inputs["Strength"].default_value = bump
    relief.inputs["Distance"].default_value = 0.006
    links.new(grain.outputs[0], relief.inputs["Height"])
    links.new(relief.outputs["Normal"], shader.inputs["Normal"])


def make_pictures(blend, folder):
    bpy.ops.wm.open_mainfile(filepath=str(blend))
    scene = bpy.context.scene
    for obj in scene.objects:
        obj.hide_render = obj.name.startswith("ENV_")
    procedural("Kit_Cladding", (46, 46, 1.6), 0.55, 0.55)
    procedural("Kit_Roof", (46, 1.6, 1.6), 0.60, 0.60)
    procedural("Kit_Trim", (30, 30, 3), 0.07, 0.12)
    procedural("Kit_Stone", (9, 9, 9), 0.50, 0.80)
    procedural("Kit_Chimney", (22, 22, 22), 0.35, 0.60)

    world = bpy.data.worlds.new("Studio")
    background = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    background.inputs["Color"].default_value = (0.80, 0.81, 0.82, 1)
    background.inputs["Strength"].default_value = 1.0
    scene.world = world
    light = bpy.data.objects.new("Key", bpy.data.lights.new("Key", "SUN"))
    light.data.energy, light.data.angle = 2.2, 0.6  # soft: no hard shadows to copy
    scene.collection.objects.link(light)
    camera = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    scene.collection.objects.link(camera)
    scene.camera = camera
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 160
    scene.cycles.use_denoising = True
    scene.render.resolution_x, scene.render.resolution_y = 2048, 1536
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "Standard"
    for name, (place, target, lens) in PICTURES.items():
        camera.location = place
        look = Vector(target) - Vector(place)
        camera.rotation_euler = look.to_track_quat("-Z", "Y").to_euler()
        camera.data.lens = lens
        sun = Vector((look.x + 8 * math.copysign(1, look.y), look.y, -22))
        light.rotation_euler = sun.to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(folder / name)
        bpy.ops.render.render(write_still=True)
        print(f"MESHY {name}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--blend", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    folder = args.out.resolve()
    folder.mkdir(parents=True, exist_ok=True)
    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    make_model(spec, make_kit.KIT_BLEND, folder / MODEL_FILE)
    make_pictures(args.blend.resolve(), folder)


if __name__ == "__main__":
    main()
