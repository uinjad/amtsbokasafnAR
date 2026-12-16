"""Generate the Akureyri building kit: Blender/Kit/AkureyriKit.blend.

Usage:
    blender -b --factory-startup --python-exit-code 1 -P make_kit.py \
        [-- [--force] [--out <file.blend>]]

An existing file is never overwritten by default. --force regenerates it, including
any manual edits made in it, and only if it carries this generator's marker.

The part functions below are parametric and can be imported by other scripts
(`import make_kit`): each one returns a `Part`, `Part.to_object()` makes the object.
Defaults are the measurements of Laxdalshus.

Conventions, in metres:
- a part faces -Y, X runs along the facade, the origin is the centre of its base;
- for parts attached to a wall, y = 0 is the outer face of the cladding;
- every part is made of closed solids, so it can be exported as it is.
"""

import argparse
import hashlib
import inspect
import json
import math
import random
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

KIT_BLEND = Path(__file__).resolve().parents[1] / "Kit" / "AkureyriKit.blend"
KIT_COLLECTION = "Kit"
MARKER = "liblib_generated"
MARKER_VALUE = "make_kit.py"
PARAMS_KEY = "kit_params"

# Cladding ("slagthil"): a closed lower layer and upper boards, one per pitch.
PITCH = 0.29
BOARD_RATIO = 0.6  # upper board width / pitch; the visible lower strip is the rest
BOARD = 0.025  # thickness of one layer
CLADDING = 2 * BOARD
CHAMFER = 0.004

# Body and roof of Laxdalshus.
BODY_LENGTH = 13.45
BODY_WIDTH = 6.35
WALL_HEIGHT = 2.11
ROOF_ANGLE = 48.0
EAVE_OVERHANG = 0.26
GABLE_OVERHANG = 0.05
ROOF_THICKNESS = 0.50  # vertical, wall line to the top of the roof boards

# Windows and doors cover the cut edges of the cladding: make the hole in the wall
# smaller than the outer size of the part by this much on every side.
OPENING_MARGIN = 0.03

# name: (linear base colour, roughness). Colours of Laxdalshus; chimney is a guess.
MATERIALS = {
    "Kit_Cladding": ((0.020, 0.019, 0.018), 0.90),  # tarred boards
    "Kit_Roof": ((0.016, 0.0155, 0.015), 0.92),  # the same boards, separate to recolour
    "Kit_Trim": ((0.74, 0.73, 0.69), 0.55),  # casings, sashes, bargeboards, steps
    "Kit_Door": ((0.70, 0.69, 0.65), 0.50),
    "Kit_Glass": ((0.022, 0.028, 0.033), 0.08),  # opaque: there is no interior
    "Kit_Stone": ((0.15, 0.147, 0.14), 0.95),
    "Kit_Chimney": ((0.17, 0.095, 0.068), 0.92),  # neutral brick
    "Kit_Iron": ((0.018, 0.018, 0.019), 0.50),
}
MAX_MATERIALS = 8


class Part:
    """Accumulates closed solids with materials."""

    def __init__(self, name):
        self.name = name
        self.vertices = []
        self.faces = []
        self.face_materials = []
        self.materials = []

    def solid(self, points, faces, mat):
        if mat not in self.materials:
            self.materials.append(mat)
        base = len(self.vertices)
        self.vertices.extend(Vector(p) for p in points)
        self.faces.extend(tuple(base + i for i in face) for face in faces)
        self.face_materials.extend([self.materials.index(mat)] * len(faces))

    def prism(self, polygon, low, high, place, mat):
        """Extrude a 2D polygon [(a, b)] along c; place(a, b, c) gives the 3D point."""
        n = len(polygon)
        points = [place(a, b, low) for a, b in polygon]
        points += [place(a, b, high) for a, b in polygon]
        faces = [tuple(range(n)), tuple(range(n, 2 * n))]
        faces += [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
        self.solid(points, faces, mat)

    def box(self, x0, x1, y0, y1, z0, z1, mat, chamfer=0.0):
        """A box; `chamfer` bevels the four edges of its front (-Y) face."""
        ring = [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]
        points = [(x, y1, z) for x, z in ring]
        points += [(x, y0 + chamfer, z) for x, z in ring]
        loops = 2
        if chamfer:
            c = chamfer
            inner = [(x0 + c, z0 + c), (x1 - c, z0 + c), (x1 - c, z1 - c), (x0 + c, z1 - c)]
            points += [(x, y0, z) for x, z in inner]
            loops = 3
        last = 4 * (loops - 1)
        faces = [(0, 1, 2, 3), tuple(last + i for i in range(4))]
        for loop in range(loops - 1):
            a, b = 4 * loop, 4 * (loop + 1)
            faces += [(a + i, a + (i + 1) % 4, b + (i + 1) % 4, b + i) for i in range(4)]
        self.solid(points, faces, mat)

    def to_object(self, collection=None):
        mesh = bpy.data.meshes.new(self.name)
        mesh.from_pydata(self.vertices, [], self.faces)
        for name in self.materials:
            mesh.materials.append(material(name))
        mesh.polygons.foreach_set("material_index", self.face_materials)
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        obj = bpy.data.objects.new(self.name, mesh)
        (collection or bpy.context.scene.collection).objects.link(obj)
        return obj


def material(name):
    """Return the kit material, creating it when the file does not have it yet."""
    mat = bpy.data.materials.get(name)
    if mat is None:
        color, roughness = MATERIALS[name]
        mat = bpy.data.materials.new(name)
        rgba = (*color, 1.0)
        mat.diffuse_color = rgba
        mat.roughness = roughness
        shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        shader.inputs["Base Color"].default_value = rgba
        shader.inputs["Roughness"].default_value = roughness
    return mat


def rng(*seed):
    """Deterministic noise: the same parameters always give the same part."""
    return random.Random(repr(seed))


def xzy(x, z, y):
    return (x, y, z)


# Cladding -------------------------------------------------------------------


def board(part, x0, x1, a0, a1, place, mat, shift=0.0, chamfers=(True, True)):
    """An upper board from a0 to a1; place(x, depth, along), depth 0 is its face."""
    left = CHAMFER if chamfers[0] else 0.0
    right = CHAMFER if chamfers[1] else 0.0
    profile = [(x0, BOARD), (x0, shift + left)]
    if left:
        profile.append((x0 + left, shift))
    if right:
        profile.append((x1 - right, shift))
    profile += [(x1, shift + right), (x1, BOARD)]
    part.prism(profile, a0, a1, place, mat)


def upper_boards(length, pitch, noise):
    """Yield (x0, x1, shift) of the upper boards.

    The pitch is adjusted so that whole boards fit and both ends are the middle of a
    visible lower strip: sections of k * pitch tile without a seam.
    """
    count = max(1, round(length / pitch))
    step = length / count
    width = step * BOARD_RATIO
    for i in range(count):
        centre = -length / 2 + (i + 0.5) * step
        yield centre - width / 2, centre + width / 2, noise.uniform(-0.002, 0.002)


def free_spans(x0, x1, bottom, top, openings):
    """Vertical intervals of a strip that are not cut by an opening."""
    middle = (x0 + x1) / 2
    holes = sorted((o[2], o[3]) for o in openings if o[0] < middle < o[1])
    spans, z = [], bottom
    for low, high in holes:
        if low > z:
            spans.append((z, min(low, top)))
        z = max(z, high)
    if z < top:
        spans.append((z, top))
    return [(a, b) for a, b in spans if b - a > 1e-6]


def clad_wall(part, length, pitch, openings, top_at, breaks, drop, mat):
    """Board-on-board wall. top_at(x) is its upper edge, `breaks` are the kinks of it."""
    half = length / 2
    cuts = {e for o in openings for e in o[:2] if -half < e < half}

    # Lower layer: strips between the opening edges, following the upper edge.
    edges = sorted({-half, half, *breaks, *cuts})
    for x0, x1 in zip(edges, edges[1:]):
        lowest = min(top_at(x0), top_at(x1))
        for z0, z1 in free_spans(x0, x1, 0.0, max(top_at(x0), top_at(x1)), openings):
            if z1 > lowest:  # reaches the (possibly sloping) top
                polygon = [(x0, z0), (x1, z0), (x1, top_at(x1)), (x0, top_at(x0))]
                polygon = [p for i, p in enumerate(polygon) if p != polygon[i - 1]]
            else:
                polygon = [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]
            part.prism(polygon, BOARD, CLADDING, xzy, mat)

    # Upper boards: cut square at the top, `drop` below the edge.
    def upright(x, depth, z):
        return (x, depth, z)

    for x0, x1, shift in upper_boards(length, pitch, rng("wall", length, pitch)):
        top = min(top_at(x0), top_at(x1)) - drop
        strips = sorted({x0, x1, *(c for c in cuts if x0 < c < x1)})
        for a, b in zip(strips, strips[1:]):
            chamfers = (a == x0, b == x1)
            for z0, z1 in free_spans(a, b, 0.0, top, openings):
                board(part, a, b, z0, z1, upright, mat, shift, chamfers)


def wall(length=4 * PITCH, height=WALL_HEIGHT, pitch=PITCH, openings=()):
    """Side wall section. openings: (x0, x1, z0, z1) holes in the cladding."""
    part = Part("Wall_Boarded")
    clad_wall(part, length, pitch, openings, lambda x: height, (), 0.0, "Kit_Cladding")
    return part


def gable_wall(width=BODY_WIDTH, height=WALL_HEIGHT, angle=ROOF_ANGLE, pitch=PITCH,
               openings=()):
    """Gable wall up to the roof line; openings as in `wall`."""
    slope = math.tan(math.radians(angle))
    part = Part("Wall_Gable")
    # An opening that reaches the sloping edge is not supported.
    clad_wall(part, width, pitch, openings,
              lambda x: height + (width / 2 - abs(x)) * slope, (0.0,), 0.07, "Kit_Cladding")
    return part


def corner_boards(height=WALL_HEIGHT, width=0.22, thickness=0.02):
    """Outer corner of two walls: the origin is the corner, the walls go to +X and +Y."""
    part = Part("Corner_Boards")
    t = thickness
    outline = [(-t, -t), (width, -t), (width, 0.0), (0.0, 0.0), (0.0, width), (-t, width)]
    part.prism(outline, 0.0, height, lambda x, y, z: (x, y, z), "Kit_Cladding")
    return part


# Windows and doors ----------------------------------------------------------


def frame(part, x0, x1, z0, z1, bar, y0, y1, mat, chamfer=0.0):
    """Four bars inside the given outer rectangle; returns the inner rectangle."""
    part.box(x0, x0 + bar, y0, y1, z0, z1, mat, chamfer)
    part.box(x1 - bar, x1, y0, y1, z0, z1, mat, chamfer)
    part.box(x0 + bar, x1 - bar, y0, y1, z0, z0 + bar, mat, chamfer)
    part.box(x0 + bar, x1 - bar, y0, y1, z1 - bar, z1, mat, chamfer)
    return x0 + bar, x1 - bar, z0 + bar, z1 - bar


def glazing(part, x0, x1, z0, z1, columns, rows, y, bar=0.020, tilt=0.0):
    """Glass with glazing bars; y is the front of the bars.

    `tilt` leans every pane by up to that many metres at its edges, so that the panes
    reflect differently, like hand-set glass. 0 gives one flat sheet.
    """
    if tilt:
        noise = rng("glass", x0, z0, columns, rows)
        for i in range(columns):
            for k in range(rows):
                a0, a1 = (x0 + (x1 - x0) * n / columns for n in (i, i + 1))
                b0, b1 = (z0 + (z1 - z0) * n / rows for n in (k, k + 1))
                lean, turn = noise.uniform(-tilt, tilt), noise.uniform(-tilt, tilt)
                ring = [(a0, b0, -lean - turn), (a1, b0, -lean + turn),
                        (a1, b1, lean + turn), (a0, b1, lean - turn)]
                part.solid([(a, y + 0.022, b) for a, b, _ in ring]
                           + [(a, y + 0.012 + d, b) for a, b, d in ring],
                           [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5),
                            (2, 3, 7, 6), (3, 0, 4, 7)], "Kit_Glass")
    else:
        part.box(x0, x1, y + 0.014, y + 0.022, z0, z1, "Kit_Glass")
    for i in range(1, columns):
        x = x0 + (x1 - x0) * i / columns
        part.box(x - bar / 2, x + bar / 2, y, y + 0.018, z0, z1, "Kit_Trim", 0.004)
    for i in range(1, rows):
        z = z0 + (z1 - z0) * i / rows
        part.box(x0, x1, y + 0.002, y + 0.018, z - bar / 2, z + bar / 2, "Kit_Trim", 0.004)


def add_window(part, width, height, columns, rows, leaves, casing, sash, ears=0.0,
               tilt=0.0):
    """Casing, sashes and glass. Width and height are the outer size of the casing."""
    half = width / 2
    part.box(-half, -half + casing, -0.030, 0.08, -ears, height, "Kit_Trim", 0.006)
    part.box(half - casing, half, -0.030, 0.08, -ears, height, "Kit_Trim", 0.006)
    part.box(-half + casing, half - casing, -0.030, 0.08, height - casing, height,
             "Kit_Trim", 0.006)
    part.box(-half + casing, half - casing, -0.030, 0.08, 0.0, casing, "Kit_Trim", 0.006)
    x0, x1 = -half + casing, half - casing
    leaf = (x1 - x0) / leaves
    for i in range(leaves):
        inner = frame(part, x0 + i * leaf + 0.002, x0 + (i + 1) * leaf - 0.002,
                      casing + 0.002, height - casing - 0.002, sash, -0.012, 0.04,
                      "Kit_Trim", 0.004)
        glazing(part, *inner, columns // leaves, rows, 0.002, tilt=tilt)


def window(name="Window_2x3", width=0.92, height=1.12, columns=2, rows=3, leaves=2,
           casing=0.075, sash=0.045, shelf=False, tilt=0.0):
    """Window in a wall. `shelf` adds the moulded top board of the gable windows.

    Height includes the shelf; the sill and the shelf stick out of the width by 3 cm.
    """
    if columns % leaves:
        raise ValueError("columns must be divisible by leaves")
    part = Part(name)
    if shelf:
        height -= 0.028
    add_window(part, width, height, columns, rows, leaves, casing, sash, tilt=tilt)
    half = width / 2
    part.box(-half - 0.03, half + 0.03, -0.065, 0.0, -0.005, 0.030, "Kit_Trim", 0.006)
    if shelf:
        part.box(-half - 0.015, half + 0.015, -0.045, 0.0, height - 0.02, height, "Kit_Trim",
                 0.004)
        part.box(-half - 0.03, half + 0.03, -0.065, 0.0, height, height + 0.028,
                 "Kit_Trim", 0.006)
    return part


def door(name="Door_Double", width=1.02, leaf_height=1.71, leaves=2, transom=0.16,
         transom_panes=6, panels=2, casing=0.09, pediment=False, boards=0, handle="right",
         tilt=0.0):
    """Door in a wall. `width` is the frame without the casings; transom 0 = none.

    `boards` > 0 makes plain leaves of that many vertical boards instead of panels.
    `handle` is the side of the lock on the first leaf.
    """
    part = Part(name)
    jamb = 0.03
    half = width / 2
    rail = 0.04 if transom else 0.0
    inside = leaf_height + rail + transom
    frame_top = inside + jamb
    top = frame_top + casing

    part.box(-half - casing, -half, -0.030, 0.08, 0.0, top, "Kit_Trim", 0.006)
    part.box(half, half + casing, -0.030, 0.08, 0.0, top, "Kit_Trim", 0.006)
    part.box(-half, half, -0.030, 0.08, frame_top, top, "Kit_Trim", 0.006)
    part.box(-half, -half + jamb, -0.015, 0.08, 0.0, frame_top, "Kit_Trim")
    part.box(half - jamb, half, -0.015, 0.08, 0.0, frame_top, "Kit_Trim")
    part.box(-half + jamb, half - jamb, -0.015, 0.08, inside, frame_top, "Kit_Trim")
    if transom:
        part.box(-half + jamb, half - jamb, -0.022, 0.08, leaf_height, leaf_height + rail,
                 "Kit_Trim", 0.005)
        glazing(part, -half + jamb, half - jamb, leaf_height + rail, inside,
                transom_panes, 1, -0.002, tilt=tilt)
    # Threshold.
    part.box(-half + jamb, half - jamb, -0.035, 0.08, 0.0, 0.025, "Kit_Trim", 0.005)

    leaf = (width - 2 * jamb) / leaves
    stile = 0.09
    for i in range(leaves):
        x0 = -half + jamb + i * leaf + 0.002
        x1 = x0 + leaf - 0.004
        z0, z1 = 0.027, leaf_height - 0.002
        if boards:
            part.box(x0, x1, 0.008, 0.05, z0, z1, "Kit_Door")
            step = (x1 - x0) / boards
            for k in range(boards):
                part.box(x0 + k * step + 0.0015, x0 + (k + 1) * step - 0.0015, 0.0, 0.010,
                         z0, z1, "Kit_Door", 0.004)
            continue
        if not panels:
            part.box(x0, x1, 0.0, 0.05, z0, z1, "Kit_Door", 0.003)
            continue
        part.box(x0, x1, 0.016, 0.05, z0, z1, "Kit_Door")
        part.box(x0, x0 + stile, 0.0, 0.016, z0, z1, "Kit_Door", 0.003)
        part.box(x1 - stile, x1, 0.0, 0.016, z0, z1, "Kit_Door", 0.003)
        opening = (z1 - z0 - stile * (panels + 1)) / panels
        for k in range(panels + 1):
            z = z0 + k * (opening + stile)
            part.box(x0 + stile, x1 - stile, 0.0, 0.016, z, z + stile, "Kit_Door", 0.003)
            if k < panels:  # raised field
                part.box(x0 + stile + 0.03, x1 - stile - 0.03, 0.006, 0.016,
                         z + stile + 0.03, z + stile + opening - 0.03, "Kit_Door", 0.006)

    # Lock plate and knob on the closing stile of the first leaf.
    x = -half + jamb + (leaf - 0.045 if handle == "right" else 0.045)
    z = min(0.95, leaf_height * 0.55)
    part.box(x - 0.016, x + 0.016, -0.004, 0.0, z - 0.09, z + 0.04, "Kit_Iron")
    octagon = [(x + 0.02 * math.cos(math.tau * (i + 0.5) / 8),
                z + 0.02 * math.sin(math.tau * (i + 0.5) / 8)) for i in range(8)]
    part.prism(octagon, -0.045, -0.004, xzy, "Kit_Iron")

    if pediment:
        add_pediment(part, width + 2 * casing + 0.10, top)
    return part


def add_pediment(part, width, z, angle=24.0, depth=0.12, board_width=0.06):
    """Triangular pediment standing on the door casing. Not on Laxdalshus."""
    half = width / 2
    rise = half * math.tan(math.radians(angle))
    low = z + board_width
    part.box(-half, half, -depth, 0.0, z, low, "Kit_Trim", 0.008)
    inset = 0.02
    part.prism([(-half + inset, low), (half - inset, low), (0.0, low + rise - 0.01)],
               -depth * 0.4, 0.0, xzy, "Kit_Trim")
    thick = board_width / math.cos(math.radians(angle))
    for side in (-1, 1):
        part.prism([(side * half, low), (0.0, low + rise), (0.0, low + rise + thick),
                    (side * half, low + thick)], -depth, 0.0, xzy, "Kit_Trim")


def steps(width=1.43, count=2, tread=0.35, height=0.28):
    """Wooden steps in front of a door: the origin is on the wall line at ground level."""
    part = Part("Door_Steps")
    rise = height / count
    for i in range(count):
        front = -(count - i) * tread
        top = (i + 1) * rise
        back = front + tread + (0.0 if i == count - 1 else 0.03)
        part.box(-width / 2 + 0.02, width / 2 - 0.02, front + 0.025, 0.0,
                 i * rise, top - 0.035, "Kit_Trim")
        part.box(-width / 2, width / 2, front, back, top - 0.035, top, "Kit_Trim", 0.006)
    return part


# Roof -----------------------------------------------------------------------


def roof_top(width, angle, thickness=ROOF_THICKNESS):
    """Height of the apex of the roof boards above the wall top."""
    return width / 2 * math.tan(math.radians(angle)) + thickness


def slope_place(side, apex, angle):
    """place(x, depth, along) for a roof slope; side -1 faces -Y."""
    sin, cos = math.sin(math.radians(angle)), math.cos(math.radians(angle))

    def place(x, depth, along):
        return (x, side * (along * cos - depth * sin), apex - along * sin - depth * cos)

    return place


def roof(length=BODY_LENGTH, width=BODY_WIDTH, angle=ROOF_ANGLE, overhang=EAVE_OVERHANG,
         gable_overhang=GABLE_OVERHANG, pitch=PITCH):
    """Board-on-board gable roof, ridge along X. z = 0 is the top of the side walls."""
    part = Part("Roof_Boarded")
    mat = "Kit_Roof"
    slope = math.tan(math.radians(angle))
    cos = math.cos(math.radians(angle))
    apex = roof_top(width, angle)
    total = length + 2 * gable_overhang
    reach = (width / 2 + overhang) / cos

    for side in (-1, 1):
        place = slope_place(side, apex, angle)
        part.prism([(-total / 2, BOARD), (total / 2, BOARD), (total / 2, CLADDING),
                    (-total / 2, CLADDING)], 0.0, reach, place, mat)
        for x0, x1, shift in upper_boards(total, pitch, rng("roof", total, pitch, side)):
            board(part, x0, x1, 0.0, reach, place, mat, shift)
        # Ridge board.
        part.prism([(-total / 2, -0.028), (total / 2, -0.028), (total / 2, 0.0),
                    (-total / 2, 0.0)], -0.02, 0.17, place, mat)

    # Closed body under the boards. It stops short of the gable walls, so that their
    # windows have room; only the eave boxes run the full length.
    under = apex - CLADDING / cos
    edge = width / 2 + overhang - 0.05

    def across(y, z, x):
        return (x, y, z)

    part.prism([(-edge, 0.0), (edge, 0.0), (edge, under - edge * slope), (0.0, under),
                (-edge, under - edge * slope)],
               -length / 2 + 0.12, length / 2 - 0.12, across, mat)
    inner = width / 2 - 0.40  # rests on the wall line, behind the bargeboard
    for side in (-1, 1):
        for x0, x1 in ((-length / 2, -length / 2 + 0.12), (length / 2 - 0.12, length / 2)):
            part.prism([(side * inner, 0.40 * slope), (side * width / 2, 0.0),
                        (side * edge, 0.0),
                        (side * edge, under - edge * slope),
                        (side * inner, under - inner * slope)], x0, x1, across, mat)
    return part


def bargeboards(width=BODY_WIDTH, angle=ROOF_ANGLE, overhang=EAVE_OVERHANG,
                thickness=0.035):
    """Pair of bargeboards with an ogee foot. y = 0 is the gable wall, z = 0 the wall top."""
    part = Part("Bargeboards")
    slope = math.tan(math.radians(angle))
    cos = math.cos(math.radians(angle))
    top = roof_top(width, angle) - CLADDING / cos  # under the roof boards
    high = (ROOF_THICKNESS + 0.03) * cos - CLADDING  # covers the wall line by 3 cm
    end = (width / 2 + overhang) / cos - 0.03
    foot = 0.65 * high
    outline = [(0.0, 0.0), (end, 0.0), (end, 0.12 * high)]
    for i in range(1, 13):
        t = i / 12
        outline.append((end - foot * (3 * t * t - 2 * t ** 3), (0.12 + 0.78 * t) * high))
    outline += [(end - foot, high), (high * slope, high)]
    for side in (-1, 1):
        def place(along, down, y, side=side):
            sin = slope * cos
            return (side * (along * cos - down * sin), y, top - along * sin - down * cos)

        part.prism(outline, -thickness, BOARD, place, "Kit_Trim")
    return part


def dormer(width=0.50, height=0.56, columns=2, rows=2, casing=0.06, angle=ROOF_ANGLE,
           pitch=6.0, tilt=0.0):
    """Small roof window. The origin is the bottom of its front on the roof surface."""
    part = Part("Dormer_Hatch")
    slope = math.tan(math.radians(angle))
    fall = math.tan(math.radians(pitch))
    add_window(part, width, height, columns, rows, 1, casing, 0.04, ears=0.05, tilt=tilt)

    def sideways(y, z, x):
        return (x, y, z)

    # Cheeks of horizontal boards; they go 7 cm into the roof.
    sink = 0.07
    half = width / 2
    count = 3
    for side in (-1, 1):
        for i in range(count):
            z0 = -sink if i == 0 else height * i / count
            z1 = height * (i + 1) / count
            polygon = [(0.0, z0), ((z0 + sink) / slope, z0), ((z1 + sink) / slope, z1),
                       (0.0, z1)]
            if i == 0:
                polygon.pop(0)
            if i == count - 1:  # up to the sloping roof of the dormer
                back = (height + sink) / (slope - fall)
                polygon[2] = (back, height + back * fall)
            shift = 0.005 * (i % 2)
            xs = sorted((side * (half - 0.03), side * (half + 0.012 - shift)))
            part.prism(polygon, *xs, sideways, "Kit_Cladding")

    # Flat boarded roof: two lower boards and an upper one over the joint.
    back = (height + sink) / (slope - fall)

    def lid(x0, x1, y0, low, high):
        part.prism([(y0, height + y0 * fall + low), (back, height + back * fall + low),
                    (back, height + back * fall + high), (y0, height + y0 * fall + high)],
                   x0, x1, sideways, "Kit_Roof")

    wide = half + 0.07
    lid(-wide, wide, -0.075, 0.0, 0.022)
    lid(-wide + 0.02, -0.05, -0.070, 0.022, 0.042)
    lid(0.05, wide - 0.02, -0.070, 0.022, 0.042)
    return part


# Masonry --------------------------------------------------------------------


def brick_course(part, size, z0, z1, depth, flip, noise, brick=0.235, joint=0.010):
    """One ring of bricks; `flip` mirrors the bond on every other course."""
    half = size / 2
    run = size - depth  # each side leaves one corner to the next side
    count = max(1, round(run / brick))
    step = run / count
    for turn in range(4):
        angle = turn * math.pi / 2
        cos, sin = round(math.cos(angle)), round(math.sin(angle))
        for i in range(count):
            a0, a1 = -half + i * step, -half + (i + 1) * step - joint
            if flip:
                a0, a1 = -a1, -a0
            face = -half + noise.uniform(0.0, 0.003)
            ring = [(a0, face), (a1, face), (a1, -half + depth), (a0, -half + depth)]
            part.prism(ring, z0, z1,
                       lambda x, y, z: (x * cos - y * sin, x * sin + y * cos, z),
                       "Kit_Chimney")


def chimney(size=0.79, height=1.30, cap=0.92, cap_courses=3, course=0.075):
    """Square brick chimney with a projecting cap and an open flue."""
    part = Part("Chimney")
    noise = rng("chimney", size, height, cap)
    count = max(cap_courses + 1, round(height / course))
    step = height / count
    joint = 0.010
    flue = size - 2 * 0.20
    for i in range(count):
        in_cap = i >= count - cap_courses
        outer = cap if in_cap else size
        depth = (cap - flue) / 2 if in_cap else 0.115
        z1 = (i + 1) * step - (0.0 if i == count - 1 else joint)
        brick_course(part, outer, i * step, z1, depth, i % 2, noise)
    # Mortar between the bricks: a core for the shaft, four bars for the hollow cap.
    inner = size / 2 - 0.008
    shaft = height - cap_courses * step
    part.box(-inner, inner, -inner, inner, 0.0, shaft - joint / 2, "Kit_Stone")
    mortar = cap / 2 - 0.008
    hole = flue / 2 + 0.008
    for x0, x1, y0, y1 in ((-mortar, mortar, -mortar, -hole), (-mortar, mortar, hole, mortar),
                           (-mortar, -hole, -hole, hole), (hole, mortar, -hole, hole)):
        part.box(x0, x1, y0, y1, shaft - joint, height - 0.008, "Kit_Stone")
    part.box(-flue / 2, flue / 2, -flue / 2, flue / 2, shaft - joint / 2, shaft + 0.004,
             "Kit_Iron")
    return part


def foundation(length=10 * PITCH, height=0.28, projection=0.05, depth=0.25):
    """Low stone footing under a wall; z = 0 is the ground, `height` the wall base."""
    part = Part("Foundation_Stone")
    noise = rng("foundation", length, height)
    joint = 0.014
    half = length / 2
    part.box(-half + 0.01, half - 0.01, -projection + 0.03, depth, 0.0, height - 0.004,
             "Kit_Stone")

    def stone(left, right, z0, z1):
        """A block with an uneven, chamfered front between two leaning joints."""
        (a0, a1), (b0, b1) = ([x + lean * (z / height - 0.5) for z in (z0, z1)]
                              for x, lean in (left, right))
        bulge = [noise.uniform(0.0, 0.026) for _ in range(4)]
        cut = [noise.uniform(0.012, 0.045) for _ in range(4)]
        ring = [(a0, z0, 1, 1), (b0, z0, -1, 1), (b1, z1, -1, -1), (a1, z1, 1, -1)]
        points = [(x, depth * 0.5, z) for x, z, _, _ in ring]
        points += [(x, -projection + 0.032, z) for x, z, _, _ in ring]
        points += [(x + sx * c, -projection + b, z + sz * c)
                   for (x, z, sx, sz), b, c in zip(ring, bulge, cut)]
        faces = [(0, 1, 2, 3), (8, 9, 10), (8, 10, 11)]
        for a, b in ((0, 4), (4, 8)):
            faces += [(a + i, a + (i + 1) % 4, b + (i + 1) % 4, b + i) for i in range(4)]
        part.solid(points, faces, "Kit_Stone")

    x, lean = -half, 0.0
    while x < half - 1e-6:
        size = noise.uniform(0.26, 0.66)
        if half - x - size < 0.30:
            size = half - x
        is_last = x + size > half - 1e-6
        next_lean = 0.0 if is_last else noise.uniform(-0.07, 0.07)
        left, right = (x + joint / 2, lean), (x + size - joint / 2, next_lean)
        if size < 0.48 and noise.random() < 0.55:
            middle = height * noise.uniform(0.42, 0.58)
            stone(left, right, 0.0, middle - joint / 2)
            stone(left, right, middle + joint / 2, height)
        else:
            stone(left, right, 0.0, height)
        x, lean = x + size, next_lean
    return part


BASE_BOARD_BACK = 0.04  # part of the board behind the face of the wall


def base_board(length=10 * PITCH, projection=0.080, height=0.05):
    """Weather board between the footing and the wall; z = 0 is the wall base."""
    part = Part("Base_Board")
    part.prism([(BASE_BOARD_BACK, -height), (-projection, -height), (-projection, -0.016),
                (BASE_BOARD_BACK, -0.001)],
               -length / 2, length / 2, lambda y, z, x: (x, y, z), "Kit_Cladding")
    return part


def chimney_boards(size=0.79, width=BODY_WIDTH, angle=ROOF_ANGLE, board_width=0.10):
    """Boards that close the joint of a ridge chimney and the roof; z = 0 as for `roof`."""
    part = Part("Chimney_Boards")
    half = size / 2
    reach = half / math.cos(math.radians(angle))
    for side in (-1, 1):
        place = slope_place(side, roof_top(width, angle), angle)
        outer = half + board_width
        part.prism([(-outer, -0.035), (outer, -0.035), (outer, 0.01), (-outer, 0.01)],
                   reach - 0.01, reach + board_width, place, "Kit_Roof")
        for x0, x1 in ((-outer, -half + 0.01), (half - 0.01, outer)):
            part.prism([(x0, -0.032), (x1, -0.032), (x1, 0.01), (x0, 0.01)],
                       0.0, reach, place, "Kit_Roof")
    return part


# The kit --------------------------------------------------------------------

# (asset name, generator, parameters, triangle limit, description)
KIT = [
    ("Wall_Boarded", wall, {}, None,
     "Board-on-board cladding, 4 pitches long, tiles along X"),
    ("Wall_Gable", gable_wall, {}, None, "Gable wall of Laxdalshus without openings"),
    ("Corner_Boards", corner_boards, {}, None, "Corner boards, origin on the corner"),
    ("Window_2x3", window, {}, 2000, "East and west windows, 2 sashes of 3 panes"),
    ("Window_2x3_Narrow", window, {"width": 0.80}, 2000,
     "Narrow west window; its width is an assumption"),
    ("Window_1x3", window, {"width": 0.76, "columns": 1, "leaves": 1, "casing": 0.12}, 2000,
     "Ground floor windows of the south gable"),
    ("Window_Gable_2x3", window, {"width": 1.02, "height": 1.16, "shelf": True}, 2000,
     "Middle attic window"),
    ("Window_Gable_1x2", window,
     {"width": 0.60, "height": 0.65, "columns": 1, "rows": 2, "leaves": 1, "shelf": True},
     2000, "Side attic windows"),
    ("Window_Gable_Top", window,
     {"width": 0.41, "height": 0.52, "columns": 1, "rows": 2, "leaves": 1, "casing": 0.055,
      "sash": 0.035, "shelf": True}, 2000, "Top attic window"),
    ("Dormer_Hatch", dormer, {}, 2000, "Small roof window with black cheeks"),
    ("Door_Double", door, {}, 3000, "East door: 2 leaves, transom with 6 panes"),
    ("Door_Single", door,
     {"width": 0.89, "leaves": 1, "transom": 0.0, "casing": 0.075}, 3000,
     "West door, clear opening 0.83"),
    ("Door_Double_Pediment", door, {"pediment": True}, 3000,
     "Double door with a pediment, for other houses (not Laxdalshus)"),
    ("Door_Steps", steps, {}, None, "Two white steps"),
    ("Roof_Boarded", roof, {}, None, "Board-on-board roof of Laxdalshus"),
    ("Bargeboards", bargeboards, {}, None, "Bargeboards of one gable"),
    ("Chimney", chimney, {}, None, "Brick chimney; base 5.40 above the wall base"),
    ("Foundation_Stone", foundation, {}, None, "Low stone footing"),
]

MIN_PARTS = 7
WALL_TRIANGLES_PER_METRE = 500
SPACING = 0.8
ROW_LENGTH = 16.0


def make_part(name, function, params):
    part = function(**params)
    part.name = name
    return part


def effective_params(function, params):
    defaults = {k: p.default for k, p in inspect.signature(function).parameters.items()}
    return {k: v for k, v in {**defaults, **params}.items() if k != "name"}


def build_kit(collection):
    """Create all parts and lay them out in rows, so that the file is readable."""
    objects = []
    x = y = row_depth = 0.0
    for name, function, params, _, description in KIT:
        obj = make_part(name, function, params).to_object(collection)
        obj[PARAMS_KEY] = json.dumps(effective_params(function, params))
        corners = [v.co for v in obj.data.vertices]
        low = Vector(min(c[i] for c in corners) for i in range(3))
        high = Vector(max(c[i] for c in corners) for i in range(3))
        if x and x + high.x - low.x > ROW_LENGTH:
            x, y, row_depth = 0.0, y + row_depth + 2.0, 0.0
        obj.location = (x - low.x, y - low.y, 0.0)
        x += high.x - low.x + SPACING
        row_depth = max(row_depth, high.y - low.y)

        obj.asset_mark()
        obj.asset_data.description = description
        obj.asset_data.tags.new("LibLib")
        obj.asset_generate_preview()
        objects.append(obj)
    return objects


def report(objects):
    """Print the L2 numbers; return the list of broken rules."""
    errors = []
    used = set()
    digest = hashlib.sha256()
    limits = {name: limit for name, _, _, limit, _ in KIT}
    print(f"KIT {'part':<22}{'triangles':>9}{'limit':>7}   size X x Y x Z, m")
    for obj in objects:
        mesh = obj.data
        mesh.calc_loop_triangles()
        triangles = len(mesh.loop_triangles)
        used.update(m.name for m in mesh.materials)
        limit = limits[obj.name]
        if obj.name == "Wall_Boarded":
            limit = int(WALL_TRIANGLES_PER_METRE * obj.dimensions.x)
        size = " x ".join(f"{v:.3f}" for v in obj.dimensions)
        print(f"KIT {obj.name:<22}{triangles:>9}{limit or '-':>7}   {size}")
        if limit and triangles > limit:
            errors.append(f"{obj.name}: {triangles} triangles, limit {limit}")

        bm = bmesh.new()
        bm.from_mesh(mesh)
        if any(not edge.is_manifold for edge in bm.edges):
            errors.append(f"{obj.name}: open or non-manifold edges")
        if any(face.calc_area() < 1e-9 for face in bm.faces):
            errors.append(f"{obj.name}: zero-area faces")
        bm.free()
        if obj.asset_data is None:
            errors.append(f"{obj.name}: not an asset")

        digest.update(obj.name.encode())
        for vertex in mesh.vertices:
            digest.update("{:.5f},{:.5f},{:.5f};".format(*vertex.co).encode())
        for polygon in mesh.polygons:
            digest.update(repr((polygon.material_index, *polygon.vertices)).encode())

    wall_mesh = bpy.data.objects["Wall_Boarded"]
    per_metre = len(wall_mesh.data.loop_triangles) / wall_mesh.dimensions.x
    print(f"KIT parts {len(objects)} (min {MIN_PARTS}), materials {len(used)} / {MAX_MATERIALS}, "
          f"wall {per_metre:.0f} / {WALL_TRIANGLES_PER_METRE} triangles per metre")
    print(f"KIT geometry digest {digest.hexdigest()[:16]}")
    if len(objects) < MIN_PARTS:
        errors.append("too few parts")
    if len(used) > MAX_MATERIALS or len(bpy.data.materials) > MAX_MATERIALS:
        errors.append("too many materials")
    return errors


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--out", type=Path, default=KIT_BLEND)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    out = args.out.resolve()

    if out.exists():
        if not args.force:
            print(f"SKIP {out}: already exists")
            return
        bpy.ops.wm.open_mainfile(filepath=str(out))
        if bpy.context.scene.get(MARKER) != MARKER_VALUE:
            print(f"ERROR {out}: not created by this generator, will not overwrite")
            sys.exit(1)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene[MARKER] = MARKER_VALUE
    collection = bpy.data.collections.new(KIT_COLLECTION)
    scene.collection.children.link(collection)
    objects = build_kit(collection)
    bpy.context.view_layer.update()

    errors = report(objects)
    if errors:
        print("ERROR kit not saved: " + "; ".join(errors))
        sys.exit(1)

    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out), check_existing=False)
    print(f"WROTE {out}")


if __name__ == "__main__":
    main()
