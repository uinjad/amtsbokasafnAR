"""Surface finish of a generated house, without image textures.

The base colours stay in the materials, so they are easy to change and any viewer shows
them. A colour attribute multiplies them (glTF COLOR_0) with what makes the surfaces look
real: every board, brick and stone has its own tone, timber is weathered, joints and the
places under the eaves are darker (ambient occlusion computed here).

Used by build_house.py; everything is deterministic.
"""

import math

import bmesh
import bpy
from mathutils import Vector, noise
from mathutils.bvhtree import BVHTree

import make_kit

ATTRIBUTE = "Finish"

# Tuned for the viewers of the site, which show dark surfaces darker than Blender does.
# name: (linear base colour, roughness, tone spread of the pieces, strength of streaks)
SURFACES = {
    "Kit_Cladding": ((0.0285, 0.0275, 0.0280), 0.74, 0.46, 0.34),
    "Kit_Roof": ((0.0430, 0.0410, 0.0395), 0.82, 0.52, 0.38),
    "Kit_Trim": ((0.80, 0.78, 0.72), 0.52, 0.07, 0.07),
    "Kit_Glass": ((0.030, 0.038, 0.044), 0.06, 0.30, 0.0),
    "Kit_Stone": ((0.26, 0.248, 0.235), 0.93, 0.50, 0.30),
    "Kit_Chimney": ((0.27, 0.135, 0.092), 0.92, 0.55, 0.25),
    "Kit_Iron": ((0.030, 0.029, 0.028), 0.45, 0.0, 0.0),
}
MERGED = {"Kit_Door": "Kit_Trim"}  # frees a material for the ground

RAYS = 40
REACH = 1.1  # metres
SEGMENT = 0.50  # longest piece of a board between two colour samples
ROUGH = {"Kit_Stone": 0.016, "Kit_Chimney": 0.003}  # surface unevenness, metres


def apply_materials():
    for old, new in MERGED.items():
        if old in bpy.data.materials:
            bpy.data.materials[old].user_remap(make_kit.material(new))
            bpy.data.materials.remove(bpy.data.materials[old])
    for name, (color, roughness, *_) in SURFACES.items():
        mat = bpy.data.materials.get(name)
        if mat is None:
            continue
        rgba = (*color, 1.0)
        mat.diffuse_color = rgba
        mat.roughness = roughness
        tree = mat.node_tree
        shader = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
        shader.inputs["Roughness"].default_value = roughness
        shader.inputs["Base Color"].default_value = rgba
        mix = tree.nodes.new("ShaderNodeMix")
        mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
        mix.label = "Base colour (A) x finish (B)"
        mix.location = (-260, 300)
        mix.inputs[0].default_value = 1.0
        mix.inputs[6].default_value = rgba  # A: the colour to edit
        attribute = tree.nodes.new("ShaderNodeVertexColor")
        attribute.layer_name = ATTRIBUTE
        attribute.location = (-480, 160)
        tree.links.new(attribute.outputs["Color"], mix.inputs[7])
        tree.links.new(mix.outputs[2], shader.inputs["Base Color"])


def merge_material_slots(mesh):
    """Give the slots of merged materials (see MERGED) one common slot."""
    names = [MERGED.get(m.name, m.name) for m in mesh.materials]
    unique = list(dict.fromkeys(names))
    if len(unique) == len(names) and unique == [m.name for m in mesh.materials]:
        return
    indices = [unique.index(names[p.material_index]) for p in mesh.polygons]
    mesh.materials.clear()
    for name in unique:
        mesh.materials.append(make_kit.material(name))
    mesh.polygons.foreach_set("material_index", indices)


def board_directions(bm):
    """Directions of the long boards that are not horizontal along X."""
    directions = []
    for edge in sorted(bm.edges, key=lambda e: -e.calc_length()):
        if edge.calc_length() < 2 * SEGMENT or len(directions) == 2:
            break
        d = (edge.verts[1].co - edge.verts[0].co).normalized()
        if d.z < 0:
            d = -d
        if d.z > 0.5 and all(d.dot(o) < 0.99 for o in directions):
            directions.append(d)
    return directions


def cut_boards(bm):
    """Cut long boards across, so that the colour can change along them."""
    for d in board_directions(bm):
        def is_long(edge):
            length = edge.calc_length()
            return length > 2 * SEGMENT and abs(
                (edge.verts[1].co - edge.verts[0].co).dot(d)) / length > 0.99

        faces = {f for f in bm.faces if sum(map(is_long, f.edges)) >= 2}
        # Whole solids only: a cut that stopped at a neighbour face would open the mesh.
        stack = list(faces)
        while stack:
            for edge in stack.pop().edges:
                for other in edge.link_faces:
                    if other not in faces:
                        faces.add(other)
                        stack.append(other)
        if not faces:
            continue
        part = list({*faces, *(e for f in faces for e in f.edges),
                     *(v for f in faces for v in f.verts)})
        spans = [v.co.dot(d) for f in faces for v in f.verts]
        low, high = min(spans), max(spans)
        count = int((high - low) / SEGMENT)
        for i in range(1, count + 1):
            at = low + (high - low) * i / (count + 1)
            done = bmesh.ops.bisect_plane(bm, geom=part, plane_co=d * at, plane_no=d)
            part = done["geom"]


def roughen(bm, names):
    """Uneven stones and bricks. The shift depends on the place, so solids stay closed."""
    for name, amount in ROUGH.items():
        if name not in names or (name == "Kit_Stone" and "Kit_Chimney" in names):
            continue  # the mortar of a chimney stays behind its bricks
        index = names.index(name)
        top = max(v.co.z for v in bm.verts)
        if name == "Kit_Stone":
            edges = [e for e in bm.edges if e.calc_length() > 0.15
                     and all(f.material_index == index for f in e.link_faces)]
            bmesh.ops.subdivide_edges(bm, edges=edges, cuts=2, use_grid_fill=True)
        for vert in bm.verts:
            if vert.link_faces and vert.link_faces[0].material_index == index:
                shift = noise.noise_vector(vert.co * 9.0 + Vector((7.1, 3.3, 1.7))) * amount
                if vert.co.z < 1e-4:
                    shift.z = 0.0
                elif name == "Kit_Stone" and vert.co.z > top - 0.01:
                    shift.z = -abs(shift.z) - 0.01  # stays under the base board
                vert.co += shift
                vert.co.z = max(0.0, vert.co.z)


def refine(mesh):
    bm = bmesh.new()
    bm.from_mesh(mesh)
    names = [m.name for m in mesh.materials]
    if {"Kit_Cladding", "Kit_Roof"} & set(names):
        cut_boards(bm)
    roughen(bm, names)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()


def hemisphere():
    """Cosine-weighted directions around +Z."""
    out = []
    for i in range(RAYS):
        r = math.sqrt((i + 0.5) / RAYS)
        a = i * math.pi * (3 - math.sqrt(5))
        out.append(Vector((r * math.cos(a), r * math.sin(a), math.sqrt(1 - r * r))))
    return out


def scene_tree(objects):
    vertices, faces = [], []
    for obj in objects:
        base = len(vertices)
        vertices.extend(obj.matrix_world @ v.co for v in obj.data.vertices)
        faces.extend([base + i for i in p.vertices] for p in obj.data.polygons)
    return BVHTree.FromPolygons(vertices, faces)


def occlusion(tree, point, normal, rays):
    """1 in the open, towards 0 in a corner."""
    turn = normal.to_track_quat("Z", "Y")
    blocked = 0.0
    start = point + normal * 0.004
    for ray in rays:
        distance = tree.ray_cast(start, turn @ ray, REACH)[3]
        if distance is not None:
            blocked += 1.0 - distance / REACH
    return 1.0 - blocked / len(rays)


def islands(mesh):
    """Connected piece (board, brick, stone) of every vertex."""
    parent = list(range(len(mesh.vertices)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for edge in mesh.edges:
        a, b = edge.vertices
        parent[root(a)] = root(b)
    order = {}
    return [order.setdefault(root(i), len(order)) for i in range(len(parent))]


def tint(name, spread, random):
    """Colour multiplier of one piece: brightness plus a slight hue shift."""
    value = 1.0 - spread * random.random()
    hue = random.uniform(-1.0, 1.0)
    if name == "Kit_Stone":  # grey to brown basalt
        return Vector((value, value * (0.96 - 0.04 * hue), value * (0.92 - 0.10 * hue)))
    if name == "Kit_Chimney":
        return Vector((value, value * (0.93 + 0.07 * hue), value * (0.92 + 0.08 * hue)))
    if name in ("Kit_Cladding", "Kit_Roof"):  # tar: bluish to brownish
        return Vector((value * (0.97 + 0.03 * hue), value * 0.97, value * (0.97 - 0.03 * hue)))
    return Vector((value, value, value))


def weather(name, color, point, base_height):
    above = point.z - base_height
    if name == "Kit_Chimney":  # soot towards the top
        return color * (1.0 - 0.45 * min(1.0, max(0.0, (above - 6.15) / 0.55)))
    if name == "Kit_Cladding" and above < 0.45:  # splashed, paler and browner at the foot
        k = max(0.0, 1.0 - above / 0.45)
        return color * (1 + 0.35 * k) + Vector((0.10, 0.07, 0.03)) * k
    if name == "Kit_Stone" and above < 0.0:  # damp and mossy near the ground
        k = min(1.0, -above / 0.28)
        return Vector((color.x * (1 - 0.35 * k), color.y * (1 - 0.22 * k),
                       color.z * (1 - 0.42 * k)))
    if name == "Kit_Trim" and above < 0.12:  # dirt on steps and thresholds
        k = min(1.0, (0.12 - above) / 0.4)
        return Vector((color.x * (1 - 0.18 * k), color.y * (1 - 0.22 * k),
                       color.z * (1 - 0.30 * k)))
    return color


def paint(objects, tree, base_height):
    """Write the colour attribute of every mesh, as seen at its first object."""
    rays = hemisphere()
    done = set()
    for obj in objects:
        mesh = obj.data
        if mesh.name in done:
            continue
        done.add(mesh.name)
        piece_of = islands(mesh)
        world = obj.matrix_world
        turn = world.to_3x3()
        names = [m.name for m in mesh.materials]
        tints, cache = {}, {}
        layer = (mesh.color_attributes.get(ATTRIBUTE)
                 or mesh.color_attributes.new(ATTRIBUTE, "FLOAT_COLOR", "CORNER"))
        for polygon in mesh.polygons:
            name = names[polygon.material_index]
            _, _, spread, streak = SURFACES[name]
            normal = turn @ polygon.normal
            middle = world @ polygon.center
            for loop in polygon.loop_indices:
                vertex = mesh.loops[loop].vertex_index
                key = (vertex, *(round(c, 2) for c in normal))
                if key not in cache:
                    piece = piece_of[vertex]
                    if (piece, name) not in tints:
                        tints[piece, name] = tint(name, spread,
                                                  make_kit.rng(mesh.name, piece, name))
                    point = world @ mesh.vertices[vertex].co
                    # Sample slightly inside the face: its edge touches the neighbours.
                    shade = occlusion(tree, point.lerp(middle, 0.04), normal, rays)
                    grain = noise.noise(Vector((point.x * 7 + piece * 3.7, point.y * 7,
                                                point.z * 1.6)))
                    color = (tints[piece, name] * (0.30 + 0.70 * shade)
                             * (1.0 - streak * (0.5 + 0.5 * grain)))
                    color = weather(name, color, point, base_height)
                    cache[key] = (*(min(1.0, max(0.0, c)) for c in color), 1.0)
                layer.data[loop].color = cache[key]
        mesh.color_attributes.active_color = layer


def finish(house_objects, ground_objects, base_height):
    """Refine and colour the house and the stones; the ground has its own texture."""
    for mesh in {o.data.name: o.data for o in house_objects}.values():
        merge_material_slots(mesh)
        refine(mesh)
    bpy.context.view_layer.update()
    apply_materials()
    tree = scene_tree([*house_objects, *ground_objects])
    paint([*house_objects, *(o for o in ground_objects if o.name.startswith("ENV_Stones"))],
          tree, base_height)
    for obj in ground_objects:  # the dark edge of the ground uses a kit material
        colors = obj.data.color_attributes
        if ATTRIBUTE not in colors:
            layer = colors.new(ATTRIBUTE, "FLOAT_COLOR", "CORNER")
            layer.data.foreach_set("color", [1.0] * 4 * len(layer.data))
